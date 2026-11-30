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

# Weekday fields of the dialog, in the order of datetime.weekday() (Monday = 0)
WEEKDAY_FIELDS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')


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

    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True, readonly=True,
        help="Contact the dialog was opened from. The visit address can be this contact or any address "
             "of the same customer.")
    commercial_partner_id = fields.Many2one(
        related='partner_id.commercial_partner_id',
        help="Company the customer belongs to; the visit address must be one of its contacts or addresses.")
    address_id = fields.Many2one(
        'res.partner', string='Visit Address', required=True,
        compute='_compute_address_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'child_of', commercial_partner_id)]",
        help="Where the technician goes: the customer itself or one of its contacts or addresses. "
             "Navigation and geofencing use this address.",
    )
    name = fields.Char(
        string='Title', required=True, compute='_compute_name', store=True, readonly=False, precompute=True,
        help="Title of the Field Service task. By default \"<Visit address> - Visit\"; it can be changed.")
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        help="Company of the visit; only its Field Service projects can be chosen.")
    project_id = fields.Many2one(
        'project.project', string='Project', required=True, default=_default_project_id,
        domain="[('is_fsm', '=', True), ('company_id', 'in', [False, company_id])]",
        help="Field Service project of the task. By default, the first Field Service project of the company.",
    )
    user_ids = fields.Many2many(
        'res.users', string='Technicians',
        domain="[('share', '=', False), ('active', '=', True)]",
        help="Technicians assigned to the visit. Leave empty to assign it later; recurring visits keep them.",
    )
    planned_date_begin = fields.Datetime(
        string='Start', required=True, default=_default_planned_date_begin,
        help="Date and time of the first visit. On weekly recurrences, each chosen day starts on the first "
             "such day from this date, at this time.")
    duration = fields.Float(string='Duration', required=True, default=1.0, help="Planned duration in hours.")
    frequency = fields.Selection([
        ('once', 'One-time visit'),
        ('weekly', 'Every week'),
        ('biweekly', 'Every 2 weeks'),
        ('monthly', 'Every month'),
        ('custom', 'Custom'),
    ], string='Frequency', required=True, default='once',
        help="How often the visit repeats. Recurring visits use the native task recurrence: the next visit is "
             "created when the current one is closed.")
    repeat_interval = fields.Integer(
        string='Repeat Every', default=1,
        help="Custom frequency: number of days, weeks, months or years between two visits.")
    repeat_unit = fields.Selection([
        ('day', 'Days'),
        ('week', 'Weeks'),
        ('month', 'Months'),
        ('year', 'Years'),
    ], string='Repeat Unit', default='week',
        help="Custom frequency: unit of the interval between two visits.")
    repeat_type = fields.Selection([
        ('forever', 'Forever'),
        ('until', 'Until'),
    ], string='Repeat Until', default='forever',
        help="Forever: the visits repeat until the recurrence is stopped. Until: no visit after the end date.")
    repeat_until = fields.Date(
        string='End Date',
        help="Last day a recurring visit can be scheduled. It must be after the first visit.")
    mon = fields.Boolean(string='Mon', compute='_compute_weekdays', store=True, readonly=False, precompute=True,
        help="Visit on Mondays (weekly recurrences only). Each chosen day gets its own recurring visit.")
    tue = fields.Boolean(string='Tue', compute='_compute_weekdays', store=True, readonly=False, precompute=True,
        help="Visit on Tuesdays (weekly recurrences only). Each chosen day gets its own recurring visit.")
    wed = fields.Boolean(string='Wed', compute='_compute_weekdays', store=True, readonly=False, precompute=True,
        help="Visit on Wednesdays (weekly recurrences only). Each chosen day gets its own recurring visit.")
    thu = fields.Boolean(string='Thu', compute='_compute_weekdays', store=True, readonly=False, precompute=True,
        help="Visit on Thursdays (weekly recurrences only). Each chosen day gets its own recurring visit.")
    fri = fields.Boolean(string='Fri', compute='_compute_weekdays', store=True, readonly=False, precompute=True,
        help="Visit on Fridays (weekly recurrences only). Each chosen day gets its own recurring visit.")
    sat = fields.Boolean(string='Sat', compute='_compute_weekdays', store=True, readonly=False, precompute=True,
        help="Visit on Saturdays (weekly recurrences only). Each chosen day gets its own recurring visit.")
    sun = fields.Boolean(string='Sun', compute='_compute_weekdays', store=True, readonly=False, precompute=True,
        help="Visit on Sundays (weekly recurrences only). Each chosen day gets its own recurring visit.")
    is_weekly = fields.Boolean(
        compute='_compute_is_weekly',
        help="The recurrence is counted in weeks, so the days of the week apply.")
    visits_per_period = fields.Integer(
        compute='_compute_is_weekly',
        help="Number of recurring visits the dialog will schedule (one per chosen day on weekly recurrences).")
    description = fields.Html(
        string='Notes for the technician',
        help="Instructions copied to the description of the task (and of the following recurring visits).")

    project_allows_recurrence = fields.Boolean(
        related='project_id.allow_recurring_tasks',
        help="The project allows recurring tasks (project setting \"Recurring Tasks\").")
    can_enable_recurrence = fields.Boolean(
        compute='_compute_can_enable_recurrence',
        help="The current user is a Project administrator, so the dialog can enable recurring tasks on "
             "the project.")
    existing_visit_ids = fields.Many2many(
        'project.task', compute='_compute_existing_visit_ids',
        help="Open recurring Field Service visits of the customer and its addresses.")
    existing_visit_count = fields.Integer(
        compute='_compute_existing_visit_ids',
        help="Number of open recurring Field Service visits of the customer and its addresses.")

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

    @api.depends('planned_date_begin')
    def _compute_weekdays(self):
        """The weekday follows the start date, unless several days have been chosen."""
        for wizard in self:
            if wizard.planned_date_begin and len(wizard._get_weekdays()) <= 1:
                start_day = wizard._local_start().weekday()
                for index, day in enumerate(WEEKDAY_FIELDS):
                    wizard[day] = index == start_day

    @api.depends('frequency', 'repeat_unit', *WEEKDAY_FIELDS)
    def _compute_is_weekly(self):
        for wizard in self:
            wizard.is_weekly = wizard._get_recurrence_unit() == 'week'
            wizard.visits_per_period = len(wizard._get_weekdays()) if wizard.is_weekly else 1

    def _local_start(self):
        return fields.Datetime.context_timestamp(self, self.planned_date_begin)

    def _get_recurrence_unit(self):
        if self.frequency == 'once':
            return False
        return FREQUENCY_PRESETS.get(self.frequency, (self.repeat_interval, self.repeat_unit))[1]

    def _get_weekdays(self):
        """Selected weekdays as datetime.weekday() numbers."""
        return [index for index, day in enumerate(WEEKDAY_FIELDS) if self[day]]

    def _get_visit_starts(self):
        """Start of the first visit of each series.

        A native task recurrence repeats a single date, so a weekly visit on several days is one
        recurring task per day: each starts on the first such day from the start date, same time.
        """
        self.ensure_one()
        if self._get_recurrence_unit() != 'week':
            return [self.planned_date_begin]
        local_weekday = self._local_start().weekday()
        return sorted(self.planned_date_begin + timedelta(days=(weekday - local_weekday) % 7)
                      for weekday in self._get_weekdays())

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

    @api.constrains('frequency', 'repeat_interval', 'repeat_unit', 'repeat_type', 'repeat_until',
                    'planned_date_begin', *WEEKDAY_FIELDS)
    def _check_recurrence(self):
        for wizard in self.filtered(lambda w: w.frequency != 'once'):
            if wizard.frequency == 'custom' and wizard.repeat_interval <= 0:
                raise ValidationError(_("The visit must repeat at least every 1 day, week, month or year."))
            if wizard._get_recurrence_unit() == 'week' and not wizard._get_weekdays():
                raise ValidationError(_("Choose at least one day of the week for the visit."))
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

    def _prepare_task_values(self, start=None):
        """Values of one visit task; `start` is the first visit of its series."""
        self.ensure_one()
        start = start or self.planned_date_begin
        values = {
            'name': self.name,
            'project_id': self.project_id.id,
            'partner_id': self.address_id.id,
            'user_ids': [Command.set(self.user_ids.ids)],
            'planned_date_begin': start,
            'date_deadline': start + timedelta(hours=self.duration),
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
        tasks = self.env['project.task'].with_context(fsm_mode=True).create(
            [self._prepare_task_values(start) for start in self._get_visit_starts()])
        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'project.task',
            'target': 'current',
            'context': {'fsm_mode': True},
        }
        if len(tasks) == 1:
            action.update(res_id=tasks.id, view_mode='form', views=[(False, 'form')])
        else:
            action.update(name=_('Scheduled visits'), domain=[('id', 'in', tasks.ids)],
                          view_mode='list,form', views=[(False, 'list'), (False, 'form')])
        return action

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
