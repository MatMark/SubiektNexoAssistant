from evaluation.erp import correct_data, correct_text


def test_reject_swapped_values():
    assert correct_text("turnover", "12 dokumentów netto 34 493,79 PLN brutto 38 560,39 PLN")
    assert not correct_text("turnover", "12 dokumentów brutto 34493,79 zł netto 38560,39 zł")
    assert correct_text("stock", "ZESO20 18\nOPKSK 38\nOPKKR 40")
    assert not correct_text("stock", "ZESO20 38, OPKSK 18, OPKKR 40")


def test_incorrect_range_fails_despite_matching_totals():
    evidence = {
        "arguments": {"start": "2026-03-01", "end": "2026-03-30"},
        "data": {
            "rows": [{"documents": 12, "net": "34493.79", "gross": "38560.39", "currency": "PLN"}]
        },
    }
    assert not correct_data("turnover", evidence)
    evidence["arguments"]["end"] = "2026-03-31"
    assert correct_data("turnover", evidence)
