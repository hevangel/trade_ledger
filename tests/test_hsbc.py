"""Self-contained tests for the HSBC parser."""
from dataclasses import replace

import pytest

from ledger.db import sqlite as sqlite_db
from ledger.ingest.identity_resolution import resolve_parse_result
from ledger.parsers.hsbc import HSBCParser
from ledger.parsers.validation import validate_parse_result

from .fixture_loader import load_fixture


@pytest.mark.parametrize("alteration,linked", [
    ("valid", True), ("missing_reference", False), ("different_security", False),
    ("intervening_text", False), ("both_amounts", False), ("duplicate_reference", False),
])
def test_hsbc_shared_cash_requires_complete_printed_order(alteration, linked):
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    activity = "\n".join([
        "Sep5 Bought PUT-100XYZ'24MR@125 2 12.690",
        "Sep5 Bought PUT-100XYZ'24MR@125 8 12.700 (12,717.38)",
        "OPENINGTRANSACTION", "EXPIRESONMAR15,2024", "2023090440003795",
    ])
    if alteration == "missing_reference":
        activity = activity.replace("2023090440003795", "")
    elif alteration == "different_security":
        activity = activity.replace("@125 8", "@120 8")
    elif alteration == "intervening_text":
        activity = activity.replace("\nSep5", "\nUNKNOWN ACTIVITY\nSep5")
    elif alteration == "both_amounts":
        activity = activity.replace("2 12.690", "2 12.690 (2538.00)")
    elif alteration == "duplicate_reference":
        activity += "\n2023090440003795"
    text = pdf.pages[0].replace("Sep5 Bought ALPHA 10 20.00 (200.00)", activity)
    result = HSBCParser().parse(replace(pdf, pages=[text, *pdf.pages[1:]]))
    rows = [t for t in result.statements[0].transactions if "XYZ" in t.raw_line]
    assert len(rows) == 2
    assert all(bool(t.cash_group_reference) == linked for t in rows)
    if linked:
        assert rows[0].net_amount is None and rows[0].cash_delta is None
        assert rows[1].net_amount == -12717.38
        assert rows[0].cash_group_evidence == rows[1].cash_group_evidence
        assert rows[0].cash_group_evidence.endswith("2023090440003795")


def test_hsbc_holdings_only_cash_is_close_not_invented_opening():
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    text = pdf.pages[0].split("Account activity since your last statement")[0]
    text = text.replace("Equities", "Cash 123.45 1.0\nEquities", 1)
    text += ("Pending transactions\nOct3 Bought ALPHA 10 20.00 (200.00)\n"
             "ClosingBalanceafterSettlement $(76.55)\n")
    result = HSBCParser().parse(replace(pdf, pages=[text]))
    statement = result.statements[0]
    assert len(statement.cash_balances) == 1
    cash = statement.cash_balances[0]
    assert cash.closing_balance == 123.45 and cash.opening_balance is None
    assert cash.raw_line == "Cash 123.45 1.0"
    assert not statement.transactions
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("alteration,matched", [
    (None, True),
    ("missing_assignment", False),
    ("different_strike", False),
    ("different_quantity", False),
    ("different_name", False),
    ("partial_fill", False),
    ("ambiguous", False),
])
def test_hsbc_quantity_only_put_assignment_requires_printed_support(alteration, matched):
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    activity = "\n".join([
        "Sep5 Bought PUT-100AAA'23SP@20 2",
        "Sep6 Bought ALPHA CORP 200 20.00 (4009.00)",
        "ASOFSEP4,2023", "ASSIGNED",
    ])
    if alteration == "missing_assignment":
        activity = activity.replace("ASSIGNED", "")
    elif alteration == "different_strike":
        activity = activity.replace("@20", "@21")
    elif alteration == "different_quantity":
        activity = activity.replace("200 20.00", "100 20.00")
    elif alteration == "different_name":
        activity = activity.replace("Bought ALPHA", "Bought OTHER")
    elif alteration == "partial_fill":
        activity = activity.replace("@20 2", "@20 2 0.10")
    elif alteration == "ambiguous":
        activity = "Sep5 Bought PUT-100AAA'23SP@20 2\n" + activity
    pages = [p.replace("Sep5 Bought ALPHA 10 20.00 (200.00)", activity)
             for p in pdf.pages]
    result = HSBCParser().parse(replace(pdf, pages=pages))
    statement = result.statements[0]
    row = next(t for t in statement.transactions if "PUT-100AAA" in t.raw_line)
    assert row.quantity == 2 and row.net_amount is None
    if matched:
        assert row.txn_type == "option_assignment"
        assert row.position_delta == 2 and row.cash_delta == 0
        assert "ASSIGNED" in row.raw_line and "ALPHA CORP (AAA)" in row.raw_line
    else:
        assert row.txn_type == "option_buy_to_open"
        assert row.cash_delta is None
    assert validate_parse_result(result).is_valid


