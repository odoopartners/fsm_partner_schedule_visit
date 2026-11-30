# © 2026 Ganemo
# License OPL-1
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command

# Presets of the "Frequency" field: (repeat_interval, repeat_unit)
FREQUENCY_PRESETS = {
    'weekly': (1, 'week'),
    'biweekly': (2, 'week'),
    'monthly': (1, 'month'),
}


class FsmScheduleVisitWizard(models.TransientModel):
    _name = 'fsm.schedule.visit.wizard'
    _description = 'Schedule Field Service Visit'

    def _default_project_id(self):
        # Same choice as the native Field Service default (industry_fsm project.task default_get)
        return self.env['project.project'].search(
            [('is_fsm', '=', True), ('company_id', 'in', [False, self.env.company.id])],
            order='sequence, name, id', limit=1,
        )

    def _default_planned_date_begin(self):
        return fields.Datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)

    partner_id = fields.Many2one('res.partner', string='Customer', required=True, readonly=True)
    commercial_partner_id = fields.Many2one(related='partner_id.commercial_partner_id')
    address_id = fields.Many2one(
        'res.partner', string='Visit Address', required=True,
        compute='_compute_address_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'child_of', commercial_partner_id)]",
        help="Where the technician goes: the customer itself or one of its contacts or addresses. "
             "Navigation and geofencing use this address.",
    )
    name = fields.Char(string='Title', required=True, compute='_compute_name', store=True, readonly=False,
                       precompute=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    project_id = fields.Many2one(
        'project.project', string='Project', required=True, default=_default_project_id,
        domain="[('is_fsm', '=', True), ('company_id', 'in', [False, company_id])]",
    )
    user_ids = fields.Many2many(
        'res.users', string='Technicians',
        domain="[('share', '=', False), ('active', '=', True)]",
    )
    planned_date_begin = fields.Datetime(string='Start', required=True, default=_default_planned_date_begin)
    duration = fields.Float(string='Duration', required=True, default=1.0, help="Planned duration in hours.")
    frequency = fields.Selection([
        ('once', 'One-time visit'),
        ('weekly', 'Every week'),
        ('biweekly', 'Every 2 weeks'),
        ('monthly', 'Every month'),
        ('custom', 'Custom'),
    ], string='Frequency', required=True, default='once')
    repeat_interval = fields.Integer(string='Repeat Every', default=1)
    repeat_unit = fields.Selection([
        ('day', 'Days'),
        ('week', 'Weeks'),
        ('month', 'Months'),
        ('year', 'Years'),
    ], string='Repeat Unit', default='week')
    repeat_type = fields.Selection([
        ('forever', 'Forever'),
        ('until', 'Until'),
    ], string='Repeat Until', default='forever')
    repeat_until = fields.Date(string='End Date')
    description = fields.Html(string='Notes for the technician')

    project_allows_recurrence = fields.Boolean(related='project_id.allow_recurring_tasks')
    can_enable_recurrence = fields.Boolean(compute='_compute_can_enable_recurrence')
    existing_visit_ids = fields.Many2many('project.task', compute='_compute_existing_visit_ids')
    existing_visit_count = fields.Integer(compute='_compute_existing_visit_ids')

    @api.depends('partner_id')
    def _compute_address_id(self):
        for wizard in self:
            if not wizard.address_id:
                wizard.address_id = wizard.partner_id

    @api.depends('address_id')
    def _compute_name(self):
        for wizard in self:
            wizard.name = _('%(partner)s - Visit', partner=wizard.address_id.display_name) \
                if wizard.address_id else False

    def _compute_can_enable_recurrence(self):
        self.can_enable_recurrence = self.env.user.has_group('project.group_project_manager')

    @api.depends('partner_id')
    def _compute_existing_visit_ids(self):
        Task = self.env['project.task']
        for wizard in self:
            visits = Task
            if wizard.partner_id:
                visits = Task.search(
                    wizard.partner_id._fsm_open_visit_domain() + [('recurring_task', '=', True)])
            wizard.existing_visit_ids = visits
            wizard.existing_visit_count = len(visits)

    @api.constrains('address_id', 'partner_id')
    def _check_address_id(self):
        for wizard in self:
            commercial = wizard.partner_id.commercial_partner_id
            if wizard.address_id and wizard.address_id.commercial_partner_id != commercial:
                raise ValidationError(_(
                    "The visit address must be %(customer)s or one of its contacts or addresses.",
                    customer=commercial.display_name))

    @api.constrains('duration')
    def _check_duration(self):
        if any(wizard.duration <= 0 for wizard in self):
            raise ValidationError(_("The duration of the visit must be greater than zero."))

    @api.constrains('frequency', 'repeat_interval', 'repeat_type', 'repeat_until', 'planned_date_begin')
    def _check_recurrence(self):
        for wizard in self.filtered(lambda w: w.frequency != 'once'):
            if wizard.frequency == 'custom' and wizard.repeat_interval <= 0:
                raise ValidationError(_("The visit must repeat at least every 1 day, week, month or year."))
            if wizard.repeat_type == 'until':
                if not wizard.repeat_until:
                    raise ValidationError(_("Set the end date of the recurrence, or make it repeat forever."))
                if wizard.repeat_until <= max(fields.Date.today(), wizard.planned_date_begin.date()):
                    raise ValidationError(_("The end date of the recurrence must be after the first visit."))

    def _get_recurrence_values(self):
        """Values of the native task recurrence, or an empty dict for a one-time visit."""
        self.ensure_one()
        if self.frequency == 'once':
            return {}
        interval, unit = FREQUENCY_PRESETS.get(self.frequency, (self.repeat_interval, self.repeat_unit))
        return {
            'recurring_task': True,
            'repeat_interval': interval,
            'repeat_unit': unit,
            'repeat_type': self.repeat_type,
            'repeat_until': self.repeat_until if self.repeat_type == 'until' else False,
        }

    def _prepare_task_values(self):
        self.ensure_one()
        values = {
            'name': self.name,
            'project_id': self.project_id.id,
            'partner_id': self.address_id.id,
            'user_ids': [Command.set(self.user_ids.ids)],
            'planned_date_begin': self.planned_date_begin,
            'date_deadline': self.planned_date_begin + timedelta(hours=self.duration),
            'description': self.description,
        }
        values.update(self._get_recurrence_values())
        return values

    def _ensure_project_allows_recurrence(self):
        self.ensure_one()
        if self.frequency == 'once' or self.project_id.allow_recurring_tasks:
            return
        if not self.can_enable_recurrence:
            raise UserError(_(
                'The project "%(project)s" does not allow recurring tasks. Ask a Project administrator '
                'to enable "Recurring Tasks" in its settings, or schedule a one-time visit.',
                project=self.project_id.display_name))
        self.project_id.allow_recurring_tasks = True

    def action_schedule(self):
        self.ensure_one()
        self._ensure_project_allows_recurrence()
        task = self.env['project.task'].with_context(fsm_mode=True).create(self._prepare_task_values())
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'project.task',
            'res_id': task.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
            'context': {'fsm_mode': True},
        }

    def action_open_existing_visits(self):
        self.ensure_one()
        visits = self.existing_visit_ids
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Recurring visits in progress'),
            'res_model': 'project.task',
            'context': {'fsm_mode': True},
            'target': 'current',
        }
        if len(visits) == 1:
            action.update(res_id=visits.id, view_mode='form', views=[(False, 'form')])
        else:
            action.update(domain=[('id', 'in', visits.ids)], view_mode='list,form',
                          views=[(False, 'list'), (False, 'form')])
        return action
