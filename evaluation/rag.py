"""Sprawdza wyniki MCP. Oczekiwane odpowiedzi nie trafiają do wyszukiwarki."""

import asyncio
import json
from pathlib import Path

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def evaluate(case, results):
    matches = [
        (i, row["passage"])
        for i, row in enumerate(results, start=1)
        if row["document"] == case["document"]
    ]
    rank = matches[0][0] if matches else None
    supported = any(all(t in text for t in case["evidence"]) for _, text in matches)
    return rank, supported


async def main():
    cases = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    ranks, supported = [], 0
    async with (
        streamable_http_client("http://knowledge:8000/mcp") as (reader, writer, _),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        for i, case in enumerate(cases, 1):
            result = await session.call_tool("search_docs", {"question": case["question"]})
            if result.isError:
                raise RuntimeError(f"Błąd MCP dla pytania {i}")
            rows = result.structuredContent["results"]
            rank, evidence = evaluate(case, rows)
            ranks.append(rank)
            supported += int(evidence)
            print(
                i,
                case["document"],
                rank,
                "OK" if evidence else "BRAK",
                [r["document"] for r in rows] if not evidence else "",
            )
    n = len(cases)
    print(f"Dokument @1: {ranks.count(1)}/{n}, @5: {sum(bool(r) for r in ranks)}/{n}")
    print(f"Fragment z odpowiedzią @5: {supported}/{n}")
    print(f"MRR@5: {sum(1 / r for r in ranks if r) / n:.3f}")


if __name__ == "__main__":
    asyncio.run(main())