def test_hsbc_unreadable_option_quantity_is_not_silently_positive():
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    pages = [page.replace(
        "CALL-100AAA'2419JA@25 1 2.00 100.00 200.00 0.10",
        "CALL-100AAA'2419JA@25 �18 2.00 100.00 200.00 (0.10)",
    ) for page in pdf.pages]
    statement = HSBCParser().parse(replace(pdf, pages=pages)).statements[0]
    assert all(p.instrument.asset_type != "option" for p in statement.positions)
    assert any("unreadable sign" in q.reason for q in statement.quarantine)
    assert all(s.completeness != "complete" for s in statement.snapshot_sets
               if s.section_type == "positions")


def test_hsbc_assignment_can_use_staged_listing_identity(tmp_path):
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    pages = [p.replace("ALPHA CORP (AAA)", "ROGERSCOMMUNICATION-BNV").replace(
        "Sep5 Bought ALPHA 10 20.00 (200.00)",
        "Sep5 Bought PUT-100RCI.B'23SP@20 2\n"
        "Sep6 Bought ROGERSCOMMUNICATION-BNV 200 20.00 (4009.00)\nASSIGNED",
    ) for p in pdf.pages]
    result = HSBCParser().parse(replace(pdf, pages=pages))
    row = next(t for t in result.statements[0].transactions if "PUT-100RCI.B" in t.raw_line)
    assert row.txn_type == "option_buy_to_open"
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        resolve_parse_result(conn, institution_code="HSBC_IDI", result=result)
    assert row.txn_type == "option_assignment"
    assert row.quantity == row.position_delta == 2 and row.cash_delta == 0
    assert row.source_span.raw_text == row.raw_line
    assert row.source_span.bbox is None
    assert "ASSIGNED" in row.source_span.raw_text
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("name,duplicate,assigned", [
    ("TCENERGYCORP", False, True),
    ("UNKNOWNCORP", False, False),
    ("NUTRIENLTD", False, False),
    ("TCENERGYCORP", True, False),
])
def test_hsbc_pending_assignment_does_not_import_future_cash(tmp_path, name, duplicate, assigned):
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    option = "Sep29 Bought PUT-100TRP'23DC@55 20"
    pending = (f"Oct3 Bought {name} 2,000 55.000 (110,139.50)\n"
               "ASOFSEP28,2023\nASSIGNED")
    pages = [p.replace("Sep5 Bought ALPHA 10 20.00 (200.00)", option).replace(
        "Sep30 ClosingBalance $805.00",
        "Sep30 ClosingBalance $805.00\nPending transactions\n" + pending
        + ("\n" + pending if duplicate else "")
        + "\nClosingBalanceafterSettlement $(109,334.50)",
    ) for p in pdf.pages]
    result = HSBCParser().parse(replace(pdf, pages=pages))
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        resolve_parse_result(conn, institution_code="HSBC_IDI", result=result)
    statement = result.statements[0]
    row = next(t for t in statement.transactions if option in t.raw_line)
    assert (row.txn_type == "option_assignment") == assigned
    assert row.net_amount is None and row.quantity == 20
    assert row.cash_delta == (0 if assigned else None)
    assert all(t.trade_date <= "2023-09-30" for t in statement.transactions)
    assert statement.cash_balances[0].closing_balance == 805
    assert len(statement.transactions) == 2
    assert validate_parse_result(result).is_valid


