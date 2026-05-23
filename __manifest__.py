{
    'name': 'Anticipos',
    'version': '18.0.1.0.0',
    'summary': 'Manejo de Anticipos de Clientes y Proveedores usando account.move',
    'description': '''
        Módulo para gestionar anticipos (CxC y CxP) usando facturas nativas.
        Genera automáticamente asientos puente al completar el pago del anticipo.
    ''',
    'category': 'Accounting/Accounting',
    'author': 'Ing. Gabriel Torrealba** (Software Engineer)',
    'depends': ['base', 'account', 'sale', 'purchase'],
    'data': [
        'security/ir.model.access.csv',
        'data/advance_journal_data.xml',
        'views/res_config_settings_views.xml',
        'views/account_journal_views.xml',
        'views/account_move_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
