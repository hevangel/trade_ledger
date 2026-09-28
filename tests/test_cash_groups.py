from ledger.cash_groups import covered_cash_fills
from ledger.db import sqlite as sqlite_db
from ledger.holdings import _fetch_transactions
from ledger.ingest.reconcile import _cash_components

from .test_reconcile import _seed_account, _seed_statement


def test_shared_cash_evidence_and_member_deletion(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        account = _seed_account(conn, "FILL")
        statement = _seed_statement(conn, account, "Statements/Test/fills.pdf", "2024-01-31")
        instrument = sqlite_db.upsert_instrument(conn, asset_type="equity", symbol="XYZ", currency="CAD")
        raw = ["Jan5 Bought XYZ 2 10.00", "Jan5 Bought XYZ 8 10.10 (102.00)"]
        evidence = "\n".join([*raw, "2024010440003795"])
        ids = []
        for quantity, amount, line in zip((2, 8), (None, -102), raw, strict=True):
            tid = conn.execute("""INSERT INTO transactions
                (account_id,statement_id,trade_date,txn_type,instrument_id,quantity,
                 net_amount,cash_delta,currency,raw_line)
                VALUES (?,?,'2024-01-05','buy',?,?,?,?, 'CAD',?) RETURNING transaction_id""",
                (account, statement, instrument, quantity, amount, amount, line)).fetchone()[0]
            ids.append(tid)
            conn.execute("INSERT INTO transaction_cash_groups VALUES (?,?,?)",
                         (tid, "2024010440003795", evidence))
        assert covered_cash_fills(conn) == {ids[0]: ids[1]}
        components, missing = _cash_components(conn, account_id=account, currency="CAD",
            period_start="2024-01-01", period_end="2024-01-31", statement_id=statement)
        assert components == [(ids[0], 0.0), (ids[1], -102.0)] and missing == 0
        fetched = _fetch_transactions(conn, as_of="2024-01-05", account_ids=[account])
        assert fetched[0]["cash_covered_by_group"]
        conn.execute("UPDATE transactions SET trade_date='2024-01-06' WHERE transaction_id=?", (ids[1],))
        assert not covered_cash_fills(conn)
        conn.execute("UPDATE transactions SET trade_date='2024-01-05' WHERE transaction_id=?", (ids[1],))
        assert conn.execute("SELECT net_amount FROM transactions WHERE transaction_id=?", (ids[0],)).fetchone()[0] is None
        conn.execute("DELETE FROM transactions WHERE transaction_id=?", (ids[1],))
        assert not covered_cash_fills(conn)
        assert conn.execute("SELECT count(*) FROM transaction_cash_groups").fetchone()[0] == 1
        assert _cash_components(conn, account_id=account, currency="CAD",
            period_start="2024-01-01", period_end="2024-01-31", statement_id=statement)[1] == 1
