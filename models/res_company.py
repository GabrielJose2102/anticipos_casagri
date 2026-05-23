from odoo import models, fields

class ResCompany(models.Model):
    _inherit = 'res.company'

    advance_customer_journal_id = fields.Many2one(
        'account.journal',
        string='Diario de Anticipo de Cliente por Defecto',
        domain="[('type', '=', 'sale'), ('is_advance_journal', '=', True)]"
    )
    advance_supplier_journal_id = fields.Many2one(
        'account.journal',
        string='Diario de Anticipo a Proveedor por Defecto',
        domain="[('type', '=', 'purchase'), ('is_advance_journal', '=', True)]"
    )