import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

USER_AGENT = os.getenv("USER_AGENT")
if not USER_AGENT:
    raise RuntimeError(
        "SEC_USER_AGENT is not set; copy .env.sample to .env and fil it in"
    )
HEADERS = {"User-Agent": os.getenv("USER_AGENT")}
