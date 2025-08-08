import logging
from typing import Any

from mcp.server import Server
import mcp.types as types

from odoo_server.odoo_connector import OdooConnector

logger = logging.getLogger(__name__)

def register_purchase_tools(app: Server, odoo: OdooConnector) -> tuple[list[types.Tool], callable]:
    """
    Returns purchase-related tools and their handler.
    """

    purchase_tools = [
        types.Tool(
            name="find_purchase_orders",
            description="Finds purchase orders in Odoo. You can filter by vendor name, state, or order date.",
            inputSchema={
                "type": "object",
                "properties": {
                    "vendor_name": {"type": "string", "description": "Part of the vendor's name to search for."},
                    "state": {
                        "type": "string",
                        "description": "State of the purchase order.",
                        "enum": ["draft", "sent", "to approve", "purchase", "done", "cancel"],
                    },
                    "date_from": {"type": "string", "description": "Start date for order date (e.g., 'YYYY-MM-DD')."},
                },
            },
        ),
        types.Tool(
            name="create_purchase_order",
            description="Creates a new purchase order. Requires a vendor ID and a list of order lines.",
            inputSchema={
                "type": "object",
                "properties": {
                    "partner_id": {"type": "integer", "description": "ID of the vendor (res.partner)."},
                    "order_lines": {
                        "type": "array",
                        "description": "List of products for the purchase order.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "product_id": {"type": "integer", "description": "ID of the product (product.product)."},
                                "product_qty": {"type": "number", "description": "Quantity of the product."},
                                "price_unit": {"type": "number", "description": "Price per unit."},
                            },
                            "required": ["product_id", "product_qty", "price_unit"],
                        },
                    },
                },
                "required": ["partner_id", "order_lines"],
            },
        ),
        types.Tool(
            name="confirm_purchase_order",
            description="Confirms a purchase order by its ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "order_id": {"type": "integer", "description": "ID of the purchase order (purchase.order) to confirm."},
                },
                "required": ["order_id"],
            },
        ),
    ]

    async def call_purchase_tool(name: str, arguments: dict[str, Any] | None) -> list[types.ContentBlock]:
        """Handles the execution of purchase-related tools."""
        logger.debug(f"Executing purchase tool: {name} with args: {arguments}")
        arguments = arguments or {}
        
        try:
            if name == "find_purchase_orders":
                domain = []
                if vendor_name := arguments.get('vendor_name'):
                    partner_ids = odoo.execute('res.partner', 'search', [[['name', 'ilike', vendor_name]]])
                    if not partner_ids:
                        return [types.TextContent(type="text", text="[]")]
                    domain.append(['partner_id', 'in', partner_ids])
                
                if state := arguments.get('state'):
                    domain.append(['state', '=', state])
                
                if date_from := arguments.get('date_from'):
                    domain.append(['date_order', '>=', date_from])

                fields = ['id', 'name', 'partner_id', 'date_order', 'amount_total', 'state']
                orders = odoo.execute('purchase.order', 'search_read', [domain], {'fields': fields, 'limit': 20})
                results = orders if isinstance(orders, list) else []
                return [types.TextContent(type="text", text=str(results))]

            elif name == "create_purchase_order":
                if not (partner_id := arguments.get("partner_id")) or not (order_lines_data := arguments.get("order_lines")):
                    return [types.TextContent(type="text", text="Error: 'partner_id' and 'order_lines' are required.")]

                order_lines = []
                for line in order_lines_data:
                    line_vals = {
                        'product_id': line['product_id'],
                        'product_qty': line['product_qty'],
                        'price_unit': line['price_unit'],
                        'name': 'Product Line', # Odoo requires a name for the line
                        'date_planned': '2023-12-31', # Odoo requires a planned date
                    }
                    order_lines.append((0, 0, line_vals))

                vals = {'partner_id': partner_id, 'order_line': order_lines}
                new_id = odoo.execute('purchase.order', 'create', [vals])

                if isinstance(new_id, int):
                    created_order = odoo.execute('purchase.order', 'read', [new_id], {'fields': ['id', 'name', 'state']})
                    results = {'status': 'created', 'purchase_order': created_order}
                else:
                    results = {'error': 'Failed to create purchase order', 'details': new_id}
                return [types.TextContent(type="text", text=str(results))]

            elif name == "confirm_purchase_order":
                if not (order_id := arguments.get("order_id")):
                    return [types.TextContent(type="text", text="Error: 'order_id' is required.")]

                # The method to confirm a purchase order is 'button_confirm'
                result = odoo.execute('purchase.order', 'button_confirm', [[order_id]])
                
                # The action doesn't return a simple boolean, so we check the new state
                updated_order = odoo.execute('purchase.order', 'read', [order_id], {'fields': ['id', 'name', 'state']})
                if updated_order and updated_order[0]['state'] in ['purchase', 'to approve']:
                     results = {'status': 'confirmed', 'order': updated_order[0]}
                else:
                    results = {'error': 'Failed to confirm purchase order', 'details': updated_order}
                return [types.TextContent(type="text", text=str(results))]

        except Exception as e:
            logger.error(f"Error calling purchase tool '{name}': {e}", exc_info=True)
            return [types.TextContent(type="text", text=f"Error executing tool '{name}': {e}")]

    return purchase_tools, call_purchase_tool
