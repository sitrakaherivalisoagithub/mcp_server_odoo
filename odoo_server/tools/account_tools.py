import logging
from typing import Any

from mcp.server import Server
import mcp.types as types

from odoo_server.odoo_connector import OdooConnector

logger = logging.getLogger(__name__)

def register_account_tools(app: Server, odoo: OdooConnector) -> tuple[list[types.Tool], callable]:
    """
    Returns accounting-related tools and their handler.
    """

    account_tools = [
        types.Tool(
            name="list_invoices",
            description="List invoices with optional filters by state, customer, and date range.",
            inputSchema={
                "type": "object",
                "properties": {
                    "state": {
                        "type": "string",
                        "description": "Filter by invoice state ('draft', 'posted', 'paid').",
                        "enum": ["draft", "posted", "paid"],
                    },
                    "partner_name": {"type": "string", "description": "Filter by customer name."},
                    "date_from": {"type": "string", "description": "Start of the date range (YYYY-MM-DD)."},
                    "date_to": {"type": "string", "description": "End of the date range (YYYY-MM-DD)."},
                },
            },
        ),
        types.Tool(
            name="get_invoice_details",
            description="Retrieve the details of a specific invoice (amounts, lines, taxes).",
            inputSchema={
                "type": "object",
                "properties": {
                    "invoice_id": {"type": "integer", "description": "The ID of the invoice."},
                },
                "required": ["invoice_id"],
            },
        ),
        types.Tool(
            name="list_customer_payments",
            description="List the payments recorded for a specific customer.",
            inputSchema={
                "type": "object",
                "properties": {
                    "partner_name": {"type": "string", "description": "The name of the customer."},
                },
                "required": ["partner_name"],
            },
        ),
    ]

    async def call_account_tool(name: str, arguments: dict[str, Any] | None) -> list[types.ContentBlock]:
        """Handles the execution of accounting-related tools."""
        logger.debug(f"Executing account tool: {name} with args: {arguments}")
        arguments = arguments or {}
        result = {}

        try:
            if name == "list_invoices":
                domain = [('move_type', '=', 'out_invoice')]
                if state := arguments.get('state'):
                    domain.append(('state', '=', state))
                if partner_name := arguments.get('partner_name'):
                    partner_ids = odoo.execute('res.partner', 'search', [[('name', 'ilike', partner_name)]])
                    if not partner_ids:
                        result = {"error": f"Customer '{partner_name}' not found."}
                    else:
                        domain.append(('partner_id', 'in', partner_ids))
                if 'error' not in result:
                    if date_from := arguments.get('date_from'):
                        domain.append(('invoice_date', '>=', date_from))
                    if date_to := arguments.get('date_to'):
                        domain.append(('invoice_date', '<=', date_to))
                    fields = ['name', 'invoice_date', 'partner_id', 'amount_total', 'state']
                    invoices = odoo.execute('account.move', 'search_read', [domain], {'fields': fields})
                    result = {"invoices": invoices}

            elif name == "get_invoice_details":
                invoice_id = arguments.get('invoice_id')
                if not invoice_id:
                    result = {"error": "Invoice ID is required."}
                else:
                    domain = [('id', '=', invoice_id), ('move_type', '=', 'out_invoice')]
                    fields = [
                        'name', 'invoice_date', 'partner_id', 'state',
                        'amount_untaxed', 'amount_tax', 'amount_total',
                        'invoice_line_ids',
                    ]
                    invoice = odoo.execute('account.move', 'search_read', [domain], {'fields': fields, 'limit': 1})
                    if not invoice:
                        result = {"error": f"Invoice with ID {invoice_id} not found or it's not a customer invoice."}
                    else:
                        invoice_details = invoice[0]
                        line_ids = invoice_details.get('invoice_line_ids', [])
                        if line_ids:
                            line_fields = ['product_id', 'name', 'quantity', 'price_unit', 'price_subtotal']
                            lines_data = odoo.execute('account.move.line', 'read', [line_ids], {'fields': line_fields})
                            invoice_details['invoice_lines'] = lines_data
                        result = {"invoice_details": invoice_details}

            elif name == "list_customer_payments":
                partner_name = arguments.get('partner_name')
                if not partner_name:
                    result = {"error": "Customer name is required."}
                else:
                    partner_ids = odoo.execute('res.partner', 'search', [[('name', 'ilike', partner_name)]])
                    if not partner_ids:
                        result = {"error": f"Customer '{partner_name}' not found."}
                    else:
                        payment_domain = [('partner_id', 'in', partner_ids)]
                        payment_fields = ['name', 'date', 'amount', 'journal_id', 'state']
                        payments = odoo.execute('account.payment', 'search_read', [payment_domain], {'fields': payment_fields})
                        result = {"customer_payments": payments}
            
            else:
                result = {"error": f"Unknown accounting tool: {name}"}

        except Exception as e:
            logger.error(f"Error calling account tool '{name}': {e}", exc_info=True)
            return [types.TextContent(type="text", text=f"Error executing tool '{name}': {e}")]

        return [types.TextContent(type="text", text=str(result))]

    return account_tools, call_account_tool
