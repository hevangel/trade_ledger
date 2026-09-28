import csv
import io
from datetime import date

from ledger.api.routes import export, overview
from ledger.db import sqlite as sqlite_db

from .db_fixtures import seed_cash, seed_source, seed_statement


def test_overview_and_csv_respect_account_scope_and_preserve_native_cash(tmp_path, monkeypatch):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        institution = sqlite_db.upsert_institution(conn, "TEST", "Synthetic broker")
        accounts = []
        for number, currency, amount in (("A", "CAD", -12), ("B", "USD", 34)):
            account = sqlite_db.upsert_account(conn, institution_id=institution,
                                              account_number=number, account_type="Margin", base_currency=currency)
            accounts.append(account)
            statement = seed_statement(conn, account_id=account,
                                       source_file_id=seed_source(conn, f"Statements/Test/{number}.pdf"),
                                       period_end="2026-07-31")
            seed_cash(conn, statement_id=statement, currency=currency, closing_balance=amount)
    monkeypatch.setattr(sqlite_db, "SQLITE_PATH", path)
    result = overview.overview(account_id=str(accounts[0]), as_of=date(2026, 7, 31))
    assert {r["account_id"] for r in result["rows"]} == {accounts[0]}
    assert result["totals"]["known_native"] == {"CAD": -12}
    response = export.holdings_csv(month_end=date(2026, 7, 31), account_id=str(accounts[0]))
    rows = list(csv.DictReader(io.StringIO(response.body.decode())))
    assert len(rows) == 1
    assert rows[0]["currency"] == "CAD"
    assert float(rows[0]["quantity"]) == -12
    assert "reported_book_cost" in rows[0]
    assert "provenance" in rows[0]
    assert overview.overview(account_id="-1", as_of=date(2026, 7, 31))["rows"] == []


def test_csv_escapes_formulas_without_changing_negative_numbers():
    response = export._download([{"symbol": "=1+1", "quantity": -3}], ["symbol", "quantity"], "test.csv")
    row = list(csv.DictReader(io.StringIO(response.body.decode())))[0]
    assert row == {"symbol": "'=1+1", "quantity": "-3"}
