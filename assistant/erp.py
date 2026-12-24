"""Zamknięty zestaw odczytów nexo. Dane z MCP trafiają wyłącznie do parametrów ODBC."""

import asyncio
import os
import sys
from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

import pyodbc
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.responses import JSONResponse

server = FastMCP(
    "Subiekt ERP",
    host="0.0.0.0",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(allowed_hosts=["erp:8000", "127.0.0.1:8000"]),
)
READ = ToolAnnotations(readOnlyHint=True)
Text = Annotated[str, Field(min_length=1, max_length=100)]
LIMIT = 50


@server.custom_route("/health", methods=["GET"])
async def health(request):
    return JSONResponse({"service": "erp", "configured": bool(os.getenv("ERP_ODBC"))})


def pattern(term: str) -> str:
    term = term.strip()
    if not term:
        raise ValueError("Podaj niepusty fragment nazwy lub symbolu.")
    for char in ("!", "%", "_", "["):
        term = term.replace(char, "!" + char)
    return "%" + term + "%"


def period(start: date, end: date):
    if start > end or (end - start).days >= 366 or end == date.max:
        raise ValueError("Podaj uporządkowany zakres do 366 dni włącznie.")
    return start, end + timedelta(days=1)


def serialize(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def read(statement, params):
    dsn = os.getenv("ERP_ODBC")
    if not dsn:
        raise RuntimeError("Brak konfiguracji ERP_ODBC.")
    try:
        with closing(pyodbc.connect(dsn, timeout=5, readonly=True, autocommit=True)) as db:
            db.timeout = 12
            cursor = db.cursor().execute(statement, *params)
            columns = [column[0] for column in cursor.description]
            return [dict(zip(columns, map(serialize, row))) for row in cursor.fetchmany(LIMIT + 1)]
    except pyodbc.Error:
        raise RuntimeError(
            "Błąd odczytu ERP. Sprawdź połączenie, uprawnienia i wersję bazy."
        ) from None


async def query(statement, *params):
    rows = await asyncio.to_thread(read, statement, params)
    return {"rows": rows[:LIMIT], "truncated": len(rows) > LIMIT}


@server.tool(annotations=READ)
async def products(term: Text) -> dict[str, Any]:
    """Znajdź asortyment po fragmencie nazwy lub symbolu. Zwróć też ceny bazowe."""
    like = pattern(term)
    return await query(
        """
        SELECT TOP (51) a.Id id, a.Symbol symbol, a.Nazwa name,
               p.Tytul price_list, p.CenaNetto net, p.CenaBrutto gross,
               p.currency, p.unit
        FROM ModelDanychContainer.Asortymenty a
        LEFT JOIN (
            SELECT pc.Id, pc.Asortyment_Id, c.Tytul, pc.CenaNetto, pc.CenaBrutto,
                   w.Symbol currency, j.Symbol unit
            FROM ModelDanychContainer.PozycjeCennika pc
            JOIN ModelDanychContainer.Cenniki c ON c.Id=pc.Cennik_Id
            JOIN ModelDanychContainer.Waluty w ON w.Id=c.Waluta_Id
            LEFT JOIN ModelDanychContainer.JednostkiMiarAsortymentow ja
                ON ja.Id=pc.JednostkaMiaryAsortymentu_Id
            LEFT JOIN ModelDanychContainer.JednostkiMiar j ON j.Id=ja.JednostkaMiary_Id
            WHERE c.Bazowy=1 AND c.Status=1
        ) p ON p.Asortyment_Id=a.Id
        WHERE a.IsInRecycleBin=0 AND (a.Nazwa LIKE ? ESCAPE '!' OR a.Symbol LIKE ? ESCAPE '!')
        ORDER BY CASE WHEN a.Symbol=? OR a.Nazwa=? THEN 0 ELSE 1 END, a.Id, p.Id
    """,
        like,
        like,
        term.strip(),
        term.strip(),
    )


@server.tool(annotations=READ)
async def product_snapshot(
    product_id: Annotated[int, Field(gt=0, le=2147483647)],
) -> dict[str, Any]:
    """Odczyt do podglądu zmiany w panelu operatora. Poza katalogiem narzędzi LLM."""
    return await query(
        """
        SELECT a.Id product_id, a.Symbol symbol, a.Nazwa old_name,
               CONVERT(varchar(16), CONVERT(binary(8), a.TimeStamp), 2) version,
               CONVERT(nvarchar(128), SERVERPROPERTY('ServerName')) [server],
               DB_NAME() [database]
        FROM ModelDanychContainer.Asortymenty a
        WHERE a.Id=? AND a.IsInRecycleBin=0
        """,
        product_id,
    )


@server.tool(annotations=READ)
async def stock(
    term: Text | None = None,
    warehouse: Text | None = None,
    below: Annotated[float, Field(ge=0, le=1e9, allow_inf_nan=False)] | None = None,
) -> dict[str, Any]:
    """Ilość dostępna w magazynach. term to nazwa/symbol towaru, warehouse to symbol magazynu.
    Dla niskiego stanu podaj below (ściśle mniej niż)."""
    like = pattern(term) if term is not None else "%"
    return await query(
        """
        SELECT TOP (51) a.Id id, a.Symbol symbol, a.Nazwa name, m.Symbol warehouse,
               m.Nazwa location, s.IloscDostepna available, j.Symbol unit
        FROM ModelDanychContainer.StanyMagazynowe s
        JOIN ModelDanychContainer.Asortymenty a ON a.Id=s.Asortyment_Id
        JOIN ModelDanychContainer.Magazyny m ON m.Id=s.Magazyn_Id
        LEFT JOIN ModelDanychContainer.JednostkiMiarAsortymentow ja
            ON ja.AsortymentMagazynowy_Id=a.Id
        LEFT JOIN ModelDanychContainer.JednostkiMiar j ON j.Id=ja.JednostkaMiary_Id
        WHERE a.IsInRecycleBin=0 AND (a.Nazwa LIKE ? ESCAPE '!' OR a.Symbol LIKE ? ESCAPE '!')
          AND (?=0 OR m.Symbol=?)
          AND (?=0 OR s.IloscDostepna < CAST(? AS decimal(19,6)))
        ORDER BY s.IloscDostepna, m.Symbol, a.Id
    """,
        like,
        like,
        int(warehouse is not None),
        warehouse or "",
        int(below is not None),
        below or 0,
    )


@server.tool(annotations=READ)
async def contractors(term: Text) -> dict[str, Any]:
    """Znajdź aktywnych kontrahentów, klientów lub dostawców po nazwie skróconej."""
    return await query(
        """
        SELECT TOP (51) p.Id id, p.NazwaSkrocona name
        FROM ModelDanychContainer.Podmioty p
        WHERE p.Aktywny=1 AND p.NazwaSkrocona LIKE ? ESCAPE '!'
        ORDER BY p.NazwaSkrocona, p.Id
    """,
        pattern(term),
    )


@server.tool(annotations=READ)
async def orders(kind: Literal["ZK", "ZD"] = "ZK", number: Text | None = None) -> dict[str, Any]:
    """Pokaż zamówienia od klientów (ZK) lub do dostawców (ZD) ze statusem i fragmentem numeru."""
    return await query(
        """
        SELECT TOP (51) d.Id id, d.NumerWewnetrzny_PelnaSygnatura number,
               d.DataWydaniaWystawienia issued, s.Nazwa status, d.TerminRealizacji due
        FROM ModelDanychContainer.Dokumenty d
        JOIN ModelDanychContainer.StatusyDokumentow s ON s.Id=d.StatusDokumentuId
        WHERE d.Symbol=? AND d.NumerWewnetrzny_PelnaSygnatura LIKE ? ESCAPE '!'
        ORDER BY d.DataWydaniaWystawienia DESC, d.Id DESC
    """,
        kind,
        pattern(number) if number is not None else "%",
    )


SALES_FROM = """
    FROM ModelDanychContainer.Dokumenty d
    JOIN ModelDanychContainer.StatusyDokumentow s ON s.Id=d.StatusDokumentuId
    JOIN ModelDanychContainer.Waluty w ON w.Id=d.Dokument_Waluta_Id
    WHERE d.Symbol IN ('FS','PA') AND s.Uniewazniony=0
      AND d.DataWydaniaWystawienia >= ? AND d.DataWydaniaWystawienia < ?
"""


@server.tool(annotations=READ)
async def sales(start: date, end: date) -> dict[str, Any]:
    """Lista nieunieważnionych FS i PA po dacie wystawienia. Daty ISO włącznie, do 366 dni."""
    return await query(
        """
        SELECT TOP (51) d.Id id, d.NumerWewnetrzny_PelnaSygnatura number,
               d.DataWydaniaWystawienia issued, w.Symbol currency,
               d.Wartosc_NettoPoRabacie net, d.Wartosc_BruttoPoRabacie gross
        """
        + SALES_FROM
        + " ORDER BY d.DataWydaniaWystawienia DESC, d.Id DESC",
        *period(start, end),
    )


@server.tool(annotations=READ)
async def turnover(start: date, end: date) -> dict[str, Any]:
    """Obroty FS i PA po rabacie, wg daty wystawienia (ISO włącznie, do 366 dni), wg waluty."""
    result = await query(
        """
        SELECT TOP (51) w.Symbol currency, COUNT_BIG(*) documents,
               SUM(d.Wartosc_NettoPoRabacie) net, SUM(d.Wartosc_BruttoPoRabacie) gross
        """
        + SALES_FROM
        + " GROUP BY w.Symbol ORDER BY w.Symbol",
        *period(start, end),
    )
    result.update(
        start=start.isoformat(),
        end=end.isoformat(),
        scope="FS + PA bez unieważnionych, bez korekt i deduplikacji faktur do paragonów",
    )
    return result


if __name__ == "__main__":
    server.run(transport="streamable-http" if "--http" in sys.argv else "stdio")
