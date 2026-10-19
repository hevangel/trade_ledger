"""Self-contained tests for the TD parser."""
from dataclasses import replace

import pytest

from ledger.db import sqlite as sqlite_db
from ledger.ingest.identity_resolution import resolve_parse_result
from ledger.parsers.name_resolver import resolve_ticker
from ledger.parsers.td import TDParser, _valid_td_option_token
from ledger.parsers.validation import validate_parse_result

from .fixture_loader import load_fixture


@pytest.mark.parametrize("change,accepted", [
    ("none", True), ("balance", False), ("name", False),
    ("amount", False), ("closing", False), ("unknown", False),
])
def test_td_backdated_distribution_reclassification(change, accepted):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pair = ("Dec 30 Dividend BMO EQUAL WGT BKS IDX -20.00 80.00\n"
            "Reinvestment Plan ETF\n"
            "Dec 30 Capital Gains BMO EQUAL WGT BKS IDX -50 20.00 100.00\n"
            "Dividend ETF\n")
    if change == "balance":
        pair = pair.replace("80.00", "90.00")
    if change == "name":
        pair = pair.replace("Capital Gains BMO EQUAL WGT BKS IDX", "Capital Gains DIFFERENT FUND")
    if change == "amount":
        pair = pair.replace("-50 20.00", "-50 25.00")
    if change == "unknown":
        pair += "Mar 2 Mystery Event 7.00 107.00\n"
    pdf.pages = [page.replace("January 1 to January 31", "March 1 to March 31")
                 .replace("Jan 5 Dividend", pair + "Mar 5 Dividend")
                 .replace("Cash-closing balance $130.00", "" if change == "closing"
                          else "Cash-closing balance $130.00") for page in pdf.pages]
    result = TDParser().parse(pdf)
    rows = [row for stmt in result.statements for row in stmt.transactions
            if row.raw_line.startswith("Dec 30")]
    assert bool(rows) == accepted
    if accepted:
        assert [(r.trade_date, r.net_amount, r.cash_effective_precision) for r in rows] == [
            ("2015-12-30", -20.0, "statement_period"),
            ("2015-12-30", 20.0, "statement_period"),
        ]
        assert rows[1].quantity == -50
        assert all(row.cash_effective_date is None for row in rows)
        assert validate_parse_result(result).is_valid
    else:
        assert sum(q.raw_line.startswith("Dec 30") for stmt in result.statements
                   for q in stmt.quarantine) == 2


@pytest.mark.parametrize("printed_date,balance,closing,accepted", [
    ("Dec 29", "100.00", True, True),
    ("Dec 10", "100.00", True, False),
    ("Feb 1", "100.00", True, False),
    ("Dec 29", "999.00", True, False),
    ("Dec 29", "100.00", False, False),
])
def test_td_prior_period_zero_cash_exchange(printed_date, balance, closing, accepted):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [p.replace(
        "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
        f"{printed_date} Exchange ALPHA CORP -10 0.00 {balance}\n"
        "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
    ).replace("Cash-closing balance $130.00", "Cash-closing balance $130.00" if closing else "")
        for p in pdf.pages]
    result = TDParser().parse(pdf)
    rows = [t for s in result.statements for t in s.transactions if "Exchange" in t.raw_line]
    assert bool(rows) == accepted
    if accepted:
        assert rows[0].trade_date == "2015-12-29"
        assert rows[0].quantity == -10
        assert rows[0].net_amount == 0
        assert rows[0].cash_effective_precision == "statement_period"
        assert validate_parse_result(result).is_valid
    else:
        assert any("Exchange" in q.raw_line for s in result.statements for q in s.quarantine)


@pytest.mark.parametrize("legacy", [True, False])
@pytest.mark.parametrize("battery", [False, True])
def test_td_identified_common_preserves_quantity_and_unavailable_values(tmp_path, legacy, battery):
    pdf = load_fixture("td/legacy_cash_comparison.txt" if legacy else "td/modern_monthly.txt")
    original = ("10 Seg ALPHA CORP AAA 20.00 200.00 210.00 50.00" if legacy
                else "ALPHA CORP (AAA) 10 SEG 20.00 200.00 210.00 10.00 50.00%")
    replacement = ("120 Seg NORTELNETWORKS CORP N/D 250.00 N/D 0.00" if legacy
                   else "NORTEL NETWORKS 120 SEG N/D 250.00 N/D -250.00 0.00%\nCORP")
    if battery:
        replacement = replacement.replace("NORTELNETWORKS CORP", "BATTERYTECHNOLOGIESINC")
        replacement = replacement.replace("NORTEL NETWORKS", "BATTERY").replace("\nCORP", "\nTECHNOLOGIES INC")
    pdf.pages = [page.replace(original, replacement) for page in pdf.pages]
    result = TDParser().parse(pdf)
    db = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(db)
    with sqlite_db.session(db) as conn:
        resolve_parse_result(conn, institution_code="TD_WB", result=result)
    position = next(p for s in result.statements for p in s.positions
                    if p.instrument.security_key == ("cusip:07132T102" if battery else "cusip:656568508"))
    assert position.quantity == 120 and position.book_value == 250
    assert position.market_price is None and position.market_value is None
    assert position.instrument.symbol == "" and position.instrument.asset_type == "equity"
    assert position.unrealized_pnl == (None if legacy else -250)
    assert ("INC" if battery else "CORP") in position.raw_line
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("continuation", ["INC", "", "PREFERRED"])
def test_td_battery_removal_requires_complete_name(tmp_path, continuation):
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [p.replace("Oct 5 Buy ALPHA CORP (AAA) 10 20.00 200.00 800.00",
        "Oct 5 Defunct Security BATTERY TECHNOLOGIES -120 0.00 1,000.00\n" + continuation)
        .replace("Ending cash balance $800.00", "Ending cash balance $1,000.00") for p in pdf.pages]
    result = TDParser().parse(pdf)
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        resolve_parse_result(conn, institution_code="TD_WB", result=result)
    row = next(t for s in result.statements for t in s.transactions if "Defunct Security" in t.raw_line)
    assert row.quantity == -120 and row.net_amount == 0 and row.txn_type == "journal"
    resolved = row.instrument is not None and row.instrument.security_key == "cusip:07132T102"
    assert resolved == (continuation == "INC")


@pytest.mark.parametrize("continuation", ["", "TECHNOLOGIES", "TECHNOLOGIES INC PREFERRED"])
def test_td_battery_holding_requires_complete_name(continuation):
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [p.replace("ALPHA CORP (AAA) 10 SEG 20.00 200.00 210.00 10.00 50.00%",
        "BATTERY 120 SEG N/D 250.00 N/D -250.00 0.00%\n" + continuation) for p in pdf.pages]
    result = TDParser().parse(pdf)
    assert not any("BATTERY" in (p.instrument.name or "") for s in result.statements for p in s.positions)
    assert any("BATTERY" in q.raw_line for s in result.statements for q in s.quarantine)


@pytest.mark.parametrize("year,currency,name,accepted", [
    (2019, "USD", "ALTABA INC *", True),
    (2025, "USD", "ALTABA INC *", False),
    (2019, "CAD", "ALTABA INC *", False),
    (2019, "USD", "ALTABA INC PREFERRED *", False),
])
def test_td_altaba_predecessor_unpriced_holding(year, currency, name, accepted):
    pdf = load_fixture("td/modern_monthly.txt")
    old = ("BETA CORP (BBB) 5 SEG 30.00 150.00 160.00 10.00 50.00%" if currency == "USD"
           else "ALPHA CORP (AAA) 10 SEG 20.00 200.00 210.00 10.00 50.00%")
    pdf.pages = [p.replace("2025", str(year)).replace(old,
        f"{name} 120 SEG N/D -250.00 N/D 250.00 0.00%") for p in pdf.pages]
    result = TDParser().parse(pdf)
    rows = [p for s in result.statements for p in s.positions if p.instrument.symbol == "AABA"]
    assert bool(rows) == accepted
    if accepted:
        row = rows[0]
        assert row.quantity == 120 and row.book_value == -250 and row.unrealized_pnl == 250
        assert row.market_price is None and row.market_value is None
        assert row.instrument.asset_type == "equity"
    else:
        assert any(name in q.raw_line for s in result.statements for q in s.quarantine)


