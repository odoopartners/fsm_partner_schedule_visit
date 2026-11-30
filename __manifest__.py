{
    'name': 'Schedule Field Service Visits from the Customer',
    'version': '19.0.1.0.0',
    'category': 'Field Service',
    'summary': """Schedule a one-time or recurring field visit from the customer form in a short dialog.""",
    'description': """
        Adds a "Schedule Visit" smart button on contacts. It opens a short dialog that
        creates the Field Service task already filled in: title "<Customer> - Visit",
        visit address (the contact or one of its addresses), project, technicians,
        date, duration and recurrence presets (weekly, every 2 weeks, monthly or custom).
        On weekly recurrences several days can be chosen (e.g. Monday and Thursday): one
        recurring visit is scheduled per day, each with the native task recurrence.
        It warns when the customer already has recurring visits in progress, warns before
        scheduling a recurrence the project does not allow, and shows the next visit on the button.
    """,
    'author': 'Ganemo',
    'maintainer': 'Ganemo',
    'company': 'Ganemo',
    'website': 'https://www.ganemo.co',
    'depends': [
        'industry_fsm',
    ],
    'data': [
        'security/ir.model.access.csv',
        'wizard/fsm_schedule_visit_wizard_views.xml',
        'views/res_partner_views.xml',
    ],
    'icon': '/fsm_partner_schedule_visit/static/description/icon.png',
    'images': ['static/description/banner.png'],
    'license': 'OPL-1',
    'installable': True,
    'auto_install': False,
    'application': False,
    'currency': 'USD',
    'price': 69.0,
    'module_type': 'official',
}
