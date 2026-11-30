# © 2026 Ganemo
# License OPL-1
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged

from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.addons.fsm_partner_schedule_visit.wizard.fsm_schedule_visit_wizard import WEEKDAY_FIELDS


@tagged('post_install', '-at_install')
class TestScheduleVisit(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({
            'name': 'Ferretería Los Andes',
            'is_company': True,
            'city': 'Lima',
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.branch = cls.env['res.partner'].create({
            'name': 'Sede Callao',
            'type': 'delivery',
            'parent_id': cls.customer.id,
            'city': 'Callao',
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.other_customer = cls.env['res.partner'].create({'name': 'Distribuidora Norte', 'is_company': True})
        cls.project = cls.env['project.project'].create({
            'name': 'Visitas técnicas',
            'is_fsm': True,
            'allow_timesheets': True,
            'company_id': cls.env.company.id,
            'sequence': -100,  # the default project of the dialog
        })
        cls.technician = mail_new_test_user(
            cls.env, login='fsm_tecnico_visitas', name='Rosa Quispe',
            groups='industry_fsm.group_fsm_user')
        cls.manager = mail_new_test_user(
            cls.env, login='fsm_jefe_visitas', name='Jorge Salas',
            groups='industry_fsm.group_fsm_manager')
        cls.start = fields.Datetime.now().replace(microsecond=0) + timedelta(days=2)

    def _wizard(self, user, partner=None, **values):
        partner = partner or self.customer
        action = partner.with_user(user).action_fsm_schedule_visit()
        form = Form(self.env[action['res_model']].with_user(user).with_context(action['context']))
        form.planned_date_begin = self.start
        for name, value in values.items():
            setattr(form, name, value)
        return form.save()

    def _schedule(self, user, partner=None, **values):
        action = self._wizard(user, partner, **values).action_schedule()
        return self.env['project.task'].browse(action['res_id'])

    def test_one_time_visit_is_prefilled_fsm_task(self):
        """The dialog creates the FSM task with title, address, technician and planned slot."""
        wizard = self._wizard(self.technician, duration=1.5)
        self.assertEqual(wizard.name, 'Ferretería Los Andes - Visit')
        self.assertEqual(wizard.address_id, self.customer)
        self.assertEqual(wizard.project_id, self.project)
        wizard.user_ids = self.technician
        task = self.env['project.task'].browse(wizard.action_schedule()['res_id'])
        self.assertTrue(task.is_fsm)
        self.assertEqual(task.project_id, self.project)
        self.assertEqual(task.partner_id, self.customer)
        self.assertEqual(task.user_ids, self.technician)
        self.assertEqual(task.planned_date_begin, self.start)
        self.assertEqual(task.date_deadline, self.start + timedelta(hours=1.5))
        self.assertFalse(task.recurring_task)

    def test_visit_to_branch_address_uses_branch_in_title_and_task(self):
        """Scheduling from a branch keeps the branch as the place the technician goes."""
        task = self._schedule(self.technician, partner=self.branch)
        self.assertEqual(task.partner_id, self.branch)
        self.assertIn('Sede Callao', task.name)
        self.assertTrue(task.name.endswith(' - Visit'))

    def test_address_must_belong_to_customer(self):
        with self.assertRaises(ValidationError):
            self._wizard(self.technician, address_id=self.other_customer)

    def test_biweekly_preset_creates_native_recurrence(self):
        """'Every 2 weeks' becomes a native recurrence; closing the visit plans the next one 2 weeks later."""
        self.project.allow_recurring_tasks = True
        wizard = self._wizard(self.technician, frequency='biweekly')
        wizard.user_ids = self.technician
        task = self.env['project.task'].browse(wizard.action_schedule()['res_id'])
        self.assertTrue(task.recurring_task)
        self.assertEqual((task.recurrence_id.repeat_interval, task.recurrence_id.repeat_unit), (2, 'week'))
        self.assertEqual(task.recurrence_id.repeat_type, 'forever')

        task.write({'state': '1_done'})
        following = task.recurrence_id.task_ids - task
        self.assertEqual(len(following), 1, "Closing the visit must create the next one")
        self.assertEqual(following.planned_date_begin, self.start + timedelta(weeks=2))
        self.assertEqual(following.partner_id, self.customer)
        self.assertEqual(following.user_ids, self.technician)

    def test_custom_recurrence_until_date(self):
        self.project.allow_recurring_tasks = True
        until = (self.start + timedelta(days=90)).date()
        task = self._schedule(self.technician, frequency='custom', repeat_interval=3,
                              repeat_unit='month', repeat_type='until', repeat_until=until)
        recurrence = task.recurrence_id
        self.assertEqual((recurrence.repeat_interval, recurrence.repeat_unit), (3, 'month'))
        self.assertEqual((recurrence.repeat_type, recurrence.repeat_until), ('until', until))

    def test_end_date_before_first_visit_is_rejected(self):
        with self.assertRaises(ValidationError):
            self._wizard(self.technician, frequency='weekly', repeat_type='until',
                         repeat_until=self.start.date())

    def test_manager_enables_recurrence_on_project(self):
        """A Project administrator does not hit a wall: the project gets recurring tasks enabled."""
        self.assertFalse(self.project.allow_recurring_tasks)
        wizard = self._wizard(self.manager, frequency='monthly')
        self.assertTrue(wizard.can_enable_recurrence)
        task = self.env['project.task'].browse(wizard.action_schedule()['res_id'])
        self.assertTrue(self.project.allow_recurring_tasks)
        self.assertTrue(task.recurring_task)

    def test_technician_is_warned_and_blocked_without_recurring_project(self):
        """A technician sees the warning before confirming and no half-made visit is created."""
        wizard = self._wizard(self.technician, frequency='weekly')
        self.assertFalse(wizard.can_enable_recurrence)
        self.assertFalse(wizard.project_allows_recurrence)
        count = self.env['project.task'].search_count([('project_id', '=', self.project.id)])
        with self.assertRaises(UserError):
            wizard.action_schedule()
        self.assertEqual(self.env['project.task'].search_count([('project_id', '=', self.project.id)]), count)
        self.assertFalse(self.project.allow_recurring_tasks)

    def test_existing_recurring_visit_is_announced(self):
        """A second dialog, even from a branch, tells that a recurring visit already runs."""
        self.project.allow_recurring_tasks = True
        task = self._schedule(self.technician, frequency='weekly')
        wizard = self._wizard(self.technician, partner=self.branch)
        self.assertEqual(wizard.existing_visit_count, 1)
        self.assertEqual(wizard.existing_visit_ids, task)
        self.assertEqual(wizard.action_open_existing_visits()['res_id'], task.id)
        self.assertEqual(self._wizard(self.technician, partner=self.other_customer).existing_visit_count, 0)

    def test_next_visit_date_on_customer(self):
        """The button shows the earliest open visit of the customer and its addresses."""
        self.assertFalse(self.customer.with_user(self.technician).fsm_next_visit_date)
        later = self._schedule(self.technician)
        self.start = self.start - timedelta(days=1)
        sooner = self._schedule(self.technician, partner=self.branch)
        partner = self.customer.with_user(self.technician)
        partner.invalidate_recordset(['fsm_next_visit_date'])
        self.assertEqual(partner.fsm_next_visit_date, sooner.planned_date_begin)
        sooner.write({'state': '1_done'})
        partner.invalidate_recordset(['fsm_next_visit_date'])
        self.assertEqual(partner.fsm_next_visit_date, later.planned_date_begin)

    def test_partner_form_has_button(self):
        """The smart button is rendered in the contact form for Field Service users."""
        arch = self.env['res.partner'].with_user(self.technician).get_views(
            [(False, 'form')])['views']['form']['arch']
        self.assertIn('action_fsm_schedule_visit', arch)

    def test_create_without_form_prefills_address_and_title(self):
        """Created from code (no form onchange), the dialog still fills the address and title."""
        wizard = self.env['fsm.schedule.visit.wizard'].with_user(self.technician).with_context(
            default_partner_id=self.branch.id).create({})
        self.assertEqual(wizard.address_id, self.branch)
        self.assertTrue(wizard.name.endswith(' - Visit'))
        task = self.env['project.task'].browse(wizard.action_schedule()['res_id'])
        self.assertEqual(task.partner_id, self.branch)

    def _start_weekday(self, user):
        return fields.Datetime.context_timestamp(self.env['res.users'].with_user(user), self.start).weekday()

    def test_weekday_follows_start_date(self):
        """With one day chosen, the day of the week is the one of the start date."""
        wizard = self._wizard(self.technician, frequency='weekly')
        start_day = WEEKDAY_FIELDS[self._start_weekday(self.technician)]
        self.assertEqual([day for day in WEEKDAY_FIELDS if wizard[day]], [start_day])
        self.assertEqual(wizard._get_visit_starts(), [self.start])

    def test_twice_a_week_creates_one_recurring_visit_per_day(self):
        """Visiting twice a week takes one dialog: one native recurrence per chosen day."""
        self.project.allow_recurring_tasks = True
        first_day = self._start_weekday(self.technician)
        second_day = (first_day + 3) % 7
        wizard = self._wizard(self.technician, frequency='weekly', **{WEEKDAY_FIELDS[second_day]: True})
        self.assertEqual(wizard.visits_per_period, 2)
        wizard.user_ids = self.technician
        action = wizard.action_schedule()
        tasks = self.env['project.task'].search(action['domain'], order='planned_date_begin')
        self.assertEqual(len(tasks), 2)
        self.assertEqual(tasks.mapped('planned_date_begin'), [self.start, self.start + timedelta(days=3)])
        self.assertEqual(tasks.mapped('date_deadline'),
                         [self.start + timedelta(hours=1), self.start + timedelta(days=3, hours=1)])
        self.assertEqual(len(tasks.recurrence_id), 2, "Each day is its own recurrence")
        self.assertEqual(set(tasks.recurrence_id.mapped('repeat_unit')), {'week'})
        self.assertEqual(tasks.partner_id, self.customer)
        self.assertEqual(tasks.user_ids, self.technician)

        tasks[1].write({'state': '1_done'})
        following = tasks[1].recurrence_id.task_ids - tasks[1]
        self.assertEqual(following.planned_date_begin, self.start + timedelta(days=10))

    def test_weekly_needs_a_day(self):
        wizard = self._wizard(self.technician, frequency='weekly')
        with self.assertRaises(ValidationError):
            wizard.write(dict.fromkeys(WEEKDAY_FIELDS, False))

    def test_monthly_ignores_weekdays(self):
        """Weekdays only apply to weekly recurrences: a monthly visit is a single series."""
        self.project.allow_recurring_tasks = True
        wizard = self._wizard(self.technician, frequency='monthly')
        wizard.write(dict.fromkeys(WEEKDAY_FIELDS, True))
        self.assertFalse(wizard.is_weekly)
        self.assertEqual(wizard._get_visit_starts(), [self.start])