@pytest.mark.parametrize("price,mv", [("N/D", "N/D"), ("0.000", "0.00")])
def test_td_escrow_holding_preserves_unavailable_versus_zero(price, mv):
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [p.replace("BETA CORP (BBB) 5 SEG 30.00 150.00 160.00 10.00 50.00%",
        f"ESCROW-ALTABA INC 400 {price} -3,332.00 {mv} 3,332.00 0.00%") for p in pdf.pages]
    result = TDParser().parse(pdf)
    row = next(p for s in result.statements for p in s.positions if p.instrument.name == "ESCROW-ALTABA INC")
    assert row.quantity == 400 and row.book_value == -3332
    assert row.market_value == (None if mv == "N/D" else 0)
    assert row.market_price == (None if price == "N/D" else 0)
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("continuation", ["", "LIMITED", "CORP PREFERRED"])
def test_td_nortel_ambiguous_share_class_remains_quarantined(continuation):
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [page.replace(
        "ALPHA CORP (AAA) 10 SEG 20.00 200.00 210.00 10.00 50.00%",
        "NORTEL NETWORKS 120 SEG N/D 250.00 N/D -250.00 0.00%\n" + continuation,
    ) for page in pdf.pages]
    result = TDParser().parse(pdf)
    assert not any("NORTEL" in (p.instrument.name or "")
                   for stmt in result.statements for p in stmt.positions)
    assert any("NORTEL" in q.raw_line for stmt in result.statements for q in stmt.quarantine)


def test_td_pmc_sierra_disposition_preserves_predecessor():
    from ledger.parsers.td import _instrument_from_description

    # The legacy quantity-first parser passes the extracted security name.
    old = _instrument_from_description("PMC-SIERRAINC *", "USD")
    assert old.symbol == "PMCS"
    assert resolve_ticker("PMC-SIERRA INC", "USD") == ("PMCS", "equity")
    assert resolve_ticker("PMC-SIERRA INC WARRANTS", "USD") is None
    assert resolve_ticker("PMC-SIERRA INC", "CAD") is None


def test_td_altaba_exchange_does_not_alias_escrow_claim():
    from ledger.parsers.td import _instrument_from_description

    old = _instrument_from_description("ALTABA INC * -400 0.00 100.00", "USD")
    escrow = _instrument_from_description("ESCROW-ALTABA INC 400 0.00 100.00", "USD")
    assert old.symbol == "AABA"
    assert escrow.resolution_method == "unresolved_printed_identity"
    for name in ("ESCROW-ALTABA INC", "ALTABA INC WARRANTS", "ALTABA INC PREFERRED"):
        assert resolve_ticker(name, "USD") is None
    assert resolve_ticker("ALTABA INC", "CAD") is None


def test_td_dpcm_exchange_preserves_printed_predecessor_class():
    from ledger.parsers.td import _instrument_from_description

    instrument = _instrument_from_description(
        "DPCM CAPITAL INC CL-A * -700 6,929.84 4,298.33", "USD",
    )
    assert instrument.symbol == "XPOA"
    assert instrument.asset_type == "equity"
    for name in ("DPCM CAPITAL INC", "DPCM CAPITAL INC CL-B",
                 "DPCM CAPITAL INC CL-A WARRANTS", "D-WAVE QUANTUM INC"):
        assert resolve_ticker(name, "USD") != ("XPOA", "equity")
    assert resolve_ticker("DPCM CAPITAL INC CL-A", "CAD") is None


def test_td_legacy_acquisition_disposition_require_cash_chain():
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [p.replace(
        "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
        "Jan 5 Acquisition 7 BETAINC 20.00 80.00\n"
        "Jan 5 Disposition -10 ALPHAINC * 50.00 130.00\n"
        "Jan 5 Acquisition 2 GAMMACORP 10.00 999.00\n"
        "Jan 5 Acquisition DELTAINC 10.00",
    ) for p in pdf.pages]
    result = TDParser().parse(pdf)
    statement = next(s for s in result.statements if s.transactions)
    assert [(t.txn_type, t.quantity, t.net_amount) for t in statement.transactions] == [
        ("journal", 7, -20), ("journal", -10, 50),
    ]
    assert any("GAMMACORP" in q.raw_line for q in statement.quarantine)
    assert any("DELTAINC" in q.raw_line for q in statement.quarantine)
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("name,code,currency", [
    ("TDCDNB/C EQTY-I/NL'FRAC", "TDB968C", "CAD"),
    ("TDJPNINDX-I SER/NL'FRAC", "TDB658C", "CAD"),
    ("TDUSM/MKT U$-I/NL'FRAC", "TDB166C", "USD"),
    ("RBCOSHCDNEQTY/NL'FRAC", "RBF550C", "CAD"),
    ("RBCCDNDIV /NL'FRAC", "RBF266C", "CAD"),
])
def test_td_additional_legacy_fund_codes(name, code, currency):
    assert resolve_ticker(name, currency=currency) == (code, "mutual_fund")
    other_currency = "USD" if currency == "CAD" else "CAD"
    assert resolve_ticker(name, currency=other_currency) != (code, "mutual_fund")
    if "-I" in name:
        assert resolve_ticker(name.replace("-I", "-Q"), currency=currency) != (code, "mutual_fund")


@pytest.mark.parametrize("name,symbol", [("BANK OFMONTREAL", "BMO"), ("BANK OFNOVA SCOTIA", "BNS")])
def test_td_compact_bank_common_share_names(name, symbol):
    assert resolve_ticker(name, currency="CAD") == (symbol, "equity")
    assert resolve_ticker(name + " 840.00 70000.00", currency="CAD") == (symbol, "equity")
    assert resolve_ticker(name + " PREFERRED SERIES A", currency="CAD") != (symbol, "equity")
    assert resolve_ticker(name, currency="USD") != (symbol, "equity")


@pytest.mark.parametrize("name,code", [
    ("TD DIV INCM-I /NL'FRAC", "TDB627C"),
    ("TD CDN S/C EQ-I /NL'FRAC", "TDB628C"),
    ("TD CDN EQ SER-I /NL'FRAC", "TDB161C"),
    ("RBC CDN DIV-F /NL'FRAC", "RBF607C"),
    ("RBC CDN DIV /NL'FRAC", "RBF266C"),
    ("RBC OSH CDN EQTY /NL", "RBF550C"),
])
def test_td_legacy_fund_series_keep_distinct_printed_codes(name, code):
    assert resolve_ticker(name, currency="CAD") == (code, "mutual_fund")
    assert resolve_ticker(name, currency="USD") != (code, "mutual_fund")
    if "-I" in name or "-F" in name:
        other_series = name.replace("-I", "-Q").replace("-F", "-Q")
        assert resolve_ticker(other_series, currency="CAD") != (code, "mutual_fund")
    if name.startswith("TD "):
        assert resolve_ticker(name.replace(" ", ""), currency="CAD") == (code, "mutual_fund")


def test_td_zero_cash_exchange_does_not_need_inferred_cash_direction():
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [p.replace(
        "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
        "Jan 5 Exchange -10 ALPHAINC * 0.00 999.00",
    ) for p in pdf.pages]
    result = TDParser().parse(pdf)
    row = next(t for s in result.statements for t in s.transactions if "Exchange" in t.raw_line)
    assert (row.txn_type, row.quantity, row.net_amount) == ("journal", -10, 0)
    assert validate_parse_result(result).is_valid


def test_td_money_market_series_i_identity_is_specific():
    assert resolve_ticker("TD CDN MNY MKT-I /NL'FRAC", currency="CAD") == (
        "TDB164C", "mutual_fund",
    )
    assert resolve_ticker("TD CDN MNY MKT-D /NL'FRAC", currency="CAD") != (
        "TDB164C", "mutual_fund",
    )
    assert resolve_ticker("TD CDN MNY MKT-I /NL'FRAC", currency="USD") != (
        "TDB164C", "mutual_fund",
    )