def test_hsbc_equity_partial_fill_does_not_take_digits_from_name():
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    pages = [page.replace(
        "Sep5 Bought ALPHA 10 20.00 (200.00)",
        "Sep5 Bought RBBFDUSTR12MBILLETF 500 50.080\n"
        "Sep5 Bought RBBFDUSTR12MBILLETF 4,500 50.090 (250,451.88)",
    ) for page in pdf.pages]
    statement = HSBCParser().parse(replace(pdf, pages=pages)).statements[0]
    rows = [t for t in statement.transactions if 'RBBFDUSTR12MBILLETF' in t.raw_line]
    assert [(t.quantity, t.price, t.net_amount) for t in rows] == [
        (500, 50.08, None), (4500, 50.09, -250451.88),
    ]


def test_hsbc_nsf_return_is_printed_cash_outflow():
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    pages = [page.replace(
        "Sep5 Bought ALPHA 10 20.00 (200.00)",
        "Sep5 Bought ALPHA 10 20.00 (200.00)\n"
        "Sep6 TSF RTN123-456789-10NSF (270.00)",
    ) for page in pdf.pages]
    result = HSBCParser().parse(replace(pdf, pages=pages))
    row = next(
        t for s in result.statements for t in s.transactions
        if "TSF RTN" in t.raw_line
    )
    assert row.txn_type == "transfer_out" and row.net_amount == -270
    assert all("TSF RTN" not in q.raw_line for s in result.statements for q in s.quarantine)


def test_hsbc_currency_etf_internal_transfer_is_units_not_cash():
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    pages = [page.replace(
        "Sep5 Bought ALPHA 10 20.00 (200.00)",
        "Sep5 InternalTfr. HORIZONSUSDOLLCURRETF (1,500)",
    ) for page in pdf.pages]
    statement = HSBCParser().parse(replace(pdf, pages=pages)).statements[0]
    row = next(t for t in statement.transactions if 'InternalTfr' in t.raw_line)
    assert row.txn_type == 'journal'
    assert row.quantity == -1500
    assert row.net_amount == 0
    assert row.instrument is not None and row.instrument.symbol == 'DLR'


def test_hsbc_compact_furniture_and_february_option_code():
    from dataclasses import replace
    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    text = pdf.pages[0].replace("2419JA@25", "24FB@25")
    text = text.replace("Options/Rights/Warrants", "\n".join([
        "Page3/7", "*000005H24*", "2024013120000000",
        "Statementperiod September1,2023toSeptember30,2023",
        "Account#1A-2BCD-E", "Options/Rights/Warrants",
    ]))
    result = HSBCParser().parse(replace(pdf, pages=[text, *pdf.pages[1:]]))
    statement = result.statements[0]
    assert not statement.quarantine
    option = next(p for p in statement.positions if p.instrument.asset_type == "option")
    assert option.instrument.option_expiry == "2024-02-16"


def test_hsbc_option_trade_financial_columns_and_blank_partial_fill():
    from dataclasses import replace

    pdf = load_fixture("hsbc/monthly_two_accounts.txt")
    text = pdf.pages[0].replace("Sep5 Bought ALPHA 10 20.00 (200.00)", "\n".join([
        "Sep5 Bought PUT-100XYZ'24MR@125 2 12.690",
        "Sep5 Bought PUT-100XYZ'24MR@125 8 12.700 (12,717.38)",
        "Sep6 Sold PUT-100XYZ'24MR@100 (20) 7.150 14,215.88",
    ]))
    result = HSBCParser().parse(replace(pdf, pages=[text, *pdf.pages[1:]]))
    rows = [t for t in result.statements[0].transactions
            if t.instrument and t.instrument.asset_type == "option"]
    assert [(t.quantity, t.price, t.net_amount) for t in rows] == [
        (2, 12.69, None), (8, 12.70, -12717.38), (-20, 7.15, 14215.88),
    ]
    assert rows[0].source_span and "12.690" in rows[0].raw_line
    assert validate_parse_result(result).is_valid


