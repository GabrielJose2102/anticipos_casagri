from odoo import models, fields

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    advance_customer_journal_id = fields.Many2one(
        related='company_id.advance_customer_journal_id',
        readonly=False,
        string='Diario de Anticipo de Cliente por Defecto'
    )
    advance_supplier_journal_id = fields.Many2one(
        related='company_id.advance_supplier_journal_id',
        readonly=False,
        string='Diario de Anticipo a Proveedor por Defecto'
    )