def test_td_prior_interest_reversal_is_current_cash_and_fund_sale_has_code():
    pdf = load_fixture("td/modern_monthly.txt")
    pages = [page.replace(
        "Beginning cash balance $500.00",
        "Beginning cash balance $500.00\n"
        "Sep 16 Cancel Interest DEBIT INT REBATE 04/09 10.00 510.00",
    ).replace(
        "Oct 6 Sell BETA CORP (BBB) -2 30.00 60.00 560.00",
        "Oct 6 Sell TD CDN S/C EQ-D /NL'FRAC -2.000 30.00 60.00 560.00",
    ) for page in pdf.pages]
    result = TDParser().parse(replace(pdf, pages=pages))
    usd = next(s for s in result.statements if s.account.base_currency == "USD")
    reversal = next(t for t in usd.transactions if "Cancel Interest" in t.raw_line)
    assert reversal.instrument is None and reversal.net_amount == 10
    assert reversal.cash_effective_precision == "statement_period"
    sale = next(t for t in usd.transactions if "TD CDN S/C EQ-D" in t.raw_line)
    assert sale.instrument.symbol == "TDB3046C"
    assert not usd.quarantine


def test_td_last_business_day_income_and_tax_chain_from_opening_cash():
    pdf = load_fixture("td/modern_monthly.txt")
    pages = [page.replace(
        "Beginning cash balance $500.00",
        "Beginning cash balance $500.00\n"
        "Sep 29 Withholding Tax SAMPLE ETF 10 -10.00 490.00\n"
        "Sep 29 Dividends SAMPLE ETF 10 40.00 530.00",
    ) for page in pdf.pages]
    result = TDParser().parse(replace(pdf, pages=pages))
    usd = next(s for s in result.statements if s.account.base_currency == "USD")
    carried = [t for t in usd.transactions if t.trade_date == "2025-09-29"]
    assert [(t.txn_type, t.net_amount, t.cash_effective_precision) for t in carried] == [
        ("tax_withholding", -10, "statement_period"),
        ("dividend", 40, "statement_period"),
    ]
    assert all("SAMPLE ETF" not in q.raw_line for q in usd.quarantine)


def test_td_legacy_cash_total_uses_current_cash_not_prior_cash_equivalents():
    result = TDParser().parse(load_fixture("td/legacy_cash_comparison.txt"))
    assert not result.errors
    statement = result.statements[0]
    cash = next(scope for scope in statement.snapshot_sets if scope.section_type == "cash")
    assert cash.reported_total == 130
    assert statement.cash_balances[0].closing_balance == 130


@pytest.mark.parametrize("verb,kind", [("Adjustment", "journal"), ("Stock Split", "stock_split")])
def test_td_queue_option_cells_bank_reference_and_fractional_journal(verb, kind):
    pdf = load_fixture("td/queue_regressions.txt")
    pdf.pages = [page.replace("Adjustment", verb) for page in pdf.pages]
    result = TDParser().parse(pdf)
    statement = result.statements[0]
    assert not statement.quarantine
    options = [p for p in statement.positions if p.instrument.asset_type == "option"]
    assert [(p.quantity, p.book_value, p.market_value) for p in options] == [
        (8, 100, 848), (10, None, 2000), (-2, -150, -150),
    ]
    assert options[0].instrument.option_expiry == "2026-12-18"
    assert options[2].instrument.option_root == "5ABC"
    bank, correction, reinvestment, option_adjustment = statement.transactions
    assert bank.quantity is None and bank.instrument is None
    assert bank.net_amount == -100 and bank.resolution_method is None
    assert correction.txn_type == "journal" and correction.quantity == 0.001
    assert correction.instrument.symbol == "RBF678C"
    assert correction.net_amount == 0
    assert reinvestment.txn_type == "reinvest_dividend" and reinvestment.quantity == 1.250
    assert reinvestment.instrument.symbol == "RBF610C"
    assert reinvestment.net_amount == 0 and "12.50" in reinvestment.description
    assert option_adjustment.txn_type == kind and option_adjustment.quantity == -90
    assert option_adjustment.net_amount == 0
    assert option_adjustment.instrument.option_strike == 15
    assert validate_parse_result(result).is_valid


def test_td_modern_dual_account_holdings_activity_and_cash():
    result = TDParser().parse(load_fixture("td/modern_monthly.txt"))
    assert result.errors == []
    assert sorted(statement.account.account_number for statement in result.statements) == [
        "AB12CD-CAD",
        "AB12CD-USD",
    ]
    for statement in result.statements:
        assert statement.period_start == "2025-10-01"
        assert statement.period_end == "2025-10-31"
        assert statement.positions
        assert statement.transactions
        assert statement.cash_balances

    cad = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "CAD"
    )
    assert next(row for row in cad.transactions if row.txn_type == "buy").net_amount == -200.0

    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    option_positions = [
        position
        for position in usd.positions
        if position.instrument.asset_type == "option"
    ]
    assert option_positions
    short_position = next(
        position for position in usd.positions if position.instrument.symbol == "SHRT"
    )
    assert short_position.quantity == -2000.0
    assert short_position.market_price == 30.48
    assert short_position.market_value == -60960.0
    assert option_positions[0].instrument.option_expiry == "2026-02-20"
    assert any(
        transaction.instrument
        and transaction.instrument.asset_type == "option"
        for transaction in usd.transactions
    )
    adjusted_expiry = next(
        transaction
        for transaction in usd.transactions
        if transaction.txn_type == "option_expiration"
    )
    assert adjusted_expiry.instrument is not None
    # The printed OCC adjustment marker stays part of the root, matching the
    # holdings-table instrument for the same contract.
    assert adjusted_expiry.instrument.symbol == "BABA+$"
    assert adjusted_expiry.instrument.option_expiry == "2025-01-17"
    assert adjusted_expiry.quantity == -10
    assert validate_parse_result(result).is_valid


def test_td_name_only_buy_resolves_to_exact_same_statement_holding(tmp_path):
    result = TDParser().parse(load_fixture("td/modern_monthly.txt"))
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    velo_buy = next(
        transaction
        for transaction in usd.transactions
        if "VELO3D" in (transaction.description or "")
    )
    assert velo_buy.quantity == 2_000
    assert velo_buy.price == 25
    assert velo_buy.net_amount == -50_009.99
    assert velo_buy.instrument is not None
    assert velo_buy.instrument.name == "VELO3D INC-NEW"
    assert velo_buy.instrument.resolution_method == "unresolved_printed_identity"

    db_path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(db_path)
    with sqlite_db.session(db_path) as conn:
        counts = resolve_parse_result(conn, institution_code="TD_WB", result=result)

    assert counts["same_statement_holding"] == 1
    assert velo_buy.instrument is not None
    assert velo_buy.instrument.symbol == "VELO"
    assert velo_buy.resolution_method == "same_statement_holding"


def test_td_legacy_bundle_splits_every_month_and_currency():
    result = TDParser().parse(load_fixture("td/legacy_bundle.txt"))
    assert result.errors == []
    assert len(result.statements) == 4
    assert {
        (statement.period_start, statement.period_end)
        for statement in result.statements
    } == {
        ("2016-01-01", "2016-01-31"),
        ("2016-02-01", "2016-02-29"),
    }
    assert {statement.account.account_number for statement in result.statements} == {
        "ZX90YU-CAD",
        "ZX90YU-USD",
    }
    assert all(statement.positions for statement in result.statements)
    assert all(statement.cash_balances for statement in result.statements)
    assert validate_parse_result(result).is_valid


def test_td_full_header_bundle_splits_every_month_with_complete_scopes():
    result = TDParser().parse(
        load_fixture("td/full_header_bundle_known_broken.txt")
    )
    assert result.errors == []
    assert {
        (statement.period_start, statement.period_end)
        for statement in result.statements
    } == {
        ("2020-01-01", "2020-01-31"),
        ("2020-02-01", "2020-02-29"),
    }
    assert all(
        {
            (scope.currency, scope.section_type, scope.completeness)
            for scope in statement.snapshot_sets
        } == {
            ("CAD", "cash", "complete"),
            ("CAD", "positions", "complete"),
        }
        for statement in result.statements
    )
    assert all(
        transaction.source_span and transaction.source_span.page_number == 1
        for statement in result.statements
        for transaction in statement.transactions
    )
    assert validate_parse_result(result).is_valid


