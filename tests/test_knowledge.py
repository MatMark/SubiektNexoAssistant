import json
from pathlib import Path

import pytest

from evaluation.rag import evaluate

pytest.importorskip("bs4", reason="Zainstaluj zależności --extra knowledge")
from assistant.documents import chunks, documents, words
from assistant.index import rebuild
from assistant.knowledge import lexical_query


def test_sdk_source(tmp_path):
    doc = tmp_path / "Dokumentacja_bazy_danych_nexo.htm"
    doc.write_text(
        """
        <a name="123"></a><h2>1. Tabela Towary <a href="#toc"></a></h2>
        <div>Opis</div><table>
        <tr><td>1</td><td>Ilosc</td><td>Ilość w jednostce</td><td>decimal</td></tr>
        <tr><td>2</td><td>FK</td><td>Klucz -&gt; <a href="#3">Inna</a>.Id</td></tr>
        </table>
    """,
        encoding="cp1250",
    )
    (item,) = documents(tmp_path)
    assert item.document == "Towary"
    assert item.source == doc.name + "#123"
    assert "Ilosc (decimal) Ilość w jednostce" in item.body
    assert "Klucz -> Inna.Id" in item.body


def test_plain_documents_and_overlap(tmp_path):
    (tmp_path / "opis.md").write_text("Ilość", encoding="utf-8-sig")
    (tmp_path / "ignore.json").write_text("Odpowiedzi")
    (item,) = documents(tmp_path)
    assert item.body == "opis.md\nIlość"
    first, second = chunks(["a" * 640 + "koniec"])
    assert first[-50:] == second[:50]
    assert second.endswith("koniec")


def test_empty_import_rejected_before_connection(tmp_path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_PASSWORD", "test")
    with pytest.raises(ValueError, match="Brak dokumentów"):
        rebuild(tmp_path)


def test_terms():
    assert "ilosc" in words("Ilość")
    assert "magazynowe" in words("StanyMagazynowe")
    assert lexical_query("Co to 'cena' | ! & *") == ["cena:*"]
    with pytest.raises(ValueError):
        lexical_query("  ???  ")


def test_benchmark():
    path = Path(__file__).parents[1] / "evaluation/rag.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    assert len({c["question"] for c in cases}) == len(cases) >= 30
    for case in cases:
        assert case["answer"] and case["document"] and all(case["evidence"])
        target = {"document": case["document"], "passage": " ".join(case["evidence"])}
        wrong = {"document": "inna", "passage": target["passage"]}
        assert evaluate(case, [wrong]) == (None, False)
        assert evaluate(case, [wrong, target]) == (2, True)
        assert evaluate(case, [dict(target, passage="")]) == (1, False)
