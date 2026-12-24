"""Lokalny wariant FastAPI dla zintegrowanego logowania Windows do SQL Server."""

import os
from pathlib import Path

import uvicorn
from dotenv import dotenv_values

from assistant.orchestrator import MODEL


def load_api_settings(path):
    settings = dotenv_values(path, interpolate=False)
    for key in (
        "API_TOKEN",
        "DOCS_TOKEN",
        "ERP_ODBC",
        "STATE_DB",
        "SFERA_WRITES",
        "SFERA_TOKEN",
        "SFERA_SERVER",
        "SFERA_DATABASE",
    ):
        if settings.get(key) is not None:
            os.environ.setdefault(key, settings[key])


def configure_local():
    os.environ.update(
        ERP_TRANSPORT="stdio",
        KNOWLEDGE_MCP_URL="http://127.0.0.1:18081/mcp",
        LLM_BASE_URL="http://127.0.0.1:11435/v1",
        LLM_MODEL=MODEL,
        LLM_API_KEY="",
    )


if __name__ == "__main__":
    load_api_settings(Path(__file__).resolve().parents[1] / ".env")
    configure_local()
    uvicorn.run("assistant.api:app", host="127.0.0.1", port=18080, access_log=False, loop="asyncio")