def test_td_repeated_account_fragments_merge_into_one_scope_per_currency():
    result = TDParser().parse(load_fixture("td/repeated_account_fragment.txt"))
    assert result.errors == []
    assert len(result.statements) == 2
    cad = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "CAD"
    )
    assert len(cad.positions) == 1
    assert len(cad.transactions) == 2
    assert len(cad.cash_balances) == 1
    assert cad.page_numbers == (1, 3)
    assert cad.cash_balances[0].opening_balance == 100.0
    assert cad.cash_balances[0].closing_balance == 115.0
    assert cad.transactions[-1].source_span and cad.transactions[-1].source_span.page_number == 3
    assert {
        (scope.currency, scope.section_type, scope.completeness)
        for scope in cad.snapshot_sets
    } == {
        ("CAD", "cash", "complete"),
        ("CAD", "positions", "complete"),
    }
    assert all(scope.issues == [] for scope in cad.snapshot_sets)
    assert validate_parse_result(result).is_valid


def test_td_reported_balances_and_multiline_holdings_preserve_source_rows():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages[0] = pdf.pages[0].replace(
        "Account type: Direct Trading - CDN",
        """Account type: Direct Trading - CDN
Beginning balance $1,000.00
Change in your account $10.00
Ending balance $1,010.00
Cash 800.00 800.00 79.21%
Total equities $200.00 $210.00 20.79%""",
    )

    result = TDParser().parse(pdf)
    cad = next(row for row in result.statements if row.account.base_currency == "CAD")
    totals = {scope.section_type: scope for scope in cad.snapshot_sets}

    assert totals["positions"].reported_total == 210.0
    assert totals["cash"].reported_total == 800.0
    assert totals["summary"].opening_total == 1_000.0
    assert totals["summary"].reported_change == 10.0
    assert totals["summary"].reported_total == 1_010.0
    usd = next(row for row in result.statements if row.account.base_currency == "USD")
    velo = next(row for row in usd.positions if row.instrument.symbol == "VELO")
    assert velo.raw_line.splitlines() == [
        "VELO3D INC-NEW 2,000 SEG 25.000 50,000.00 50,000.00 0.00 10.00%",
        "(VELO)",
    ]


def test_td_disclosure_pages_are_not_owned_by_financial_statements():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages.append("Account number: AB12CD\nAccount type: Direct Trading - US\nDisclosures")
    pdf.page_count += 1

    result = TDParser().parse(pdf)

    assert all(pdf.page_count not in statement.page_numbers for statement in result.statements)


def test_td_option_holding_skips_harmless_intervening_header_lines():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "\n20FE@35",
            "\nPage 1 of 2\nDescription Quantity\n20FE@35",
        )
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    option = next(
        position.instrument
        for position in usd.positions
        if position.instrument.asset_type == "option"
    )
    assert option.option_expiry == "2026-02-20"
    assert validate_parse_result(result).is_valid


def test_td_signed_close_month_code_and_pending_activity_boundary():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Ending cash balance -$49,649.99",
            """Oct 22 Withholding tax BETA CORP 5 -10.00 350.00
Oct 23 Assign PUT -100 BBB'25 24FB@30 1 0.00 350.00
Ending cash balance -$350.00
Pending activity in your account this period
Nov 1 Buy BETA CORP (BBB) 1 100.00 -100.00 250.00
Ending cash balance $250.00""",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    tax = next(row for row in usd.transactions if row.txn_type == "tax_withholding")
    assignment = next(
        row for row in usd.transactions if row.txn_type == "option_assignment"
    )

    assert tax.net_amount == -10.0
    assert assignment.instrument is not None
    assert assignment.instrument.option_expiry == "2025-02-24"
    assert usd.cash_balances[0].closing_balance == -350.0
    assert not any(row.trade_date == "2025-11-01" for row in usd.transactions)
    assert validate_parse_result(result).is_valid


def test_td_disposition_cash_events_and_in_kind_transfer():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Ending cash balance -$49,649.99",
            """Oct 22 Disposition BETA CORP (BBB) -5 150.00 510.00
Oct 23 Web Banking AB123 TSF FR 9999999 1,000.00 1,510.00
Oct 24 Admin FeeCharged PAPER STATEMENT FEE 2.00 1,508.00
Oct 25 CIL BETA CORP 5.00 1,513.00
Oct 26 Transfer In BETA CORP (BBB) 10 0.00 1,513.00
Ending cash balance $1,513.00""",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    disposition = next(
        row for row in usd.transactions if row.description.startswith("BETA CORP")
        and row.txn_type == "sell"
        and row.trade_date == "2025-10-22"
    )
    transfer = next(
        row for row in usd.transactions if row.trade_date == "2025-10-26"
    )

    assert (disposition.quantity, disposition.price, disposition.net_amount) == (
        -5.0,
        None,
        150.0,
    )
    assert next(row for row in usd.transactions if row.trade_date == "2025-10-23").net_amount == 1000.0
    assert next(row for row in usd.transactions if row.trade_date == "2025-10-24").net_amount == -2.0
    assert next(row for row in usd.transactions if row.trade_date == "2025-10-25").net_amount == 5.0
    assert transfer.txn_type == "transfer_in"
    assert transfer.quantity == 10.0
    assert transfer.net_amount == 0.0
    assert transfer.instrument is not None
    assert transfer.instrument.symbol == "BBB"
    assert validate_parse_result(result).is_valid


def test_td_income_preserves_printed_sign_and_canonicalizes_unsigned():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Ending cash balance -$49,649.99",
            """Oct 20 Interest INTEREST TO OCT 20 -21.08 338.92
Oct 21 Dividend BETA CORP (BBB) 10.00 348.92
Ending cash balance $348.92""",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    interest = next(
        row for row in usd.transactions if row.txn_type == "interest_income"
    )
    dividend = next(row for row in usd.transactions if row.txn_type == "dividend")

    # The printed -21.08 is source evidence; the unsigned dividend keeps the
    # canonical inflow direction.
    assert interest.net_amount == -21.08
    assert dividend.net_amount == 10.0
    assert validate_parse_result(result).is_valid


