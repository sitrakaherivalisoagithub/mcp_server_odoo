import logging
from typing import Any

from mcp.server import Server
import mcp.types as types

from odoo_server.odoo_connector import OdooConnector

logger = logging.getLogger(__name__)

def register_partner_tools(app: Server, odoo: OdooConnector) -> tuple[list[types.Tool], callable]:
    """
    Returns partner-related tools and their handler.
    """

    partner_tools = [
        types.Tool(
            name="find_partners",
            description="Finds contacts or companies in Odoo. You can filter by name, city, or a two-letter country code (e.g., 'US', 'FR').",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Part of the partner's name"},
                    "city": {"type": "string", "description": "City of the partner"},
                    "country_code": {"type": "string", "description": "Two-letter country code (e.g., US, FR)"}
                },
            },
        ),
        types.Tool(
            name="create_contact",
            description="Creates a new contact person or company. To link to a company, provide parent_id.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Name of the contact or company"},
                    "email": {"type": "string", "description": "Email address"},
                    "phone": {"type": "string", "description": "Phone number"},
                    "is_company": {"type": "boolean", "description": "Set to true if this is a company", "default": False},
                    "parent_id": {"type": "integer", "description": "ID of the parent company"}
                },
                "required": ["name"],
            },
        ),
    ]

    async def call_partner_tool(name: str, arguments: dict[str, Any] | None) -> list[types.ContentBlock]:
        """Handles the execution of partner-related tools."""
        logger.debug(f"Executing partner tool: {name} with args: {arguments}")
        arguments = arguments or {}
        
        try:
            if name == "find_partners":
                domain = []
                if arguments.get('name'):
                    domain.append(['name', 'ilike', arguments['name']])
                if arguments.get('city'):
                    domain.append(['city', 'ilike', arguments['city']])
                if arguments.get('country_code'):
                    country_ids = odoo.execute('res.country', 'search', [[['code', '=', arguments['country_code'].upper()]]])
                    if country_ids:
                        domain.append(['country_id', 'in', country_ids])
                
                fields = ['id', 'name', 'email', 'phone', 'is_company']
                partners = odoo.execute('res.partner', 'search_read', [domain], {'fields': fields, 'limit': 20})
                results = partners if isinstance(partners, list) else []

            elif name == "create_contact":
                vals = {
                    'name': arguments.get("name"),
                    'company_type': 'company' if arguments.get('is_company') else 'person',
                }
                if arguments.get('email'):
                    vals['email'] = arguments['email']
                if arguments.get('phone'):
                    vals['phone'] = arguments['phone']
                if arguments.get('parent_id'):
                    vals['parent_id'] = arguments['parent_id']
                
                new_id = odoo.execute('res.partner', 'create', [vals])
                if isinstance(new_id, int):
                    results = {'id': new_id, 'name': arguments.get("name"), 'status': 'created'}
                else:
                    results = {'error': 'Failed to create contact', 'details': new_id}
            
            return [types.TextContent(type="text", text=str(results))]
        
        except Exception as e:
            logger.error(f"Error calling tool '{name}': {e}", exc_info=True)
            return [types.TextContent(type="text", text=f"Error: {e}")]

    return partner_tools, call_partner_tool
