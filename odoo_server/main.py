import contextlib
import logging
import os
import sys
from collections.abc import AsyncIterator
from typing import Any

# Add project root to the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import click
import uvicorn
from mcp.server import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
import mcp.types as types
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.types import Receive, Scope, Send


from odoo_server.odoo_connector import OdooConnector
import odoo_server.settings as settings
from odoo_server.event_store import InMemoryEventStore
from odoo_server.tools.partner_tools import register_partner_tools
from odoo_server.tools.sales_tools import register_sales_tools
from odoo_server.tools.purchase_tools import register_purchase_tools
from odoo_server.tools.stock_tools import register_stock_tools
from odoo_server.tools.crm_tools import register_crm_tools
from odoo_server.tools.account_tools import register_account_tools

logger = logging.getLogger(__name__)

# --- Odoo Logic ---
# The OdooConnector class is in its own file. We will instantiate it in main.

# --- Main function with Click, Uvicorn, and Starlette ---
@click.command()
@click.option("--port", default=3001, help="Port to listen on for HTTP")
@click.option("--host", default="127.0.0.1", help="Host to listen on")
@click.option("--odoo-url", default=settings.ODOO_URL, help="Odoo instance URL")
@click.option("--odoo-db", default=settings.ODOO_DB, help="Odoo database name")
@click.option("--odoo-user", default=settings.ODOO_USERNAME, help="Odoo username")
@click.option("--odoo-password", default=str(settings.ODOO_PASSWORD), help="Odoo password")
@click.option("--log-level", default="INFO", help="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)")
def main(
    port: int,
    host: str,
    odoo_url: str,
    odoo_db: str,
    odoo_user: str,
    odoo_password: str,
    log_level: str,
) -> int:
    # Configure logging
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    logger.info(f"Starting Odoo MCP Server on http://{host}:{port}")

    # Initialize Odoo Connector
    try:
        odoo = OdooConnector(
            url=odoo_url,
            db=odoo_db,
            username=odoo_user,
            password=odoo_password
        )
        odoo.connect()
        logger.info("Successfully connected to Odoo.")
    except Exception as e:
        logger.error(f"Failed to connect to Odoo on startup: {e}")
        return 1
    
    # Create MCP Server
    app = Server("odoo-erp-integration-server")

    # Register all tool modules and collect their handlers
    partner_tools, partner_handler = register_partner_tools(app, odoo)
    sales_tools, sales_handler = register_sales_tools(app, odoo)
    purchase_tools, purchase_handler = register_purchase_tools(app, odoo)
    stock_tools, stock_handler = register_stock_tools(app, odoo)
    crm_tools, crm_handler = register_crm_tools(app, odoo)
    account_tools, account_handler = register_account_tools(app, odoo)

    # Create a central tool handler mapping
    tool_handlers = {
        **{tool.name: partner_handler for tool in partner_tools},
        **{tool.name: sales_handler for tool in sales_tools},
        **{tool.name: purchase_handler for tool in purchase_tools},
        **{tool.name: stock_handler for tool in stock_tools},
        **{tool.name: crm_handler for tool in crm_tools},
        **{tool.name: account_handler for tool in account_tools},
    }

    # Register a single handler to list all tools from all modules
    @app.list_tools()
    async def handle_list_tools() -> list[types.Tool]:
        return partner_tools + sales_tools + purchase_tools + stock_tools + crm_tools + account_tools

    # Register a single, central tool call handler
    @app.call_tool()
    async def handle_call_tool(name: str, arguments: dict[str, Any] | None) -> list[types.ContentBlock]:
        logger.info(f"Routing tool call for '{name}'")
        handler = tool_handlers.get(name)
        
        if handler:
            return await handler(name, arguments)
        
        logger.error(f"Unknown tool called: {name}")
        return [types.TextContent(type="text", text=f"Error: Unknown tool '{name}'")]

    # Configure Streamable HTTP transport
    event_store = InMemoryEventStore()
    session_manager = StreamableHTTPSessionManager(app=app, event_store=event_store)

    async def handle_streamable_http(scope: Scope, receive: Receive, send: Send) -> None:
        await session_manager.handle_request(scope, receive, send)

    @contextlib.asynccontextmanager
    async def lifespan(app_lifespan: Starlette) -> AsyncIterator[None]:
        async with session_manager.run():
            logger.info("Session manager started.")
            yield
            logger.info("Application shutting down...")

    starlette_app = Starlette(
        debug=True,
        routes=[Mount("/mcp", app=handle_streamable_http)],
        lifespan=lifespan,
    )

    # Start Uvicorn server
    uvicorn.run(starlette_app, host=host, port=port)

    return 0

if __name__ == "__main__":
    main()