def test_td_drip_echo_recorded_as_reinvestment_on_printing_statement():
    pdf = load_fixture("td/modern_monthly.txt")
    # TD prints each month-end DRIP reinvestment once, on the next month's
    # statement, dated the prior pay date with $0.00 cash. It is the only
    # appearance of that row, so it is recorded here rather than quarantined.
    pdf.pages = [
        page.replace(
            "Beginning cash balance $500.00\nOct 6 Sell",
            """Beginning cash balance $500.00
Sep 30 Dividend TD DIV INCM-D /NL'FRAC 2.526 0.00 500.00
Reinvestment Plan VALUE = 47.86
Oct 6 Sell""",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    echo = next(
        row for row in usd.transactions if row.txn_type == "reinvest_dividend"
    )
    assert echo.trade_date == "2025-09-30"
    assert echo.quantity == 2.526
    assert echo.net_amount == 0.0
    assert echo.instrument is not None
    assert echo.instrument.asset_type == "mutual_fund"
    assert "Reinvestment Plan VALUE = 47.86" in (echo.description or "")
    assert all("TD DIV INCM" not in (row.raw_line or "") for row in usd.quarantine)
    assert validate_parse_result(result).is_valid


def test_td_cash_dividend_echo_still_quarantines_out_of_period():
    pdf = load_fixture("td/modern_monthly.txt")
    # A cash-carrying echo repeats a dividend the prior statement already
    # recorded, so it stays in quarantine as a duplicate.
    pdf.pages = [
        page.replace(
            "Ending cash balance -$49,649.99",
            """Sep 29 Dividends TORONTO DOMINION BANK 100 40.00 400.00
Ending cash balance $400.00""",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    assert not any(
        row.txn_type == "dividend" and row.raw_line.startswith("Sep 29")
        for row in usd.transactions
    )
    quarantined = next(
        row for row in usd.quarantine if "TORONTO DOMINION" in (row.raw_line or "")
    )
    assert "outside the statement period" in quarantined.reason
    assert validate_parse_result(result).is_valid


def test_td_prior_month_end_dividend_is_statement_period_cash():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Ending cash balance -$49,649.99",
            """Sep 30 Dividends TORONTO DOMINION BANK 100 40.00 -49,609.99
Ending cash balance -$49,609.99""",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(s for s in result.statements if s.account.base_currency == "USD")
    dividend = next(row for row in usd.transactions if row.raw_line.startswith("Sep 30"))
    assert dividend.trade_date == "2025-09-30"
    assert dividend.net_amount == 40.0
    assert dividend.cash_effective_date is None
    assert dividend.cash_effective_precision == "statement_period"
    assert all("TORONTO DOMINION" not in row.raw_line for row in usd.quarantine)
    assert validate_parse_result(result).is_valid


def test_td_unknown_numeric_activity_marks_cash_scope_incomplete():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Ending cash balance -$49,649.99",
            "Oct 22 Mystery Event 10.00 370.00\nEnding cash balance $370.00",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )

    assert any("unknown verb" in row.reason for row in usd.quarantine)
    assert next(
        scope for scope in usd.snapshot_sets if scope.section_type == "cash"
    ).completeness == "unknown"
    cash_scope = next(
        scope for scope in usd.snapshot_sets if scope.section_type == "cash"
    )
    assert cash_scope.issues
    assert cash_scope.issues[0].blocks_completeness


def test_td_legacy_cross_currency_conversion_preserves_each_printed_cash_leg():
    base = load_fixture("td/legacy_cash_comparison.txt")
    for account_type, direction, amount, closing, expected in (
        ("CDN", "TFR", "132.83", "232.83", 132.83),
        ("US", "TTO", "35.00", "65.00", -35.0),
    ):
        pdf = load_fixture("td/legacy_cash_comparison.txt")
        pdf.pages = [
            page.replace("Direct Trading - CDN", f"Direct Trading - {account_type}")
            .replace(
                "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                f"Jan 5 Conversion WM401 {direction}ZX90YU@1.3283 {amount} {closing}",
            )
            .replace("Cash-closing balance $130.00", f"Cash-closing balance ${closing}")
            for page in base.pages
        ]
        result = TDParser().parse(pdf)
        statement = next(s for s in result.statements if s.transactions)
        txn = statement.transactions[0]
        assert txn.txn_type == "fx_conversion"
        assert txn.net_amount == expected
        assert txn.instrument is None
        assert not statement.quarantine
        assert validate_parse_result(result).is_valid


def test_td_modern_spaced_conversion_preserves_each_printed_sign():
    # The 2026 layout prints spaced tokens and a signed amount on the
    # outgoing leg ("Conversion JJ014 TTO AB12CDU @1.4067 -28.13 771.87");
    # the incoming leg prints an unsigned positive TFR amount.
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Oct 5 Buy ALPHA CORP (AAA) 10 20.00 200.00 800.00",
            "\n".join((
                "Oct 5 Buy ALPHA CORP (AAA) 10 20.00 200.00 800.00",
                "Oct 9 Conversion JJ014 TTO AB12CDU @1.4067 -28.13 771.87",
            )),
        ).replace("Ending cash balance $800.00", "Ending cash balance $771.87")
        .replace(
            "Ending cash balance -$49,649.99",
            "\n".join((
                "Oct 9 Conversion JJ014 TFR AB12CDC @1.4067 20.00 -49,629.99",
                "Ending cash balance -$49,629.99",
            )),
        )
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    cad = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "CAD"
    )
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    cad_conversion = next(
        row for row in cad.transactions if row.txn_type == "fx_conversion"
    )
    usd_conversion = next(
        row for row in usd.transactions if row.txn_type == "fx_conversion"
    )
    assert cad_conversion.net_amount == -28.13
    assert cad_conversion.instrument is None
    assert "JJ014 TTO" in (cad_conversion.description or "")
    assert usd_conversion.net_amount == 20.0
    assert not cad.quarantine
    assert not usd.quarantine
    for statement in (cad, usd):
        cash_scope = next(
            scope for scope in statement.snapshot_sets if scope.section_type == "cash"
        )
        assert cash_scope.completeness == "complete"
    assert validate_parse_result(result).is_valid


def test_td_conversion_sign_contradicting_direction_stays_quarantined():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Oct 5 Buy ALPHA CORP (AAA) 10 20.00 200.00 800.00",
            "Oct 9 Conversion JJ014 TFR AB12CDU @1.4067 -28.13 771.87",
        ).replace("Ending cash balance $800.00", "Ending cash balance $771.87")
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    cad = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "CAD"
    )
    assert not any(row.txn_type == "fx_conversion" for row in cad.transactions)
    assert any(
        "printed sign contradicts its printed direction" in row.reason
        for row in cad.quarantine
    )


