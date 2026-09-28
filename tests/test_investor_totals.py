from ledger.api.routes.monthly import _snapshot_totals
from ledger.api.routes.performance import _filter_rows
from ledger.api.valuation import valuation_totals


def test_unknown_value_is_not_zero_and_currencies_stay_separate(monkeypatch):
    monkeypatch.setattr("ledger.api.routes.monthly._fx_rate", lambda *args: (None, None))
    result = _snapshot_totals([
        {"currency": "CAD", "market_value": 0},
        {"currency": "USD", "market_value": 12},
        {"currency": "USD", "market_value": None},
    ], "2026-07-31")
    assert result["native"] == {"CAD": 0, "USD": None}
    assert result["known_native"] == {"CAD": 0, "USD": 12}
    assert result["coverage"]["USD"]["missing_count"] == 1
    assert "CAD" not in result["combined"]


def test_expired_checkpoint_remains_missing_instead_of_disappearing():
    rows = _filter_rows([
        {"asset_type": "cash", "currency": "CAD", "market_value": 123,
         "checkpoint_date": "2026-01-31"},
    ], as_of="2026-09-09", symbols=set(), asset_type=None, include_cash=True,
        exact_checkpoint_only=False, max_checkpoint_age_days=90)
    summary = valuation_totals(rows)["CAD"]
    assert summary["market_value"] is None
    assert summary["known_value"] == 0
    assert summary["holding_count"] == summary["missing_count"] == 1
    assert "expired_checkpoint" in summary["reasons"]


def test_stale_and_incomplete_values_are_only_known_subtotals():
    result = valuation_totals([
        {"currency": "CAD", "market_value": 100, "price_status": "stale_checkpoint"},
        {"currency": "CAD", "market_value": -20, "holding_state": "incomplete"},
    ])["CAD"]
    assert result["market_value"] is None
    assert result["known_value"] == 80
    assert result["reasons"] == ["incomplete_scope", "stale_checkpoint"]
