# © 2026 Ganemo
# License OPL-1
from odoo import _, fields, models

FSM_CLOSED_STATES = ('1_done', '1_canceled')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    fsm_next_visit_date = fields.Datetime(
        string='Next Visit',
        compute='_compute_fsm_next_visit_date',
        help="Start of the earliest open Field Service visit planned for this customer "
             "or any of its contacts and addresses.",
    )

    def _fsm_open_visit_domain(self):
        self.ensure_one()
        return [
            ('is_fsm', '=', True),
            ('partner_id', 'child_of', self.commercial_partner_id.id),
            ('state', 'not in', FSM_CLOSED_STATES),
        ]

    def _compute_fsm_next_visit_date(self):
        self.fsm_next_visit_date = False
        if not self.env.user.has_group('industry_fsm.group_fsm_user'):
            return
        Task = self.env['project.task']
        for partner in self.filtered('id'):
            task = Task.search(
                partner._fsm_open_visit_domain() + [('planned_date_begin', '!=', False)],
                order='planned_date_begin asc', limit=1,
            )
            partner.fsm_next_visit_date = task.planned_date_begin

    def action_fsm_schedule_visit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Schedule Visit'),
            'res_model': 'fsm.schedule.visit.wizard',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_partner_id': self.id},
        }
