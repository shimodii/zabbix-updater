"""Application settings loaded from environment variables or a local .env file."""

import os

from dotenv import load_dotenv


load_dotenv()

ZABBIX_URL = os.environ["ZABBIX_URL"]
ZABBIX_USERNAME = os.environ["ZABBIX_USERNAME"]
ZABBIX_PASSWORD = os.environ["ZABBIX_PASSWORD"]
VERIFY_TLS = os.getenv("VERIFY_TLS", "true").lower() in {"1", "true", "yes", "on"}
ZABBIX_AGENT_PORT = os.getenv("ZABBIX_AGENT_PORT", "10050")
