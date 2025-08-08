import xmlrpc.client
import logging

class OdooConnector:
    def __init__(self, url: str, db: str, username: str, password: str):
        self.url = url
        self.db = db
        self.username = username
        self.password = password
        self.uid = None
        self.common = xmlrpc.client.ServerProxy(f'{self.url}/xmlrpc/2/common')
        self.models = xmlrpc.client.ServerProxy(f'{self.url}/xmlrpc/2/object')
        logging.basicConfig(level=logging.INFO)

    def connect(self):
        """Authenticates with Odoo and stores the user ID."""
        try:
            self.uid = self.common.authenticate(self.db, self.username, self.password, {})
            if self.uid:
                logging.info(f"Successfully connected to Odoo as user {self.username} (UID: {self.uid})")
            else:
                logging.error("Authentication failed. Please check your credentials.")
                raise ConnectionRefusedError("Odoo authentication failed.")
        except Exception as e:
            logging.error(f"Failed to connect to Odoo: {e}")
            raise

    def execute(self, model: str, method: str, args: list = None, kwargs: dict = None) -> any:
        """Executes a method on an Odoo model."""
        if not self.uid:
            raise ConnectionError("Not connected to Odoo. Call connect() first.")
        if args is None:
            args = []
        if kwargs is None:
            kwargs = {}
        
        logging.info(f"Executing Odoo RPC: model={model}, method={method}")
        try:
            return self.models.execute_kw(self.db, self.uid, self.password, model, method, args, kwargs)
        except xmlrpc.client.Fault as e:
            logging.error(f"Odoo RPC Fault: {e}")
            # Renvoyer une erreur que le LLM peut interpréter
            return {"error": "Odoo API Error", "faultCode": e.faultCode, "faultString": e.faultString}