def test_td_legacy_corporate_action_legs_require_printed_balance_chain():
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [
        page.replace(
            "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
            "\n".join((
                "Jan 5 Exchange -10 ALPHAINC * 20.00 120.00",
                "Jan 5 Stock Dividend -10 ALPHAINC * 5.00 125.00",
                "Jan 5 Exchange 10 BETAINC 20.00 105.00",
                "Jan 5 Stock Dividend 3 GAMMACORP 4.00 101.00",
            )),
        ).replace("Cash-closing balance $130.00", "Cash-closing balance $101.00")
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    statement = next(s for s in result.statements if s.transactions)
    assert [(t.txn_type, t.quantity, t.net_amount) for t in statement.transactions] == [
        ("journal", -10.0, 20.0),
        ("journal", -10.0, 5.0),
        ("journal", 10.0, -20.0),
        ("journal", 3.0, -4.0),
    ]
    assert not statement.quarantine
    assert validate_parse_result(result).is_valid

def test_td_legacy_cheque_continuation_uses_printed_balance():
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [
        page.replace(
            "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
            "Jan 5 Cheque Issued By\nFirm 350 TF1868 3301767 35.00 65.00",
        ).replace("Cash-closing balance $130.00", "Cash-closing balance $65.00")
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    statement = next(s for s in result.statements if s.transactions)
    assert statement.transactions[0].txn_type == "withdrawal"
    assert statement.transactions[0].net_amount == -35.0
    assert not statement.quarantine
    assert validate_parse_result(result).is_valid


def test_td_smci_exchange_split_credit_and_sale_use_wrapped_printed_name():
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [
        page.replace("January 1 to January 31, 2016", "October 1 to October 31, 2024")
        .replace("Direct Trading - CDN", "Direct Trading - US")
        .replace(
            "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
            "\n".join((
                "Oct 1 Exchange SUPER MICRO COMPUTER -200 90.00 190.00",
                "INC*",
                "Oct 1 Exchange SUPER MICRO 200 -90.00 100.00",
                "COMPUTER-NEW",
                "Oct 1 Stock Split PUT -100 SMCI'25 JA@40 18 0.00 100.00",
                "Oct 2 Stock Split SUPER MICRO 1,800 0.00 100.00",
                "COMPUTER-NEW",
                "Oct 31 Sell SUPER MICRO -2,000 0.025 50.00 150.00",
                "COMPUTER-NEW JX-724439",
            )),
        ).replace("Cash-closing balance $130.00", "Cash-closing balance $150.00")
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    statement = next(s for s in result.statements if s.transactions)
    assert [(row.txn_type, row.quantity, row.instrument.symbol) for row in statement.transactions] == [
        ("journal", -200.0, "SMCI"),
        ("journal", 200.0, "SMCI"),
        ("stock_split", 18.0, "SMCI"),
        ("stock_split_credit", 1800.0, "SMCI"),
        ("sell", -2000.0, "SMCI"),
    ]
    assert not statement.quarantine
    assert validate_parse_result(result).is_valid

    without_sale = load_fixture("td/legacy_cash_comparison.txt")
    without_sale.pages = [
        page.replace("January 1 to January 31, 2016", "October 1 to October 31, 2024")
        .replace("Direct Trading - CDN", "Direct Trading - US")
        .replace(
            "Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
            "\n".join((
                "Oct 1 Exchange SUPER MICRO COMPUTER -200 90.00 190.00",
                "Oct 1 Exchange SUPER MICRO 200 -90.00 100.00",
                "COMPUTER-NEW",
                "Oct 2 Stock Split SUPER MICRO 1,800 0.00 100.00",
                "COMPUTER-NEW",
            )),
        )
        for page in without_sale.pages
    ]
    unproven = TDParser().parse(without_sale)
    split = next(row for row in unproven.statements[0].transactions
                 if row.txn_type == "stock_split")
    assert split.quantity is None


@pytest.mark.parametrize("holding,split,date,currency,expected", [
    (40, 38, "Jul 20", "US", True),
    (40, 40, "Jul 20", "US", False),
    (40, 38, "Jul 10", "US", False),
    (40, 38, "Jul 20", "CDN", False),
])
def test_td_alphabet_additional_shares_require_reviewed_date_and_printed_holding(
    holding, split, date, currency, expected,
):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [
        page.replace("January 1 to January 31, 2016", "July 1 to July 31, 2022")
        .replace("Direct Trading - CDN", f"Direct Trading - {currency}")
        .replace("10 Seg ALPHA CORP AAA", f"{holding} Seg ALPHABET INC CL-C GOOG")
        .replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                 f"{date} Stock Split ALPHABET INC CL-C {split} 0.00 100.00")
        .replace("Cash-closing balance $130.00", "Cash-closing balance $100.00")
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    row = next(s for s in result.statements if s.transactions).transactions[0]
    assert row.net_amount == 0
    if expected:
        assert (row.txn_type, row.quantity, row.instrument.symbol) == (
            "stock_split_credit", split, "GOOG",
        )
    else:
        assert row.txn_type == "stock_split"
        assert row.quantity is None
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("holding,split,date,currency,continuation,expected", [
    (40, 20, "May 18", "CDN", "COMMERCE", True),
    (40, 40, "May 18", "CDN", "COMMERCE", False),
    (40, 20, "May 10", "CDN", "COMMERCE", False),
    (40, 20, "May 18", "US", "COMMERCE", False),
    (40, 20, "May 18", "CDN", "PREFERRED", False),
])
def test_td_cibc_split_requires_complete_name_date_currency_and_holding(
    holding, split, date, currency, continuation, expected,
):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [p.replace("January 1 to January 31, 2016", "May 1 to May 31, 2022")
        .replace("Direct Trading - CDN", f"Direct Trading - {currency}")
        .replace("10 Seg ALPHA CORP AAA", f"{holding} Seg CDN IMPERIAL BK COMMERCE CM")
        .replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                 f"{date} Stock Split CDN IMPERIAL BK {split} 0.00 100.00\n{continuation}")
        .replace("Cash-closing balance $130.00", "Cash-closing balance $100.00")
        for p in pdf.pages]
    result = TDParser().parse(pdf)
    row = next(s for s in result.statements if s.transactions).transactions[0]
    assert row.net_amount == 0
    if expected:
        assert (row.txn_type, row.quantity, row.instrument.symbol) == ("stock_split_credit", split, "CM")
    else:
        assert row.txn_type == "stock_split" and row.quantity is None
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("parent_name,parent,child_name,child,year,day,child_qty", [
    ("INTL BUSINESS MACHINES", "IBM", "KYNDRYL HOLDINGS INC", "KD", 2021, 8, 20),
    ("PFIZER INC", "PFE", "VIATRIS INC", "VTRS", 2020, 19, 12),
])
@pytest.mark.parametrize("amount,expected", [(25, True), (24, False)])
def test_td_reviewed_spinoff_preserves_basis_rows_and_parent_shares(
    parent_name, parent, child_name, child, year, day, child_qty, amount, expected,
):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [
        page.replace("January 1 to January 31, 2016", f"November 1 to November 30, {year}")
        .replace("Direct Trading - CDN", "Direct Trading - US")
        .replace("10 Seg ALPHA CORP AAA 20.00 200.00 210.00 50.00",
                 f"100 Seg {parent_name} {parent} 20.00 200.00 210.00 50.00\n"
                 f"{child_qty} Seg {child_name} {child} 20.00 200.00 210.00 50.00")
        .replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                 f"Nov {day} Stock Dividend {parent_name} -100 25.00 125.00\n"
                 f"Nov {day} Stock Dividend {child_name} {child_qty} -{amount}.00 100.00")
        .replace("Cash-closing balance $130.00", "Cash-closing balance $100.00")
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    rows = next(s for s in result.statements if s.transactions).transactions
    assert [r.net_amount for r in rows] == [25, -amount]
    if expected:
        assert [(r.txn_type, r.quantity, r.position_delta, r.cash_delta) for r in rows] == [
            ("adjustment", -100, 0, 0), ("spinoff", child_qty, child_qty, 0),
        ]
    else:
        assert all(r.txn_type == "dividend" for r in rows)
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("howmet_qty,expected", [(100, True), (99, False)])
def test_td_arconic_basis_allocation_and_rename_are_separate(howmet_qty, expected):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [
        page.replace("January 1 to January 31, 2016", "April 1 to April 30, 2020")
        .replace("Direct Trading - CDN", "Direct Trading - US")
        .replace("10 Seg ALPHA CORP AAA 20.00 200.00 210.00 50.00",
                 f"{howmet_qty} Seg HOWMET AEROSPACE INC HWM 20.00 200.00 210.00 50.00\n"
                 "25 Seg ARCONIC CORP ARNC 20.00 200.00 210.00 50.00")
        .replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                 "Apr 3 Stock Dividend ARCONIC INC * -100 25.00 125.00\n"
                 "Apr 3 Stock Dividend ARCONIC CORP 25 -25.00 100.00\n"
                 "Apr 6 Exchange ARCONIC INC * -100 200.00 300.00\n"
                 "Apr 6 Exchange HOWMET AEROSPACE INC 100 -200.00 100.00")
        .replace("Cash-closing balance $130.00", "Cash-closing balance $100.00")
        for page in pdf.pages
    ]
    result = TDParser().parse(pdf)
    rows = next(s for s in result.statements if s.transactions).transactions
    assert [r.net_amount for r in rows] == [25, -25, 200, -200]
    assert [r.quantity for r in rows[2:]] == [-100, 100]
    if expected:
        assert [(r.txn_type, r.quantity, r.position_delta, r.cash_delta) for r in rows[:2]] == [
            ("adjustment", -100, 0, 0), ("spinoff", 25, 25, 0),
        ]
    else:
        assert all(r.txn_type == "dividend" for r in rows[:2])
    assert validate_parse_result(result).is_valid


def test_td_alcoa_reverse_split_preserves_both_printed_share_legs():
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [page.replace("January 1 to January 31, 2016", "October 1 to October 31, 2016")
                 .replace("Direct Trading - CDN", "Direct Trading - US")
                 .replace("10 Seg ALPHA CORP AAA", "66 Seg ALCOAINC-NEW AA")
                 .replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                          "Oct06 Reverse Split -200 ALCOAINC * 100.00 200.00\n"
                          "Oct06 Reverse Split 66 ALCOAINC-NEW 100.00 100.00")
                 .replace("Cash-closing balance $130.00", "Cash-closing balance $100.00")
                 for page in pdf.pages]
    result = TDParser().parse(pdf)
    rows = next(s for s in result.statements if s.transactions).transactions
    assert [(r.txn_type, r.quantity, r.cash_delta) for r in rows] == [
        ("stock_split_debit", -200, 0), ("stock_split_credit", 66, 0),
    ]
    assert [r.net_amount for r in rows] == [100, 100]
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("rename_quantity,expected", [(100, True), (99, False)])
def test_td_alcoa_basis_row_is_not_a_second_share_debit(rename_quantity, expected):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [page.replace("January 1 to January 31, 2016", "November 1 to November 30, 2016")
                 .replace("Direct Trading - CDN", "Direct Trading - US")
                 .replace("10 Seg ALPHA CORP AAA 20.00 200.00 210.00 50.00",
                          "100 Seg ARCONICINC ARNC 20.00 200.00 210.00 50.00\n"
                          "33 Seg ALCOACORP AA 20.00 200.00 210.00 50.00")
                 .replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                          "Nov 04 Exchange -100 ALCOAINC * 200.00 300.00\n"
                          "Nov 04 Stock Dividend -100 ALCOAINC * 25.00 325.00\n"
                          f"Nov 04 Exchange {rename_quantity} ARCONICINC 200.00 125.00\n"
                          "Nov 04 Stock Dividend 33 ALCOACORP 24.00 101.00")
                 .replace("Cash-closing balance $130.00", "Cash-closing balance $101.00")
                 for page in pdf.pages]
    result = TDParser().parse(pdf)
    rows = next(s for s in result.statements if s.transactions).transactions
    assert [r.net_amount for r in rows] == [200, 25, -200, -24]
    assert rows[1].quantity == -100
    assert rows[1].txn_type == ("adjustment" if expected else "journal")
    assert rows[1].position_delta == (0 if expected else None)
    assert rows[3].quantity == 33
    assert validate_parse_result(result).is_valid


