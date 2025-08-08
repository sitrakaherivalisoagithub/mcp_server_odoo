from starlette.config import Config
from starlette.datastructures import Secret

# Charger la configuration depuis le fichier.env
config = Config(".env")

ODOO_URL: str = config('ODOO_URL', cast=str)
ODOO_DB: str = config('ODOO_DB', cast=str)
ODOO_USERNAME: str = config('ODOO_USERNAME', cast=str)
ODOO_PASSWORD: Secret = config('ODOO_PASSWORD', cast=Secret)