import logging
from typing import Any

from mcp.server import Server
import mcp.types as types

from odoo_server.odoo_connector import OdooConnector

logger = logging.getLogger(__name__)

def register_stock_tools(app: Server, odoo: OdooConnector) -> tuple[list[types.Tool], callable]:
    """
    Returns stock-related tools and their handler.
    """

    stock_tools = [
        types.Tool(
            name="find_stock_movements",
            description="Finds stock movements. Filters can be applied on product, movement type, state, and date.",
            inputSchema={
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "ID of the product to filter by."},
                    "product_name": {"type": "string", "description": "Name of the product to filter by."},
                    "picking_type_code": {
                        "type": "string",
                        "description": "Type of operation.",
                        "enum": ["incoming", "outgoing", "internal"],
                    },
                    "state": {
                        "type": "string",
                        "description": "State of the stock move.",
                        "enum": ["draft", "waiting", "assigned", "done", "cancel"],
                    },
                    "date_from": {"type": "string", "description": "Start date for the move (e.g., 'YYYY-MM-DD')."},
                },
            },
        ),
        types.Tool(
            name="create_internal_transfer",
            description="Creates an internal stock transfer between two locations.",
            inputSchema={
                "type": "object",
                "properties": {
                    "picking_type_id": {"type": "integer", "description": "ID of the internal transfer operation type."},
                    "location_id": {"type": "integer", "description": "ID of the source location."},
                    "location_dest_id": {"type": "integer", "description": "ID of the destination location."},
                    "move_lines": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "product_id": {"type": "integer", "description": "ID of the product."},
                                "product_uom_qty": {"type": "number", "description": "Quantity to move."},
                            },
                            "required": ["product_id", "product_uom_qty"],
                        },
                    },
                },
                "required": ["picking_type_id", "location_id", "location_dest_id", "move_lines"],
            },
        ),
        types.Tool(
            name="check_product_availability",
            description="Checks the available quantity of a product, optionally in a specific location.",
            inputSchema={
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "ID of the product to check."},
                    "location_id": {"type": "integer", "description": "Optional ID of the location to check within."},
                },
                "required": ["product_id"],
            },
        ),
        types.Tool(
            name="receive_product",
            description="Validates a receipt (stock picking) if it is ready.",
            inputSchema={
                "type": "object",
                "properties": {
                    "picking_id": {"type": "integer", "description": "ID of the stock picking to validate."},
                },
                "required": ["picking_id"],
            },
        ),
        types.Tool(
            name="list_inventory_adjustments",
            description="Lists inventory adjustments with their status and details.",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]

    async def call_stock_tool(name: str, arguments: dict[str, Any] | None) -> list[types.ContentBlock]:
        """Handles the execution of stock-related tools."""
        logger.debug(f"Executing stock tool: {name} with args: {arguments}")
        arguments = arguments or {}

        try:
            if name == "find_stock_movements":
                domain = []
                if product_id := arguments.get('product_id'):
                    domain.append(['product_id', '=', product_id])
                if product_name := arguments.get('product_name'):
                    domain.append(['product_id.name', 'ilike', product_name])
                if picking_type_code := arguments.get('picking_type_code'):
                    domain.append(['picking_type_id.code', '=', picking_type_code])
                if state := arguments.get('state'):
                    domain.append(['state', '=', state])
                if date_from := arguments.get('date_from'):
                    domain.append(['date', '>=', date_from])
                
                fields = ['id', 'display_name', 'product_id', 'product_uom_qty', 'location_id', 'location_dest_id', 'state', 'date']
                moves = odoo.execute('stock.move', 'search_read', [domain], {'fields': fields, 'limit': 50})
                return [types.TextContent(type="text", text=str(moves))]

            elif name == "create_internal_transfer":
                lines = [
                    (0, 0, {'product_id': line['product_id'], 'product_uom_qty': line['product_uom_qty'], 'name': 'Transfer'})
                    for line in arguments.get('move_lines', [])
                ]
                vals = {
                    'picking_type_id': arguments['picking_type_id'],
                    'location_id': arguments['location_id'],
                    'location_dest_id': arguments['location_dest_id'],
                    'move_ids_without_package': lines,
                }
                new_id = odoo.execute('stock.picking', 'create', [vals])
                if isinstance(new_id, int):
                    result = {'status': 'created', 'picking_id': new_id}
                else:
                    result = {'error': 'Failed to create transfer', 'details': new_id}
                return [types.TextContent(type="text", text=str(result))]

            elif name == "check_product_availability":
                product_id = arguments['product_id']
                location_id = arguments.get('location_id')
                
                if location_id:
                    quants = odoo.execute('stock.quant', 'search_read', [[('product_id', '=', product_id), ('location_id', '=', location_id)]], {'fields': ['quantity']})
                    total_qty = sum(q['quantity'] for q in quants) if isinstance(quants, list) else 0
                    result = {'product_id': product_id, 'location_id': location_id, 'quantity_available': total_qty}
                else:
                    product_data = odoo.execute('product.product', 'read', [product_id], {'fields': ['qty_available']})
                    result = product_data[0] if isinstance(product_data, list) else {'error': 'Product not found'}
                return [types.TextContent(type="text", text=str(result))]

            elif name == "receive_product":
                picking_id = arguments['picking_id']
                picking = odoo.execute('stock.picking', 'read', [picking_id], {'fields': ['state']})
                if not picking or not isinstance(picking, list):
                     return [types.TextContent(type="text", text=f"Error: Picking ID {picking_id} not found.")]
                
                if picking[0]['state'] != 'assigned':
                    return [types.TextContent(type="text", text=f"Error: Picking is not in 'assigned' state. Current state: {picking[0]['state']}." )]

                # The action_done method is deprecated, button_validate is the new standard
                validation_result = odoo.execute('stock.picking', 'button_validate', [[picking_id]])
                
                # Check the result by re-reading the state
                final_state = odoo.execute('stock.picking', 'read', [picking_id], {'fields': ['state']})
                if final_state and final_state[0]['state'] == 'done':
                    result = {'status': 'validated', 'picking_id': picking_id}
                else:
                    result = {'error': 'Validation failed', 'details': validation_result, 'final_state': final_state[0]['state'] if final_state else 'unknown'}
                return [types.TextContent(type="text", text=str(result))]

            elif name == "list_inventory_adjustments":
                # Note: stock.inventory is for older Odoo versions. Newer versions use stock.quant directly.
                # This implementation uses 'stock.quant' which is the modern equivalent.
                fields = ['id', 'product_id', 'location_id', 'inventory_quantity', 'inventory_date']
                adjustments = odoo.execute('stock.quant', 'search_read', [[('inventory_quantity_set', '=', True)]], {'fields': fields, 'limit': 20, 'order': 'inventory_date desc'})
                return [types.TextContent(type="text", text=str(adjustments))]

        except Exception as e:
            logger.error(f"Error calling stock tool '{name}': {e}", exc_info=True)
            return [types.TextContent(type="text", text=f"Error executing tool '{name}': {e}")]

    return stock_tools, call_stock_tool