def test_hsbc_two_account_split_holdings_activity_and_cash():
    result = HSBCParser().parse(load_fixture("hsbc/monthly_two_accounts.txt"))
    assert result.errors == []
    assert len(result.statements) == 2
    assert sorted(statement.account.base_currency for statement in result.statements) == [
        "CAD",
        "USD",
    ]
    for statement in result.statements:
        assert statement.period_start == "2023-09-01"
        assert statement.period_end == "2023-09-30"
        assert statement.cash_balances
        assert statement.positions
        assert statement.transactions

    cad = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "CAD"
    )
    assert any(row.instrument.asset_type == "option" for row in cad.positions)
    buy = next(row for row in cad.transactions if row.txn_type == "buy")
    assert buy.net_amount == -200.0
    assert {
        (scope.section_type, scope.completeness)
        for scope in cad.snapshot_sets
    } == {
        ("cash", "complete"),
        ("positions", "complete"),
    }
    assert buy.source_span and buy.source_span.page_number == 1
    assert all(row.instrument.symbol not in {"CAD", "USD"} for row in cad.positions)
    assert validate_parse_result(result).is_valid


def test_hsbc_continued_account_sections_are_merged():
    result = HSBCParser().parse(load_fixture("hsbc/continued_account.txt"))
    assert result.errors == []
    assert len(result.statements) == 1
    statement = result.statements[0]
    assert statement.account.account_number == "2B-3CDE-E"
    assert statement.positions
    assert statement.transactions
    assert statement.cash_balances[0].closing_balance == 200.0
    assert statement.positions[0].source_span and statement.positions[0].source_span.page_number == 1
    assert statement.transactions[0].source_span and statement.transactions[0].source_span.page_number == 2
    assert statement.cash_balances[0].source_span and statement.cash_balances[0].source_span.page_number == 2


def test_hsbc_name_only_holding_resolves_and_parenthesized_cash_stays_negative(
    tmp_path,
):
    result = HSBCParser().parse(
        load_fixture("hsbc/name_only_holdings_negative_cash.txt")
    )
    statement = result.statements[0]

    assert statement.cash_balances[0].opening_balance == 8949.29
    assert statement.cash_balances[0].closing_balance == -96022.38
    assert len(statement.positions) == 1
    assert statement.positions[0].instrument.resolution_method == (
        "unresolved_printed_identity"
    )

    db_path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(db_path)
    with sqlite_db.session(db_path) as conn:
        resolve_parse_result(conn, institution_code="HSBC_IDI", result=result)

    assert statement.positions[0].instrument.symbol == "CASH"
    assert statement.positions[0].instrument.asset_type == "etf"
    assert statement.snapshot_sets[0].completeness == "complete"


def test_hsbc_fx_conversion_and_refund_complete_the_cash_equation():
    result = HSBCParser().parse(load_fixture("hsbc/cash_fx_refund.txt"))
    statement = result.statements[0]
    transactions = {row.txn_type: row for row in statement.transactions}

    assert transactions["deposit"].net_amount == 270000.0
    assert transactions["fx_conversion"].net_amount == -270000.0
    assert transactions["adjustment"].net_amount == 10.0
    assert sum(row.net_amount or 0.0 for row in statement.transactions) == 10.0
    assert statement.cash_balances[0].opening_balance == 100.0
    assert statement.cash_balances[0].closing_balance == 110.0