def test_td_wrapped_security_position_preserves_signed_units_and_printed_zero():
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [page.replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
                             "Jan 5 Security Position\n"
                             "Adjustment -0.007 TDUSM/MKT U$-I/NL'FRAC 0.00 100.00")
                 .replace("Direct Trading - CDN", "Direct Trading - US")
                 .replace("Cash-closing balance $130.00", "Cash-closing balance $100.00")
                 for page in pdf.pages]
    result = TDParser().parse(pdf)
    row = next(s for s in result.statements if s.transactions).transactions[0]
    assert (row.txn_type, row.quantity, row.net_amount) == ("journal", -0.007, 0)
    assert row.instrument.symbol == "TDB166C"
    assert validate_parse_result(result).is_valid


def test_td_unrecognized_numeric_holding_marks_position_scope_incomplete():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "(SHRT)\nOptions",
            "(SHRT)\n...2..0..0....CORRUPTED...ROW...5..0..0...\nOptions",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )

    assert any("unrecognized holding row" in row.reason for row in usd.quarantine)
    assert next(
        scope for scope in usd.snapshot_sets if scope.section_type == "positions"
    ).completeness == "unknown"


def test_td_legacy_trade_reads_leading_quantity_before_name():
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [
        page.replace(
            "Ending cash balance -$49,649.99",
            """Oct 22 Sell -132.957 TD JPN INDEX-I SER/NL'FRAC 9.660 1,284.36 1,644.36
Ending cash balance $1,644.36""",
        )
        for page in pdf.pages
    ]

    result = TDParser().parse(pdf)
    usd = next(
        statement
        for statement in result.statements
        if statement.account.base_currency == "USD"
    )
    row = next(transaction for transaction in usd.transactions if transaction.trade_date == "2025-10-22")

    assert row.txn_type == "sell"
    assert row.quantity == -132.957
    assert row.price == 9.66
    assert row.net_amount == 1284.36
    assert row.instrument is not None
    assert row.instrument.name == "TD JPN INDEX-I SER/NL'FRAC"


def test_td_summary_filename_emits_annual_statement():
    result = TDParser().parse(
        load_fixture("td/Statement_AB12CD_2023_summary.txt")
    )
    assert len(result.statements) == 1
    statement = result.statements[0]
    assert statement.statement_type == "annual"
    assert statement.period_start == "2023-01-01"
    assert statement.period_end == "2023-12-31"


def test_td_option_token_rejects_invalid_month_codes():
    assert _valid_td_option_token("26", "13", "FB") is True
    assert _valid_td_option_token("26", "", "FB") is True
    assert _valid_td_option_token("26", "13", "GD") is False
    assert _valid_td_option_token("26", "32", "FB") is False


def test_td_summary_preserves_minus_before_dollar_sign():
    # TD prints negative account changes as "-$24,175.14"; the summary
    # capture must keep the printed sign (July 2026 58MRB0-USD).
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages[0] = pdf.pages[0].replace(
        "Account type: Direct Trading - CDN",
        """Account type: Direct Trading - CDN
Beginning balance $2,505,026.94
Change in your account -$24,175.14
Ending balance $2,480,851.80""",
    )

    result = TDParser().parse(pdf)
    cad = next(row for row in result.statements if row.account.base_currency == "CAD")
    summary = next(
        scope for scope in cad.snapshot_sets if scope.section_type == "summary"
    )

    assert summary.opening_total == 2_505_026.94
    assert summary.reported_change == -24_175.14
    assert summary.reported_total == 2_480_851.80


def test_td_split_swap_legs_furniture_and_adjusted_option_activity():
    # May 2026 58MRB0-CAD: a reverse split prints two book-swap legs with
    # the signed share counts inside the security name; a fractional-
    # residue journal prints an internal vehicle name and 0.00 cash; an
    # adjusted option root ("98TRI+$") appears in activity rows.
    result = TDParser().parse(load_fixture("td/split_and_furniture.txt"))
    by_period = {statement.period_start: statement for statement in result.statements}
    assert not any(statement.quarantine for statement in result.statements)

    march = by_period["2026-03-01"]
    # RBF-prefixed broker fund codes on holdings wraps carry printed
    # fund-code identity, exactly like the TDB codes.
    for position in march.positions:
        assert position.instrument.resolution_method == "printed_fund_code"
        assert position.instrument.symbol in {"RBF607C", "RBF610C"}
    exchange_in, exchange_out = march.transactions
    assert exchange_in.txn_type == "journal"
    assert exchange_in.quantity == 2_660.453
    assert exchange_in.net_amount == 0.0
    assert exchange_in.instrument.symbol == "RBF678C"
    assert exchange_out.txn_type == "journal"
    assert exchange_out.quantity == -967.364
    assert exchange_out.instrument.symbol == "RBF610C"

    april = by_period["2026-04-01"]
    position_note = april.transactions[0]
    assert position_note.txn_type == "journal"
    assert position_note.quantity == 0.001
    assert position_note.net_amount == 0.0
    assert position_note.instrument.symbol == "RBF678C"

    may = by_period["2026-05-01"]
    out_leg, in_leg, split_note = may.transactions
    assert out_leg.txn_type == "journal"
    assert out_leg.quantity == -100.0
    assert out_leg.net_amount == 12_196.99
    assert out_leg.instrument.symbol == "TRI"
    assert in_leg.txn_type == "journal"
    assert in_leg.quantity == 98.0
    assert in_leg.net_amount == -12_196.99
    assert in_leg.instrument.symbol == "TRI"
    # A 0.00 split note prints the resulting total, not a delta: the
    # quantity stays uncaptured and the row keeps the stock_split type.
    assert split_note.txn_type == "stock_split"
    assert split_note.quantity is None
    assert split_note.net_amount == 0.0

    june = by_period["2026-06-01"]
    transfer = next(
        transaction
        for transaction in june.transactions
        if transaction.txn_type == "transfer_out"
    )
    expiration = next(
        transaction
        for transaction in june.transactions
        if transaction.txn_type == "option_expiration"
    )
    fund_sell = next(
        transaction
        for transaction in june.transactions
        if transaction.txn_type == "sell"
        and transaction.raw_line.startswith("Jun 19 Sell TD CDN EQ-D")
    )
    # A TD fund name printed without its code resolves through the reviewed
    # name catalog (holdings pair name and TDB#### code on the same row).
    assert fund_sell.instrument.symbol == "TDB3089C"
    assert fund_sell.quantity == -2_792.832
    assert transfer.txn_type == "transfer_out"
    assert transfer.quantity == -10_000.0
    assert transfer.net_amount == 0.0
    assert transfer.instrument.symbol == "DLR"
    assert expiration.txn_type == "option_expiration"
    assert expiration.quantity == -1.0
    assert expiration.instrument.symbol == "98TRI+$"
    assert expiration.instrument.option_strike == 120.0
    assert expiration.instrument.option_expiry == "2026-06-19"
    assert expiration.instrument.option_type == "CALL"


def test_td_interest_memo_row_never_claims_an_instrument(tmp_path):
    # "Interest INTEREST TO JUL 16 -87.81" is a cash memo: deliberately
    # stored without an instrument and without the unresolved-identity
    # marker (July 2026 58MRB0 July statements).
    result = TDParser().parse(load_fixture("td/split_and_furniture.txt"))
    july = next(
        statement
        for statement in result.statements
        if statement.period_start == "2026-07-01"
    )
    assert not july.quarantine
    memo = july.transactions[0]
    assert memo.txn_type == "interest_income"
    assert memo.instrument is None
    assert memo.net_amount == -87.81
    # Abbreviated equity names on dividend rows resolve through the reviewed
    # name catalog (holdings wrap lines print the symbols on the same page).
    pac_div = next(
        transaction
        for transaction in july.transactions
        if transaction.txn_type == "dividend"
        and "CANADIAN PAC" in (transaction.raw_line or "")
    )
    cm_div = next(
        transaction
        for transaction in july.transactions
        if transaction.txn_type == "dividend"
        and "IMPERIAL" in (transaction.raw_line or "")
    )
    assert pac_div.instrument.symbol == "CP"
    assert cm_div.instrument.symbol == "CM"
    su_div = next(
        transaction
        for transaction in july.transactions
        if "SUNCOR" in (transaction.raw_line or "")
    )
    cnr_div = next(
        transaction
        for transaction in july.transactions
        if "CANADIAN NATIONAL" in (transaction.raw_line or "")
    )
    assert su_div.instrument.symbol == "SU"
    assert cnr_div.instrument.symbol == "CNR"

    db_path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(db_path)
    with sqlite_db.session(db_path) as conn:
        resolve_parse_result(conn, institution_code="TD_WB", result=result)
    assert memo.resolution_method is None


