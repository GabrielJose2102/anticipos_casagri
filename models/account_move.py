from odoo import models, fields, api, Command, _
from odoo.exceptions import UserError
from lxml import etree

class AccountMove(models.Model):
    _inherit = 'account.move'

    is_advance_document = fields.Boolean(
        string='Es documento de anticipo',
        default=False,
        copy=False,
        help='Indica si esta factura se utiliza para registrar un anticipo.'
    )

    advance_bridge_move_id = fields.Many2one(
        comodel_name='account.move',
        string='Asiento Puente de Anticipo',
        copy=False,
        readonly=True,
        help='Referencia al asiento contable puente generado automáticamente.'
    )

    is_advance_bridge = fields.Boolean(
        string='Es asiento puente de anticipo',
        default=False,
        copy=False
    )

    advance_total_base_amount = fields.Monetary(
        string='Total Moneda Base',
        compute='_compute_advance_total_base',
        currency_field='company_currency_id'
    )

    advance_sale_order_id = fields.Many2one(
        comodel_name='sale.order',
        string='Orden de Venta',
        copy=False,
        help='Permite relacionar una orden de venta a este documento de anticipo.'
    )

    advance_purchase_order_id = fields.Many2one(
        comodel_name='purchase.order',
        string='Orden de Compra',
        copy=False,
        help='Permite relacionar una orden de compra a este documento de anticipo.'
    )

    @api.depends('invoice_line_ids.price_subtotal', 'is_advance_document', 'invoice_currency_rate', 'currency_id')
    def _compute_advance_total_base(self):
        for move in self:
            if move.is_advance_document:
                rate = getattr(move, 'invoice_currency_rate', 1.0) or 1.0
                if move.currency_id == move.company_id.currency_id:
                    rate = 1.0
                total_foreign = sum(l.price_subtotal for l in move.invoice_line_ids)
                
                # Lógica inteligente: decidir si multiplicar o dividir la tasa
                if rate > 1.0:
                    divide = False
                    weak_currencies = ('VES', 'VED', 'COP', 'ARS', 'CLP', 'MXN', 'BRL', 'PEN', 'BOB', 'PYG')
                    strong_currencies = ('USD', 'EUR', 'GBP', 'CHF')
                    
                    if move.currency_id.name in weak_currencies and move.company_id.currency_id.name in strong_currencies:
                        divide = True
                    elif move.currency_id.name in strong_currencies and move.company_id.currency_id.name in weak_currencies:
                        divide = False
                    else:
                        if move.company_id.currency_id.rate < move.currency_id.rate:
                            divide = True
                        elif move.company_id.currency_id.rate > move.currency_id.rate and move.currency_id.rate != 1.0:
                            divide = True

                    move.advance_total_base_amount = move.company_currency_id.round(total_foreign / rate if divide else total_foreign * rate)
                elif rate > 0.0:
                    move.advance_total_base_amount = move.company_currency_id.round(total_foreign * rate)
                else:
                    move.advance_total_base_amount = 0.0
            else:
                move.advance_total_base_amount = 0.0

    advance_bridge_count = fields.Integer(
        string='Cantidad de Asientos Puente',
        compute='_compute_advance_bridge_count'
    )

    def _compute_advance_bridge_count(self):
        for move in self:
            move.advance_bridge_count = 1 if move.advance_bridge_move_id else 0

    advance_applied_amount = fields.Monetary(
        string='Monto Aplicado',
        compute='_compute_advance_application_details',
        currency_field='currency_id'
    )
    advance_pending_amount = fields.Monetary(
        string='Monto Pendiente',
        compute='_compute_advance_application_details',
        currency_field='currency_id'
    )
    advance_application_state = fields.Selection([
        ('not_applied', 'Sin Aplicar'),
        ('partial', 'Parcial'),
        ('applied', 'Aplicado')
    ], string='Estado de Cruce', compute='_compute_advance_application_details')

    @api.depends(
        'is_advance_document', 'state', 'amount_total',
        'advance_bridge_move_id.line_ids.amount_residual',
        'advance_bridge_move_id.line_ids.amount_residual_currency'
    )
    def _compute_advance_application_details(self):
        for move in self:
            if not move.is_advance_document:
                move.advance_applied_amount = 0.0
                move.advance_pending_amount = 0.0
                move.advance_application_state = 'not_applied'
                continue

            total = move.amount_total
            pending = total

            if move.advance_bridge_move_id:
                # Buscamos la línea de CxC o CxP en el asiento puente para ver su saldo residual
                ar_ap_lines = move.advance_bridge_move_id.line_ids.filtered(
                    lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                if ar_ap_lines:
                    if move.currency_id and move.currency_id != move.company_id.currency_id:
                        pending = sum(abs(l.amount_residual_currency) for l in ar_ap_lines)
                    else:
                        pending = sum(abs(l.amount_residual) for l in ar_ap_lines)
            
            currency = move.currency_id or move.company_id.currency_id
            move.advance_pending_amount = currency.round(pending)
            move.advance_applied_amount = currency.round(total - pending)

            if currency.is_zero(move.advance_applied_amount):
                move.advance_application_state = 'not_applied'
            elif currency.is_zero(move.advance_pending_amount):
                move.advance_application_state = 'applied'
            else:
                move.advance_application_state = 'partial'

    available_advance_count = fields.Integer(
        string='Anticipos Disponibles',
        compute='_compute_available_advance_count'
    )

    @api.depends('partner_id', 'move_type', 'is_advance_document')
    def _compute_available_advance_count(self):
        for move in self:
            if not move.is_advance_document and move.move_type in ('out_invoice', 'in_invoice') and move.partner_id:
                domain = [
                    ('partner_id', '=', move.partner_id.id),
                    ('is_advance_document', '=', True),
                    ('move_type', '=', move.move_type),
                    ('payment_state', 'in', ('paid', 'in_payment')),
                    ('advance_bridge_move_id', '=', False),
                    ('state', '=', 'posted'),
                    ('company_id', '=', move.company_id.id)
                ]
                move.available_advance_count = self.env['account.move'].search_count(domain)
            else:
                move.available_advance_count = 0

    def action_apply_available_advances(self):
        self.ensure_one()
        if self.state != 'posted':
            raise UserError(_("La factura debe estar publicada para disponer los anticipos."))
            
        domain = [
            ('partner_id', '=', self.partner_id.id),
            ('is_advance_document', '=', True),
            ('move_type', '=', self.move_type),
            ('payment_state', 'in', ('paid', 'in_payment')),
            ('advance_bridge_move_id', '=', False),
            ('state', '=', 'posted'),
            ('company_id', '=', self.company_id.id)
        ]
        advances = self.env['account.move'].search(domain)
        for advance in advances:
            # Reutilizamos la función del botón individual
            advance.action_generate_advance_bridge()
            
        # Refresca automáticamente la vista para mostrar los créditos pendientes al fondo

    def action_register_payment(self):
        # Interceptamos el botón de pago para forzar la tasa manual de la factura en el asistente de pagos
        action = super().action_register_payment()
        if isinstance(action, dict) and action.get('context') and len(self) == 1:
            if self.is_advance_document:
                rate = getattr(self, 'invoice_currency_rate', False)
                if rate:
                    # Inyectamos la tasa usando los nombres de campos más comunes en las localizaciones
                    action['context'].update({
                        'default_invoice_currency_rate': rate,
                        'default_manual_currency_exchange_rate': rate,
                        'default_manual_currency_rate': rate,
                        'default_exchange_rate': rate,
                        'default_apply_manual_currency_rate': True,
                    })
        return action

    def action_view_advance_bridge(self):
        self.ensure_one()
        if self.advance_bridge_move_id:
            return {
                'name': _('Asiento Puente'),
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'view_mode': 'form',
                'res_id': self.advance_bridge_move_id.id,
            }
        return False

    @api.depends('is_advance_document', 'move_type', 'company_id')
    def _compute_journal_id(self):
        super()._compute_journal_id()
        for move in self:
            if move.is_advance_document:
                company = move.company_id or self.env.company
                if move.move_type == 'out_invoice' and company.advance_customer_journal_id:
                    move.journal_id = company.advance_customer_journal_id
                elif move.move_type == 'in_invoice' and company.advance_supplier_journal_id:
                    move.journal_id = company.advance_supplier_journal_id
            elif move.journal_id and move.journal_id.is_advance_journal:
                # Evitar que una factura normal tome por defecto el diario de anticipos
                normal_journal = self.env['account.journal'].search([
                    ('type', '=', move.move_type),
                    ('company_id', '=', move.company_id.id or self.env.company.id),
                    ('is_advance_journal', '=', False)
                ], limit=1)
                if normal_journal:
                    move.journal_id = normal_journal

    def _compute_suitable_journal_ids(self):
        # Modificamos la lista de diarios permitidos en el formulario
        super()._compute_suitable_journal_ids()
        # El campo 'is_advance_journal' podría no existir durante la instalación del módulo.
        # Hacemos una comprobación para evitar que el servidor falle al cargar.
        if 'is_advance_journal' in self.env['account.journal']._fields:
            for move in self:
                if move.is_advance_document:
                    move.suitable_journal_ids = move.suitable_journal_ids.filtered(
                        lambda j: j.is_advance_journal
                    )
                else:
                    move.suitable_journal_ids = move.suitable_journal_ids.filtered(
                        lambda j: not j.is_advance_journal
                    )

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        res = super().get_view(view_id, view_type, **options)
        if view_type == 'form':
            doc = etree.fromstring(res['arch'])
            # Ocultamos dinámicamente los campos/etiquetas de autocompletado nativos y del módulo Compras
            for node in doc.xpath("//field[contains(@name, 'vendor_bill_id')] | //label[contains(@for, 'vendor_bill_id')]"):
                inv = node.get('invisible')
                if inv and 'is_advance_document' not in inv:
                    node.set('invisible', f"({inv}) or is_advance_document")
                elif not inv:
                    node.set('invisible', 'is_advance_document')

            # Ocultar pestaña "Otra Información" dinámicamente para los anticipos
            for node in doc.xpath("//page[@name='other_info']"):
                inv = node.get('invisible')
                if inv and 'is_advance_document' not in inv:
                    node.set('invisible', f"({inv}) or is_advance_document")
                elif not inv:
                    node.set('invisible', 'is_advance_document')

            res['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    def _check_advance_bridge(self):
        # Asegurarnos de que el estado de pago está totalmente recalculado antes de evaluar
        self.env.flush_all()
        for move in self:
            # Si el anticipo pierde el estado de pago, reversamos el puente automáticamente
            if move.payment_state not in ('paid', 'in_payment') and move.advance_bridge_move_id:
                # Verificar que el asiento puente no se haya utilizado ya para cruzar otras facturas
                if move.advance_application_state != 'not_applied':
                    raise UserError(_("No puede cancelar o deshacer el pago de este anticipo porque ya ha sido aplicado parcial o totalmente a otras facturas. Revierta los cruces primero."))
                move._reverse_advance_bridge_entry()

    def action_generate_advance_bridge(self):
        self.ensure_one()
        if self.payment_state not in ('paid', 'in_payment'):
            raise UserError(_("El documento de anticipo debe estar pagado para disponer el saldo a favor."))
        self._create_advance_bridge_entry()

    def _create_advance_bridge_entry(self):
        """
        Genera y publica el asiento puente contable.
        Este asiento anula el ingreso/gasto temporal del anticipo y crea un
        crédito/débito aplicable en la cuenta por cobrar/pagar del contacto.
        """
        for move in self:
            if move.advance_bridge_move_id:
                continue

            partner = move.partner_id.with_company(move.company_id)
            if not partner:
                raise UserError(_("Se requiere un contacto para generar el asiento puente de anticipo."))

            debit_account, credit_account = None, None
            amount_company_currency = 0.0
            amount_foreign_currency = 0.0
            
            if move.move_type == 'out_invoice':
                # Anticipo de Cliente:
                # Asiento original: Dr: CxC, Cr: Ingreso Temporal
                # Asiento Puente:   Dr: Ingreso Temporal, Cr: CxC
                # Resultado: El Ingreso Temporal queda en cero y se genera un crédito en CxC.
                
                # La cuenta a acreditar es la de Cuentas por Cobrar.
                credit_account = partner.property_account_receivable_id
                if not credit_account:
                    raise UserError(_("Configure la cuenta de 'Cobrar a' para el contacto %s.") % partner.name)

                # La cuenta a debitar es la de Ingreso usada en la factura de anticipo.
                # Buscamos la línea de apunte que no sea la de CxC.
                income_line = move.line_ids.filtered(lambda l: l.account_id.account_type != 'asset_receivable' and l.credit > 0)
                if not income_line:
                    raise UserError(_("No se pudo encontrar la línea de ingreso en la factura de anticipo '%s' para generar el asiento puente.") % move.name)
                debit_account = income_line[0].account_id
                amount_company_currency = sum(income_line.mapped('credit'))
                amount_foreign_currency = abs(sum(income_line.mapped('amount_currency')))
                
            elif move.move_type == 'in_invoice':
                # Anticipo a Proveedor:
                # Asiento original: Dr: Gasto Temporal, Cr: CxP
                # Asiento Puente:   Dr: CxP, Cr: Gasto Temporal
                # Resultado: El Gasto Temporal queda en cero y se genera un débito en CxP.

                # La cuenta a debitar es la de Cuentas por Pagar.
                debit_account = partner.property_account_payable_id
                if not debit_account:
                    raise UserError(_("Configure la cuenta de 'Pagar a' para el contacto %s.") % partner.name)

                # La cuenta a acreditar es la de Gasto usada en la factura de anticipo.
                # Buscamos la línea de apunte que no sea la de CxP.
                expense_lines = move.line_ids.filtered(lambda l: l.account_id.account_type != 'liability_payable' and l.debit > 0)
                if not expense_lines:
                    raise UserError(_("No se pudo encontrar la línea de gasto en la factura de anticipo '%s' para generar el asiento puente.") % move.name)
                credit_account = expense_lines[0].account_id
                amount_company_currency = sum(expense_lines.mapped('debit'))
                amount_foreign_currency = abs(sum(expense_lines.mapped('amount_currency')))
            
            else:
                continue

            has_foreign_currency = move.currency_id and move.currency_id != move.company_id.currency_id
            currency_id = move.currency_id.id if move.currency_id else move.company_id.currency_id.id

            line_vals = [
                Command.create({
                    'name': _('Anticipo: %s') % move.name,
                    'account_id': debit_account.id,
                    'debit': amount_company_currency,
                    'credit': 0.0,
                    'partner_id': partner.id,
                    'currency_id': currency_id,
                    'amount_currency': amount_foreign_currency if has_foreign_currency else amount_company_currency,
                }),
                Command.create({
                    'name': _('Anticipo: %s') % move.name,
                    'account_id': credit_account.id,
                    'debit': 0.0,
                    'credit': amount_company_currency,
                    'partner_id': partner.id,
                    'currency_id': currency_id,
                    'amount_currency': -amount_foreign_currency if has_foreign_currency else -amount_company_currency,
                }),
            ]

            bridge_journal = move.env['account.journal'].search([
                ('code', '=', 'PUANT'),
                ('company_id', '=', move.company_id.id)
            ], limit=1)
            if not bridge_journal:
                bridge_journal = move.env['account.journal'].sudo().create({
                    'name': 'Puente de Anticipo',
                    'code': 'PUANT',
                    'type': 'general',
                    'company_id': move.company_id.id,
                    'show_on_dashboard': False,
                })

            move_vals = {
                'move_type': 'entry',
                'date': move.date,
                'ref': _('Anticipo: %s') % move.name,
                'journal_id': bridge_journal.id,
                'company_id': move.company_id.id,
                'currency_id': move.currency_id.id,
                'line_ids': line_vals,
                'is_advance_bridge': True,
            }

            # Usamos sudo y un contexto limpio para la creación del apunte puente.
            bridge_move = move.env['account.move'].sudo().create(move_vals)
            bridge_move.action_post()
            
            # Asignamos la referencia al documento original
            move.sudo().write({'advance_bridge_move_id': bridge_move.id})

    def _reverse_advance_bridge_entry(self):
        """Revierte o cancela el asiento puente si el anticipo pierde su estado de pago."""
        for move in self:
            bridge_move = move.advance_bridge_move_id
            if not bridge_move:
                continue

            # Usamos sudo por si el usuario no tiene permisos en los diarios contables
            bridge_move_sudo = bridge_move.sudo()
            if bridge_move_sudo.state == 'posted':
                # Generar el asiento de reversión y conciliar automáticamente (cancel=True)
                reversals = bridge_move_sudo._reverse_moves([{
                    'ref': _('Reversión: %s') % bridge_move_sudo.ref,
                    'date': fields.Date.context_today(move),
                }], cancel=True)
                reversals.action_post()
            elif bridge_move_sudo.state == 'draft':
                bridge_move_sudo.button_cancel()

            # Desvincular el asiento puente original para permitir su regeneración en el futuro
            move.sudo().write({'advance_bridge_move_id': False})


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    advance_base_amount = fields.Monetary(
        string='Monto Moneda Base',
        compute='_compute_advance_base_amount',
        currency_field='company_currency_id'
    )

    @api.depends('price_subtotal', 'move_id.is_advance_document', 'move_id.invoice_currency_rate', 'move_id.currency_id')
    def _compute_advance_base_amount(self):
        for line in self:
            if line.move_id and line.move_id.is_advance_document:
                rate = getattr(line.move_id, 'invoice_currency_rate', 1.0) or 1.0
                if line.move_id.currency_id == line.company_currency_id:
                    rate = 1.0
                
                # Lógica inteligente para las líneas
                if rate > 1.0:
                    divide = False
                    weak_currencies = ('VES', 'VED', 'COP', 'ARS', 'CLP', 'MXN', 'BRL', 'PEN', 'BOB', 'PYG')
                    strong_currencies = ('USD', 'EUR', 'GBP', 'CHF')
                    
                    if line.move_id.currency_id.name in weak_currencies and line.company_currency_id.name in strong_currencies:
                        divide = True
                    elif line.move_id.currency_id.name in strong_currencies and line.company_currency_id.name in weak_currencies:
                        divide = False
                    else:
                        if line.company_currency_id.rate < line.move_id.currency_id.rate:
                            divide = True
                        elif line.company_currency_id.rate > line.move_id.currency_id.rate and line.move_id.currency_id.rate != 1.0:
                            divide = True

                    line.advance_base_amount = line.company_currency_id.round(line.price_subtotal / rate if divide else line.price_subtotal * rate)
                elif rate > 0.0:
                    line.advance_base_amount = line.company_currency_id.round(line.price_subtotal * rate)
                else:
                    line.advance_base_amount = 0.0
            else:
                line.advance_base_amount = 0.0

    def reconcile(self):
        # Validar que no se estén cruzando anticipos entre sí
        moves = self.mapped('move_id')
        advance_docs = moves.filtered('is_advance_document')
        bridge_docs = moves.filtered('is_advance_bridge')
        if advance_docs and (len(advance_docs) > 1 or bridge_docs):
            raise UserError(_("No puede aplicar un documento de anticipo a otro anticipo o asiento puente."))
            
        res = super().reconcile()
        moves = self.mapped('move_id').filtered('is_advance_document')
        if moves:
            moves._check_advance_bridge()
        return res


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _create_payments(self):
        # Rescatamos la factura de anticipo
        move = self.line_ids.mapped('move_id')
        if len(move) == 1 and move.is_advance_document:
            rate = getattr(move, 'invoice_currency_rate', False)
            if rate:
                # Inyectamos en contexto para que el pago lo atrape al generar su asiento contable
                self = self.with_context(force_advance_rate=rate)
        return super()._create_payments()

    def _create_payment_vals_from_wizard(self, batch_result):
        payment_vals = super()._create_payment_vals_from_wizard(batch_result)
        move = self.line_ids.mapped('move_id')
        if len(move) == 1 and move.is_advance_document:
            rate = getattr(move, 'invoice_currency_rate', False)
            if rate:
                # Tratar de inyectar en el account.payment directamente según los campos de la localización
                for field in ['invoice_currency_rate', 'manual_currency_exchange_rate', 'manual_currency_rate', 'exchange_rate', 'osv_currency_rate']:
                    if field in self.env['account.payment']._fields:
                        payment_vals[field] = rate
        return payment_vals

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def _prepare_move_vals(self, **kwargs):
        vals = super()._prepare_move_vals(**kwargs)
        rate = self._context.get('force_advance_rate')
        if rate:
            # Tratar de inyectar la tasa en el apunte contable del pago (account.move)
            for field in ['invoice_currency_rate', 'manual_currency_exchange_rate', 'manual_currency_rate', 'exchange_rate', 'osv_currency_rate']:
                if field in self.env['account.move']._fields:
                    vals[field] = rate
        return vals


class AdvanceHelpWizard(models.TransientModel):
    _name = 'advance.help.wizard'
    _description = 'Asistente de Ayuda para Anticipos'

    def _get_default_help_content(self):
        return """
        <div class="container-fluid" style="font-size: 14px;">
            <div class="row align-items-center">
                <div class="col-8">
                    <h2 class="text-primary mb-0"><i class="fa fa-info-circle"></i> Guía de Uso: Módulo de Anticipos</h2>
                </div>
                <div class="col-4 text-end">
                    <img src="/web/binary/company_logo" style="max-height: 60px; max-width: 100%;" alt="Logo Empresa"/>
                </div>
            </div>
            <div class="row mt-2">
                <div class="col-12">
                    <hr class="mt-0"/>
                    <p>Este módulo automatiza y facilita la gestión de anticipos (Cuentas por Cobrar y Cuentas por Pagar) utilizando el comportamiento nativo de las facturas de Odoo. A continuación, el flujo de trabajo detallado:</p>
                </div>
            </div>
            <div class="row mt-3">
                <div class="col-md-6">
                    <h4 class="text-info"><i class="fa fa-cogs"></i> 1. Configuración</h4>
                    <p>Vaya a <b>Contabilidad > Configuración > Ajustes</b> y establezca los "Diarios de Anticipo" por defecto. Compruebe que el contacto (Cliente/Proveedor) tenga correctamente asignadas sus cuentas contables de <i>Cobrar a</i> y <i>Pagar a</i>.</p>
                </div>
                <div class="col-md-6">
                    <h4 class="text-info"><i class="fa fa-pencil-square-o"></i> 2. Registro del Anticipo</h4>
                    <p>Cree el documento desde el menú de anticipos correspondiente. Agregue el monto usando una cuenta de <b>Ingreso o Gasto temporal</b>. Las columnas innecesarias (como el producto) se ocultarán para agilizar el registro.</p>
                </div>
            </div>
            <div class="row mt-3">
                <div class="col-md-6">
                    <h4 class="text-warning"><i class="fa fa-exchange"></i> 3. El Asiento Puente</h4>
                    <p>Al registrar el pago, el sistema genera automáticamente un <b>Asiento Puente</b>. Éste transfiere el importe desde la cuenta temporal hacia la cuenta de <i>Cuentas por Cobrar / Pagar</i> del contacto, dejando el saldo disponible.</p>
                </div>
                <div class="col-md-6">
                    <h4 class="text-success"><i class="fa fa-link"></i> 4. Cruce Contable (Aplicación)</h4>
                    <p>Una vez que el anticipo esté validado y pagado, abra cualquier factura definitiva del contacto. En la parte superior visualizará una alerta con un botón para <b>Habilitar para cruce</b> que desplegará el saldo a favor al final de la factura.</p>
                </div>
            </div>
            <hr class="mt-4 mb-3"/>
            <div class="row">
                <div class="col-12 text-muted text-center" style="font-size: 12px;">
                    <p><i class="fa fa-lightbulb-o"></i> Si se cancela o deshace el pago de un anticipo, el sistema reversará o eliminará el asiento puente para asegurar la coherencia contable.</p>
                </div>
            </div>
        </div>
        """

    help_content = fields.Html(string="Información", default=_get_default_help_content, readonly=True)

    def remove_move_reconcile(self):
        moves = self.mapped('move_id').filtered('is_advance_document')
        res = super().remove_move_reconcile()
        if moves:
            moves._check_advance_bridge()
        return res
