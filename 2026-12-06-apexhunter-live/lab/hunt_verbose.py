"""Run the ApexHunter CLI with INFO logging so each hunt step and the agentic query are visible."""
import logging
from apexhunter.cli import app

logging.getLogger().setLevel(logging.INFO)
for noisy in ("httpx", "httpcore"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
app(prog_name="apexhunter")