@pytest.mark.parametrize("quantity,name,symbol", [
    (-12.345, "TDCDNB/C EQTY-I/NL'FRAC", "TDB968C"),
    (23.456, "TDCDNEQSER-I /NL'FRAC", "TDB161C"),
])
def test_td_legacy_stock_exchange_leading_fractional_units(quantity, name, symbol):
    pdf = load_fixture("td/legacy_cash_comparison.txt")
    pdf.pages = [p.replace("Jan 5 Dividend ALPHA CORP (AAA) 30.00 130.00",
        f"Jan 5 Stock Exchange {quantity} {name} 0.00 100.00")
        .replace("Cash-closing balance $130.00", "Cash-closing balance $100.00") for p in pdf.pages]
    result = TDParser().parse(pdf)
    row = next(s for s in result.statements if s.transactions).transactions[0]
    assert (row.txn_type, row.quantity, row.net_amount) == ("journal", quantity, 0)
    assert row.instrument.symbol == symbol and row.instrument.asset_type == "mutual_fund"
    assert validate_parse_result(result).is_valid


@pytest.mark.parametrize("heading", ["COMMON SHARES", "COMMON SHARES (continued)"])
def test_td_common_shares_heading_without_country(heading):
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [p.replace("Canadian common shares", heading).replace(
        "Holdings in your account\n" + heading,
        "Holdings in your account\nCash 100.00 100.00 0.00 10.00%\n" + heading,
    ) for p in pdf.pages]
    result = TDParser().parse(pdf)
    cad = next(s for s in result.statements if s.account.base_currency == "CAD")
    assert any(p.instrument.symbol == "AAA" for p in cad.positions)
    assert next(s for s in cad.snapshot_sets if s.section_type == "positions").completeness == "complete"


@pytest.mark.parametrize("tail,complete", [
    ("Total Portfolio $100.00 $100.00 100.00%", True),
    ("Total Portfolio $100.00 $101.00 100.00%", False),
    ("", False),
    ("UNKNOWN SECURITY\nTotal Portfolio $100.00 $100.00 100.00%", False),
])
def test_td_cash_only_checkpoint_requires_adjacent_matching_total(tail, complete):
    pdf = load_fixture("td/modern_monthly.txt")
    pdf.pages = [p.replace("Canadian common shares\nALPHA CORP (AAA) 10 SEG 20.00 200.00 210.00 10.00 50.00%",
        "Cash 100.00 100.00 0.00 100.00%\n" + tail) for p in pdf.pages]
    result = TDParser().parse(pdf)
    cad = next(s for s in result.statements if s.account.base_currency == "CAD")
    assert cad.positions == []
    assert (next(s for s in cad.snapshot_sets if s.section_type == "positions").completeness == "complete") == complete


def test_td_legacy_seg_holdings_and_exchange_verbs():
    result = TDParser().parse(load_fixture("td/legacy_seg_holdings.txt"))
    assert result.errors == []
    jan, feb, mar = (
        result.statements[0], result.statements[1], result.statements[2],
    )

    # January: 2016-era "qty Seg NAME SYM tail" rows parse; the printed
    # FundServ code types the row as a mutual fund even though no section
    # header matched, and footnote/total/header furniture is skipped.
    jan_syms = {p.instrument.symbol: p for p in jan.positions}
    assert set(jan_syms) == {"BMO", "TDB628C", "BATTERYTECHNOLOGIESINC"}
    tdb = jan_syms["TDB628C"]
    assert tdb.instrument.asset_type == "mutual_fund"
    assert tdb.instrument.resolution_method == "printed_fund_code"
    assert tdb.quantity == 194.256
    assert all(
        "4U=" not in (q.raw_line or "")
        and "Totalportfolio" not in (q.raw_line or "")
        and "Direct Trading" not in (q.raw_line or "")
        for q in jan.quarantine
    )
    # The reviewed name is staged for identifier resolution; N/D stays NULL.
    battery = jan_syms["BATTERYTECHNOLOGIESINC"]
    assert battery.instrument.resolution_method == "unresolved_printed_identity"
    assert battery.market_value is None and battery.market_price is None
    assert not any("BATTERYTECHNOLOGIESINC" in q.raw_line for q in jan.quarantine)

    # February: N/D name-first rows parse with their wrapped names; cells
    # the statement prints as N/D stay uncaptured, but the position and its
    # book value persist. The ticker wrap supplies the symbol.
    feb_syms = {p.instrument.symbol: p for p in feb.positions}
    assert "CM" in feb_syms
    cm = feb_syms["CM"]
    assert cm.quantity == 1200.0
    assert cm.book_value == 61469.99
    assert cm.market_value == 126468.00
    assert "CDN IMPERIAL BK" in (cm.instrument.name or "")

    # Exchange legs record both printed facts: the signed unit movement and
    # the transferred value (the trailing number is a running balance).
    exchanges = [
        t for t in feb.transactions
        if t.txn_type == "journal" and "Exchange" in (t.raw_line or "")
    ]
    assert [(t.quantity, t.net_amount) for t in exchanges] == [
        (2379.892, -22516.16),
        (-769.017, 22516.16),
    ]
    # The defunct removal is an in-kind journal at the printed 0.00 price.
    defunct = next(
        t for t in feb.transactions
        if "Defunct Security" in (t.raw_line or "")
    )
    assert defunct.quantity == -1000.0
    assert defunct.net_amount == 0.0
    # The exchange pair nets to zero, so the cash chain still closes.
    assert feb.cash_balances[0].opening_balance == 5000.0
    assert feb.cash_balances[0].closing_balance == 5000.0
    assert validate_parse_result(result).is_valid

    # March: the 2016-era two-line Web Banking rows promote the cash amount
    # printed on their continuation line, with the continuation's verb
    # fixing the direction; the split DRIP row reinvests the printed units.
    mar_txns = mar.transactions
    deposit = next(t for t in mar_txns if t.txn_type == "transfer_in")
    assert deposit.net_amount == 10000.0
    assert "RX534TSFFR3301767" in (deposit.description or "")
    withdrawal = next(t for t in mar_txns if t.txn_type == "transfer_out")
    assert withdrawal.net_amount == -10.0
    drip = next(t for t in mar_txns if t.txn_type == "reinvest_dividend")
    assert drip.quantity == 0.553
    assert drip.net_amount is None
    assert drip.instrument is not None
    assert "TDCDNMNY" in (drip.instrument.name or "")
    assert "VALUE= 5.53" in (drip.description or "")
    assert mar.cash_balances[0].opening_balance == 5000.0
    assert mar.cash_balances[0].closing_balance == 14988.0


def test_td_december_annual_performance_report_is_its_own_statement():
    result = TDParser().parse(load_fixture("td/annual_performance_page.txt"))
    assert result.errors == []
    monthly = [s for s in result.statements if s.statement_type == "monthly"]
    annual = [s for s in result.statements if s.statement_type == "annual"]
    assert len(monthly) == 1 and len(annual) == 1
    # The performance page is excluded from the monthly statement: the
    # year-long "January 1 to December 31" header on that page must not
    # create a second monthly statement, and the annual record owns the page.
    assert monthly[0].page_numbers == (1,)
    assert monthly[0].period_start == "2026-12-01"
    assert annual[0].period_start == "2026-01-01"
    assert annual[0].period_end == "2026-12-31"
    assert annual[0].page_numbers == (2,)
    perf = annual[0].annual_performance
    assert len(perf) == 1
    row = perf[0]
    assert row.currency == "CAD"
    assert row.since_date == "2023-01-30"
    assert row.beginning_market_value == 1000.0
    assert row.deposits_transfers_in == 5.0
    assert row.withdrawals_transfers_out == 0.0
    assert row.net_investment_return == 10.0
    assert row.ending_market_value == 1015.0
    assert row.money_weighted_1y == 3.50
    assert row.money_weighted_since == 1.20
    assert validate_parse_result(result).is_valid
