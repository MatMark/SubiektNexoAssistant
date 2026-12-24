"""Lokalny wariant FastAPI dla zintegrowanego logowania Windows do SQL Server."""

import os

import uvicorn
from dotenv import load_dotenv

from assistant.orchestrator import MODEL


def configure_local():
    os.environ.update(
        ERP_TRANSPORT="stdio",
        KNOWLEDGE_MCP_URL="http://127.0.0.1:18081/mcp",
        LLM_BASE_URL="http://127.0.0.1:11435/v1",
        LLM_MODEL=MODEL,
        LLM_API_KEY="",
    )


if __name__ == "__main__":
    load_dotenv()
    configure_local()
    uvicorn.run("assistant.api:app", host="127.0.0.1", port=18080, access_log=False, loop="asyncio")
