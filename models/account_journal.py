import ast
from odoo import models, fields, api

class AccountJournal(models.Model):
    _inherit = 'account.journal'

    is_advance_journal = fields.Boolean(
        string='Es diario de anticipo',
        default=False,
        help='Indica si este diario se utilizará para registrar documentos de anticipo.'
    )

    @api.model
    def _setup_advance_bridge_journal(self):
        for company in self.env['res.company'].search([]):
            journal = self.search([('code', '=', 'PUANT'), ('company_id', '=', company.id)], limit=1)
            if not journal:
                self.create({
                    'name': 'Puente de Anticipo',
                    'code': 'PUANT',
                    'type': 'general',
                    'company_id': company.id,
                    'show_on_dashboard': False,
                })

    def open_action(self):
        # Interceptamos la acción del tablero (Dashboard) para evitar que Odoo borre nuestro filtro
        action = super().open_action()
        
        # Si es un diario de ventas/compras normal (y NO uno de anticipos)
        if self.type in ('sale', 'purchase') and not self.is_advance_journal:
            domain = action.get('domain', [])
            if isinstance(domain, str):
                try:
                    domain = ast.literal_eval(domain)
                except (ValueError, SyntaxError):
                    domain = []
            
            if isinstance(domain, list):
                domain.append(('is_advance_document', '!=', True))
                action['domain'] = domain
                
        return action