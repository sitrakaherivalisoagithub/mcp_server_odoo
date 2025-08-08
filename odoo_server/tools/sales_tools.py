import logging
from typing import Any

from mcp.server import Server
import mcp.types as types

from odoo_server.odoo_connector import OdooConnector

logger = logging.getLogger(__name__)

def register_sales_tools(app: Server, odoo: OdooConnector) -> tuple[list[types.Tool], callable]:
    """
    Returns sales-related tools and their handler.
    """

    sales_tools = [
        types.Tool(
            name="find_quotations",
            description="Finds quotations (sale orders) in Odoo. You can filter by customer name, creation date, or state.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "customer_name": {"type": "string", "description": "Part of the customer's name to search for."},
                        "date_from": {"type": "string", "description": "Start date for creation (e.g., 'YYYY-MM-DD')."},
                        "date_to": {"type": "string", "description": "End date for creation (e.g., 'YYYY-MM-DD')."},
                        "state": {
                            "type": "string",
                            "description": "State of the quotation.",
                            "enum": ["draft", "sent", "sale", "done", "cancel"],
                        },
                    },
                },
            ),
            types.Tool(
                name="create_quotation",
                description="Creates a new quotation. Requires a customer ID and a list of order lines.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "partner_id": {"type": "integer", "description": "ID of the customer (res.partner)."},
                        "order_lines": {
                            "type": "array",
                            "description": "List of products for the quotation.",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "product_id": {"type": "integer", "description": "ID of the product (product.product)."},
                                    "product_uom_qty": {"type": "number", "description": "Quantity of the product."},
                                    "price_unit": {"type": "number", "description": "Price per unit. If not provided, Odoo will use the default price."},
                                },
                                "required": ["product_id", "product_uom_qty"],
                            },
                        },
                    },
                    "required": ["partner_id", "order_lines"],
                },
            ),
            types.Tool(
                name="confirm_quotation",
                description="Confirms a quotation by its ID, turning it into a sales order.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "quotation_id": {"type": "integer", "description": "ID of the quotation (sale.order) to confirm."},
                    },
                    "required": ["quotation_id"],
            },
        ),
    ]

    async def call_sales_tool(name: str, arguments: dict[str, Any] | None) -> list[types.ContentBlock]:
        """Handles the execution of sales-related tools."""
        logger.debug(f"Executing sales tool: {name} with args: {arguments}")
        arguments = arguments or {}
        
        try:
            if name == "find_quotations":
                domain = []
                if customer_name := arguments.get('customer_name'):
                    partner_ids = odoo.execute('res.partner', 'search', [[['name', 'ilike', customer_name]]])
                    if not partner_ids:
                        return [types.TextContent(type="text", text="[]")]
                    domain.append(['partner_id', 'in', partner_ids])

                if date_from := arguments.get('date_from'):
                    domain.append(['create_date', '>=', date_from])
                if date_to := arguments.get('date_to'):
                    domain.append(['create_date', '<=', date_to])
                if state := arguments.get('state'):
                    domain.append(['state', '=', state])
                
                fields = ['id', 'name', 'partner_id', 'date_order', 'amount_total', 'state']
                quotations = odoo.execute('sale.order', 'search_read', [domain], {'fields': fields, 'limit': 20})
                results = quotations if isinstance(quotations, list) else []
                return [types.TextContent(type="text", text=str(results))]

            elif name == "create_quotation":
                if not (partner_id := arguments.get("partner_id")) or not (order_lines_data := arguments.get("order_lines")):
                    return [types.TextContent(type="text", text="Error: 'partner_id' and 'order_lines' are required.")]

                order_lines = []
                for line in order_lines_data:
                    line_vals = {'product_id': line['product_id'], 'product_uom_qty': line['product_uom_qty']}
                    if 'price_unit' in line:
                        line_vals['price_unit'] = line['price_unit']
                    order_lines.append((0, 0, line_vals))

                vals = {'partner_id': partner_id, 'order_line': order_lines}
                new_id = odoo.execute('sale.order', 'create', [vals])

                if isinstance(new_id, int):
                    created_quotation = odoo.execute('sale.order', 'read', [new_id], {'fields': ['id', 'name', 'state']})
                    results = {'status': 'created', 'quotation': created_quotation}
                else:
                    results = {'error': 'Failed to create quotation', 'details': new_id}
                return [types.TextContent(type="text", text=str(results))]

            elif name == "confirm_quotation":
                if not (quotation_id := arguments.get("quotation_id")):
                    return [types.TextContent(type="text", text="Error: 'quotation_id' is required.")]

                result = odoo.execute('sale.order', 'action_confirm', [[quotation_id]])
                
                if result is True:
                    updated_order = odoo.execute('sale.order', 'read', [quotation_id], {'fields': ['id', 'name', 'state']})
                    results = {'status': 'confirmed', 'order': updated_order}
                else:
                    results = {'error': 'Failed to confirm quotation', 'details': result}
                return [types.TextContent(type="text", text=str(results))]

        except Exception as e:
            logger.error(f"Error calling sales tool '{name}': {e}", exc_info=True)
            return [types.TextContent(type="text", text=f"Error executing tool '{name}': {e}")]

    return sales_tools, call_sales_tool
