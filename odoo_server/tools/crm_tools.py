import logging
from typing import Any

from mcp.server import Server
import mcp.types as types

from odoo_server.odoo_connector import OdooConnector

logger = logging.getLogger(__name__)

def register_crm_tools(app: Server, odoo: OdooConnector) -> tuple[list[types.Tool], callable]:
    """
    Returns CRM-related tools and their handler.
    """

    crm_tools = [
        types.Tool(
            name="find_opportunities",
            description="Finds CRM opportunities (leads). Filters can be applied on name, customer, stage, and creation date.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Name of the opportunity."},
                    "customer_name": {"type": "string", "description": "Name of the customer (partner)."},
                    "stage_name": {"type": "string", "description": "Name of the pipeline stage."},
                    "date_from": {"type": "string", "description": "Start date for creation (e.g., 'YYYY-MM-DD')."},
                },
            },
        ),
        types.Tool(
            name="create_opportunity",
            description="Creates a new CRM opportunity.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Name of the opportunity (required)."},
                    "partner_id": {"type": "integer", "description": "ID of the customer (partner)."},
                    "email": {"type": "string", "description": "Contact email."},
                    "phone": {"type": "string", "description": "Contact phone."},
                    "expected_revenue": {"type": "number", "description": "Expected revenue from the opportunity."},
                    "stage_id": {"type": "integer", "description": "ID of the pipeline stage."},
                },
                "required": ["name"],
            },
        ),
        types.Tool(
            name="update_opportunity_stage",
            description="Updates the stage of a specific opportunity.",
            inputSchema={
                "type": "object",
                "properties": {
                    "opportunity_id": {"type": "integer", "description": "ID of the opportunity (crm.lead) to update."},
                    "stage_id": {"type": "integer", "description": "ID of the new stage."},
                },
                "required": ["opportunity_id", "stage_id"],
            },
        ),
    ]

    async def call_crm_tool(name: str, arguments: dict[str, Any] | None) -> list[types.ContentBlock]:
        """Handles the execution of CRM-related tools."""
        logger.debug(f"Executing CRM tool: {name} with args: {arguments}")
        arguments = arguments or {}

        try:
            if name == "find_opportunities":
                domain = []
                if opp_name := arguments.get('name'):
                    domain.append(['name', 'ilike', opp_name])
                if customer_name := arguments.get('customer_name'):
                    domain.append(['partner_id.name', 'ilike', customer_name])
                if stage_name := arguments.get('stage_name'):
                    domain.append(['stage_id.name', 'ilike', stage_name])
                if date_from := arguments.get('date_from'):
                    domain.append(['create_date', '>=', date_from])
                
                fields = ['id', 'name', 'partner_id', 'stage_id', 'expected_revenue', 'create_date']
                opportunities = odoo.execute('crm.lead', 'search_read', [domain], {'fields': fields, 'limit': 20})
                return [types.TextContent(type="text", text=str(opportunities))]

            elif name == "create_opportunity":
                vals = {'name': arguments['name']}
                if partner_id := arguments.get('partner_id'):
                    vals['partner_id'] = partner_id
                if email := arguments.get('email'):
                    vals['email_from'] = email
                if phone := arguments.get('phone'):
                    vals['phone'] = phone
                if expected_revenue := arguments.get('expected_revenue'):
                    vals['expected_revenue'] = expected_revenue
                if stage_id := arguments.get('stage_id'):
                    vals['stage_id'] = stage_id
                
                new_id = odoo.execute('crm.lead', 'create', [vals])
                if isinstance(new_id, int):
                    result = {'status': 'created', 'opportunity_id': new_id}
                else:
                    result = {'error': 'Failed to create opportunity', 'details': new_id}
                return [types.TextContent(type="text", text=str(result))]

            elif name == "update_opportunity_stage":
                opportunity_id = arguments['opportunity_id']
                stage_id = arguments['stage_id']
                
                result = odoo.execute('crm.lead', 'write', [[opportunity_id], {'stage_id': stage_id}])
                
                if result is True:
                    updated_opp = odoo.execute('crm.lead', 'read', [opportunity_id], {'fields': ['id', 'name', 'stage_id']})
                    response = {'status': 'updated', 'opportunity': updated_opp[0] if updated_opp else None}
                else:
                    response = {'error': 'Failed to update stage', 'details': result}
                return [types.TextContent(type="text", text=str(response))]

        except Exception as e:
            logger.error(f"Error calling CRM tool '{name}': {e}", exc_info=True)
            return [types.TextContent(type="text", text=f"Error executing tool '{name}': {e}")]

    return crm_tools, call_crm_tool
