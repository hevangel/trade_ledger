import pytest

from ledger.db import sqlite as sqlite_db
from ledger.holdings import holdings_at
from ledger.ingest.reconcile import _position_interval_replay
from ledger.option_splits import option_split_events

from .db_fixtures import seed_position, seed_source, seed_statement


@pytest.mark.parametrize("quantity", [-10, 5])
@pytest.mark.parametrize("currency,kind,verb", [("USD", "journal", "Adjustment"),
                                               ("CAD", "stock_split", "Stock Split")])
def test_reviewed_split_preserves_printed_increase_and_replays_before_expiry(
    tmp_path, quantity, currency, kind, verb,
):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        broker = sqlite_db.upsert_institution(conn, "TD_WB", "TD")
        account = sqlite_db.upsert_account(conn, institution_id=broker,
                                          account_number="SPLIT", account_type="Margin",
                                          base_currency=currency)
        statement = seed_statement(conn, account_id=account,
                                   source_file_id=seed_source(conn, "Statements/Test/split.pdf"),
                                   period_end="2024-05-31")
        ids = [sqlite_db.upsert_instrument(
            conn, asset_type="option", symbol="NVDA", currency=currency, option_root="NVDA",
            option_expiry="2024-06-21", option_strike=strike,
            option_type="PUT", option_multiplier=100,
        ) for strike in (250, 25)]
        keys = [conn.execute("SELECT instrument_key FROM instruments WHERE instrument_id=?",
                             (iid,)).fetchone()[0] for iid in ids]
        seed_position(conn, statement_id=statement, instrument_id=ids[0],
                      quantity=quantity, currency=currency)
        event = conn.execute(
            """INSERT INTO transactions(account_id,trade_date,txn_type,instrument_id,
                 quantity,position_delta,net_amount,currency,raw_line)
               VALUES (?,'2024-06-10',?,?,?,?,0,?,?) RETURNING transaction_id""",
            (account, kind, ids[1], quantity * 9, quantity * 9, currency,
             f'Jun 10 {verb} PUT -100 NVDA 0.00'),
        ).fetchone()[0]
        conn.execute(
            """INSERT INTO transactions(account_id,trade_date,txn_type,instrument_id,
                 quantity,net_amount,currency)
               VALUES (?,'2024-06-24','option_expiration',?,?,0,?)""",
            (account, ids[1], abs(quantity) * 10, currency),
        )
        result = _position_interval_replay(
            conn, account_id=account, currency=currency, prior_checkpoint="2024-05-31",
            current_checkpoint="2024-06-30", prior_rows={keys[0]: (ids[0], quantity)},
        )
        balances, components = result[:2]
        assert balances[keys[0]] == balances[keys[1]] == 0
        assert (event, -quantity) in components[keys[0]]
        assert (event, quantity * 10) in components[keys[1]]
        assert conn.execute("SELECT quantity FROM transactions WHERE transaction_id=?",
                            (event,)).fetchone()[0] == quantity * 9
    before = holdings_at("2024-06-09", [account], path=path, market_path=tmp_path / "missing.duckdb")
    after = holdings_at("2024-06-11", [account], path=path, market_path=tmp_path / "missing.duckdb")
    expired = holdings_at("2024-06-25", [account], path=path, market_path=tmp_path / "missing.duckdb")
    assert sum(row["quantity"] for row in before if row["asset_type"] == "option") == quantity
    assert sum(row["quantity"] for row in after if row["asset_type"] == "option") == quantity * 10
    assert sum(row["quantity"] for row in expired if row["asset_type"] == "option") == 0
    with sqlite_db.session(path) as conn:
        split = option_split_events(conn, before="2024-06-30")[event]
        assert not split.matches_balance(quantity + 1)
        assert not split.matches_balance(0)
        conn.execute("""INSERT INTO transactions(account_id,trade_date,txn_type,instrument_id,
                        quantity,net_amount,currency,raw_line)
                        SELECT account_id,trade_date,txn_type,instrument_id,quantity,
                               net_amount,currency,raw_line FROM transactions
                        WHERE transaction_id=?""", (event,))
        assert option_split_events(conn, before="2024-06-30") == {}
        conn.execute("DELETE FROM transactions WHERE transaction_id=(SELECT MAX(transaction_id) FROM transactions)")
        conn.execute("UPDATE transactions SET trade_date='2024-06-11' WHERE transaction_id=?", (event,))
        assert option_split_events(conn, before="2024-06-30") == {}
        conn.execute("UPDATE transactions SET trade_date='2024-06-10',net_amount=1 WHERE transaction_id=?", (event,))
        assert option_split_events(conn, before="2024-06-30") == {}
