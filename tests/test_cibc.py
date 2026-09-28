"""Self-contained tests for the CIBC parser."""
from __future__ import annotations

from dataclasses import replace

from ledger.parsers.cibc import (
    CIBCParser,
    _classify_activity,
    _normalize_cibc_pdf_glyphs,
    _parse_portfolio_block,
    _recover_damaged_lumn_option,
)
from ledger.parsers.validation import validate_parse_result

from .fixture_loader import load_fixture


def test_cibc_newmont_listing_is_dated_and_preserves_explicit_contracts():
    from ledger.parsers.cibc import _instr_from_desc

    name = "NEWMONT CORPORATION COMMON STOCK"
    assert _instr_from_desc(name, "CAD", as_of="2025-09-24").symbol == "NGT"
    assert _instr_from_desc(name, "CAD", as_of="2025-09-25").symbol == "NEM"
    assert _instr_from_desc(name, "USD", as_of="2025-09-24").symbol == "NEM"
    explicit = _instr_from_desc(name + " (NGT/TSX)", "CAD", as_of="2025-12-04")
    assert explicit.symbol == "NGT" and explicit.exchange == "TSX"
    option = _instr_from_desc("PUT NGT JAN 16 2026 100", "CAD", as_of="2025-12-04")
    assert option.symbol == "NGT" and option.asset_type == "option"


def test_cibc_duplicate_book_value_notice_date_requires_same_page_notice():
    fragment = "May 6, 2022 to"
    notice = (
        "The above security had Return of Capital and Phantom (non-cash) distributions "
        "in 2021, for which the book value was adjusted onn May 6, 2022 to\n"
        "reflect these distributions on your statement."
    )
    assert _normalize_cibc_pdf_glyphs(fragment) == fragment
    assert _normalize_cibc_pdf_glyphs(fragment + "\n" + notice).splitlines()[0] == ""
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    baseline = CIBCParser().parse(pdf)
    page = pdf.pages[0].replace("Nov 1 Opening", fragment + "\nNov 1 Opening")
    page += "\n" + notice
    result = CIBCParser().parse(replace(pdf, pages=[page, *pdf.pages[1:]]))
    assert sum(len(s.quarantine) for s in result.statements) == sum(
        len(s.quarantine) for s in baseline.statements
    )
    assert [(t.trade_date, t.quantity, t.net_amount) for s in result.statements for t in s.transactions] == [
        (t.trade_date, t.quantity, t.net_amount) for s in baseline.statements for t in s.transactions
    ]
    assert validate_parse_result(result).is_valid


def test_cibc_damaged_february_font_preserves_negative_option_and_sections():
    statement = CIBCParser().parse(load_fixture("cibc/monthly_dual_currency.txt")).statements[0]
    statement.positions.clear()
    statement.quarantine.clear()
    body = _normalize_cibc_pdf_glyphs(
        "C!ash & Ca!sh Equivalents\nCASH ð $200.00 ð $200.00 ð\n"
        "E!quities !\nSAMPLE CORP 10 $100.00 12.000 $120.00 10\n"
        "O!ther !\nPUT .XYZ DEC 15 2023 100 –2 –$300.00â 1.500 –$300.00 ð\n"
        "SAMPLE CORP\n$$\n*04034100*\nHRI-*04034100*\n060015"
    )
    assert _parse_portfolio_block(
        body, currency="USD", period_end="2023-11-30", stmt=statement,
    )
    assert statement.quarantine == []
    option = next(pos for pos in statement.positions if pos.instrument.asset_type == "option")
    assert (option.quantity, option.book_value, option.market_value) == (-2, -300, -300)
    assert any(pos.instrument.name == "SAMPLE CORP" for pos in statement.positions)


def test_cibc_merger_surrender_note_is_not_part_of_security_identity():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    page = pdf.pages[0].replace(
        "Nov 8 Transfer ALPHA CORP (AAA/TSX) 25 — —",
        "Nov 8 Merger ALPHA CORP -25 — —\nSHRS SURRENDERED - MERGER\n"
        "Nov 8 Merger BETA CORP 10 — —\nSHRS RECEIVED THRU MERGER",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[page])).statements[0]
    merger = next(row for row in statement.transactions if row.txn_type == "merger")
    assert merger.quantity == -25
    assert merger.position_delta == -25
    assert merger.description.endswith("SHRS SURRENDERED - MERGER")
    assert merger.instrument is not None and merger.instrument.name == "ALPHA CORP"
    received = next(row for row in statement.transactions if row.txn_type == "merger" and row.quantity > 0)
    assert received.position_delta == 10


def test_damaged_lumen_option_label_requires_reviewed_row_and_issuer():
    statement = CIBCParser().parse(load_fixture("cibc/monthly_dual_currency.txt")).statements[0]
    cases = [
        ("2022-03-31", "2022-03-11", "Sold PUT LU /14/22 10 -50 0.350 $100.00", "APR 14"),
        ("2022-03-31", "2022-03-11", "Sold PUT LU /18/22 10 -50 0.120 $100.00", "MAR 18"),
        ("2022-03-31", "2022-03-21", "Expired PUT LU /18/22 10 50 — —", "MAR 18"),
        ("2022-03-31", "2022-03-25", "Sold PUT LU /01/22 11 -50 0.270 $100.00", "APR 01"),
        ("2022-04-29", "2022-04-04", "Expired PUT LU /01/22 11 50 — —", "APR 01"),
        ("2022-04-29", "2022-04-18", "Expired PUT LU /14/22 10 50 — —", "APR 14"),
        ("2022-04-29", "2022-04-19", "Sold PUT LU /20/22 10.50 -20 0.290 $100.00", "MAY 20"),
        ("2022-04-29", "2022-04-19", "Sold PUT LU /20/22 10 -20 0.200 $100.00", "MAY 20"),
        ("2022-04-29", "2022-04-19", "Sold PUT LU /20/22 11 -12 0.460 $100.00", "MAY 20"),
        ("2022-05-31", "2022-05-24", "Expired PUT LU /20/22 10.50 20 — —", "MAY 20"),
        ("2022-05-31", "2022-05-24", "Expired PUT LU /20/22 10 20 — —", "MAY 20"),
        ("2022-05-31", "2022-05-24", "Expired PUT LU /20/22 11 12 — —", "MAY 20"),
    ]
    for period_end, trade_date, printed, expiry in cases:
        statement.period_end = period_end
        repaired = _recover_damaged_lumn_option(
            printed, trade_date=trade_date, statement=statement,
            next_line="LUMEN TECHNOLOGIES INC",
        )
        assert f"PUT LUMN {expiry} 2022" in repaired
        assert _recover_damaged_lumn_option(
            printed, trade_date=trade_date, statement=statement,
            next_line="OTHER COMPANY INC",
        ) == printed
    statement.period_end = "2022-05-31"
    assert _recover_damaged_lumn_option(
        cases[-1][2], trade_date="2022-04-19", statement=statement,
        next_line="LUMEN TECHNOLOGIES INC",
    ) == cases[-1][2]


def test_cibc_transfer_rate_dividend_and_auditor_notes_keep_row_context():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    page = pdf.pages[0].replace(
        "Nov 8 Transfer ALPHA CORP (AAA/TSX) 25 — —",
        "Nov 8 Transfer ALPHA CORP (AAA/TSX) 25 — —\nTFR TO TYPE 5",
    ).replace(
        "Nov 4 Dividend ALPHA CORP (AAA/TSX) 10 5.00 50.00",
        "Nov 4 Dividend ALPHA CORP (AAA/TSX) 10 5.00 50.00\n"
        "DIV CHG 800 SHS SHORT\nREC MAY 30 2023\nPAY JUN 20 2023",
    ).replace(
        "Nov 5 Bought CALL .XYZ DEC 15 2023 100 2 1.500 -$300.00",
        "Nov 5 Bought CALL .XYZ DEC 15 2023 100 2 1.500 -$300.00\n"
        "UNSOLICITED OPEN CONTRACT\nEXCHANGE RATE .73937153",
    ).replace(
        "CALL .XYZ DEC 15 2023 100 2 $300.00 1.500 $300.00 —",
        "CALL .XYZ DEC 15 2023 100 2 $300.00 1.500 $300.00 —\n"
        "Our auditors are conducting their annual examination of our accounts",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[page])).statements[0]
    assert not any("TFR TO TYPE" in q.raw_line or "EXCHANGE RATE" in q.raw_line
                   or "DIV CHG" in q.raw_line or "auditors" in q.raw_line
                   for q in statement.quarantine)
    transfer = next(t for t in statement.transactions if "TFR TO TYPE 5" in t.description)
    assert transfer.instrument is not None and transfer.instrument.symbol == "AAA"
    option = next(t for t in statement.transactions if "EXCHANGE RATE" in t.description)
    assert option.txn_type == "option_buy_to_open"



def test_cibc_prior_pay_date_and_security_transfer_signs():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    page = pdf.pages[0].replace(
        "Nov 1 Opening Cash Balance $1,000.00",
        "Nov 1 Opening Cash Balance $1,000.00\n"
        "Oct 28 Dividend ALPHA CORP (AAA/TSX) — — $5.00\n"
        "Nov 2 Transfer ALPHA CORP (AAA/TSX) 10 — -$100.00\n"
        "Nov 3 Transfer ALPHA CORP (AAA/TSX) -10 — $100.00",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[page])).statements[0]
    dividend = next(t for t in statement.transactions if t.trade_date == "2023-10-28")
    assert dividend.cash_effective_precision == "statement_period"
    assert dividend.net_amount == 5
    transfers = [
        t for t in statement.transactions
        if t.raw_line.startswith(("Nov 2 Transfer ALPHA", "Nov 3 Transfer ALPHA"))
    ]
    assert [(t.txn_type, t.quantity, t.net_amount) for t in transfers] == [
        ("transfer_in", 10, -100), ("transfer_out", -10, 100),
    ]
    assert validate_parse_result(CIBCParser().parse(replace(pdf, pages=[page]))).is_valid


def test_cibc_reinvestment_and_etf_legal_note_continuations():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    page = pdf.pages[0].replace(
        "Nov 4 Dividend ALPHA CORP (AAA/TSX) 10 5.00 50.00",
        "Nov 4 Dividend SYNTHETIC BALANCED FUND 1.5 — —\n"
        "CLASS A\nR EINVESTED DIV @ 10.000",
    ).replace(
        "Nov 8 Transfer ALPHA CORP (AAA/TSX) 25 — —",
        "Nov 8 Transfer ALPHA CORP (AAA/TSX) 25 — —\n"
        "ETF UNIT NEW NO PAR DEC 2014",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[page])).statements[0]
    reinvestment = next(t for t in statement.transactions if "SYNTHETIC BALANCED" in t.raw_line)
    assert reinvestment.txn_type == "reinvest_dividend"
    assert reinvestment.quantity == 1.5 and reinvestment.net_amount is None
    transfer = next(t for t in statement.transactions if t.raw_line.startswith("Nov 8 Transfer ALPHA"))
    assert "ETF UNIT NEW NO PAR DEC 2014" in transfer.description
    assert all("ETF UNIT NEW" not in q.raw_line and "R EINVESTED" not in q.raw_line
               for q in statement.quarantine)


def test_cibc_disclosures_end_the_portfolio_table():
    from dataclasses import replace
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    result = CIBCParser().parse(replace(pdf, pages=[pdf.pages[0] +
        "\nDisclosures\nRT0001. regulatory purposes, you are a client of WM.\n"
        "Annual examination on October 31, 2026.\n"]))
    statement = result.statements[0]
    assert any(p.instrument.asset_type == "option" for p in statement.positions)
    assert not any("RT0001" in q.raw_line or "examination" in q.raw_line for q in statement.quarantine)


def test_cibc_short_equity_quantity_can_touch_negative_book_value():
    from dataclasses import replace
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    text = pdf.pages[0].replace(
        "ALPHA CORP (AAA/TSX) 10 200.00 20.00 200.00 —",
        "ALPHA CORP (AAA/TSX) -10-$200.00 20.00 -$200.00 —",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[text])).statements[0]
    position = next(p for p in statement.positions if p.instrument.symbol == "AAA")
    assert (position.quantity, position.book_value, position.market_value) == (-10, -200, -200)


def test_cibc_wrapped_positive_expiry_quantity_and_tax_disclosure():
    from dataclasses import replace
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    text = pdf.pages[0].replace(
        "Nov 9 Expired PUT .RIO DEC 17 2021 60 20 — —",
        "Nov 9 Expired PUT .RIO DEC 17 2021 20 — —\n60.50 SAMPLE COMPANY",
    ).replace(
        "Nov 30 Closing Cash Balance $200.00",
        "Nov 20 Rtn of Cap SAMPLE FUND — —\nNL RTN OF CAPITAL YEAREND\nVALUE 12.34\n"
        "Nov 30 Closing Cash Balance $200.00",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[text])).statements[0]
    expiry = next(t for t in statement.transactions if t.instrument and t.instrument.symbol == "RIO")
    assert expiry.quantity == 20 and expiry.instrument.option_strike == 60.50
    assert "60.50 SAMPLE COMPANY" in expiry.raw_line
    assert not any("Rtn of Cap" in t.raw_line for t in statement.transactions)
    assert not any("VALUE" in q.raw_line or "Rtn of Cap" in q.raw_line for q in statement.quarantine)


def test_cibc_future_settlement_table_does_not_enter_current_activity():
    from dataclasses import replace
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    text = pdf.pages[0].replace(
        "Nov 30 Closing Cash Balance $200.00",
        "Nov 30 Closing Cash Balance $200.00\nFuture Settlement-U.S. Dollars\n"
        "Dec 1 Bought SAMPLE CORP 10 2.000 -$20.00",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[text])).statements[0]
    assert not any("Dec 1 Bought" in row.raw_line for row in statement.transactions)
    assert not any("Dec 1 Bought" in row.raw_line for row in statement.quarantine)
    assert statement.cash_balances[-1].closing_balance == 200
    assert len(statement.positions) == 3


def test_cibc_unpriced_option_retains_known_quantity_and_book_cost():
    from dataclasses import replace
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    text = pdf.pages[0].replace(
        "CALL .XYZ DEC 15 2023 100 2 $300.00 1.500 $300.00 —",
        "CALL .XYZ DEC 15 2023 100 2 $300.00 N/D N/D —",
    )
    statement = CIBCParser().parse(replace(pdf, pages=[text])).statements[0]
    option = statement.positions[-1]
    assert option.quantity == 2 and option.book_value == 300
    assert option.market_price is None and option.market_value is None


def test_cibc_dual_currency_activity_holdings_and_cash():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    parser = CIBCParser()
    assert parser.can_handle("CIBC Invest Direct", pdf.pages[0])

    result = parser.parse(pdf)
    assert result.errors == []
    assert len(result.statements) == 1
    statement = result.statements[0]
    assert statement.account.account_number == "111-22222"
    assert statement.period_start == "2023-11-01"
    assert statement.period_end == "2023-11-30"
    assert {cash.currency for cash in statement.cash_balances} == {"CAD", "USD"}
    assert {row.txn_type for row in statement.transactions} >= {
        "buy",
        "sell",
        "dividend",
    }
    assert any(
        row.instrument and row.instrument.asset_type == "option"
        for row in statement.transactions
    )
    assert {row.instrument.asset_type for row in statement.positions} >= {
        "equity",
        "mutual_fund",
        "option",
    }
    assert {
        (scope.currency, scope.section_type, scope.completeness)
        for scope in statement.snapshot_sets
    } == {
        ("CAD", "cash", "complete"),
        ("CAD", "positions", "complete"),
        ("USD", "cash", "complete"),
        ("USD", "positions", "complete"),
    }
    assert all(row.source_span and row.source_span.page_number == 1 for row in statement.transactions)
    assert all(row.source_span and row.source_span.page_number == 1 for row in statement.positions)
    assert all(row.source_span and row.source_span.page_number == 1 for row in statement.cash_balances)
    transfers = [row for row in statement.transactions if row.txn_type.startswith("transfer_")]
    account_transfers = [row for row in transfers if row.instrument is None]
    assert [(row.txn_type, row.instrument) for row in account_transfers] == [
        ("transfer_out", None),
        ("transfer_in", None),
    ]
    assert all("REFERENCE" not in (row.description or "") for row in transfers)
    aaa_transfer = next(
        row for row in transfers
        if row.instrument and row.instrument.symbol == "AAA"
    )
    assert aaa_transfer.quantity == 25
    xyz_transfer = next(
        row for row in transfers
        if row.instrument and row.instrument.asset_type == "option"
    )
    assert xyz_transfer.txn_type == "transfer_out"
    assert xyz_transfer.quantity == -3
    assert any(
        item.reason == "unclaimed activity-like row" and "REFERENCE" in item.raw_line
        for item in statement.quarantine
    )
    gamma = next(
        row for row in statement.transactions
        if row.instrument and row.instrument.symbol == "GAM"
    )
    assert gamma.quantity == 12_895.048
    assert gamma.net_amount == -177_441.02
    rio_expiry = next(
        row for row in statement.transactions
        if row.txn_type == "option_expiration"
        and row.instrument
        and row.instrument.symbol == "RIO"
    )
    assert rio_expiry.quantity == 20
    abc_expiry = next(
        row for row in statement.transactions
        if row.txn_type == "option_expiration"
        and row.instrument
        and row.instrument.symbol == "ABC"
    )
    assert abc_expiry.quantity is None
    assert any(
        item.reason == "option event has no printed contract quantity"
        and "CALL .ABC" in item.raw_line
        for item in statement.quarantine
    )
    assert validate_parse_result(result).is_valid


def test_cibc_tfsa_and_option_position():
    result = CIBCParser().parse(load_fixture("cibc/tfsa_option.txt"))
    assert result.errors == []
    statement = result.statements[0]
    assert statement.account.account_number == "333-44444"
    assert statement.account.account_type == "TFSA"
    assert statement.period_end == "2022-08-31"
    option = statement.positions[0].instrument
    assert option.asset_type == "option"
    assert option.option_root == "BCE"
    assert option.option_expiry == "2022-09-16"
    assert option.option_strike == 65.0

    # Strike wrapped onto the continuation line: the inline number is the
    # quantity ("70.50 ISHARES SILVER SHARES" carries the strike below the
    # row), so the row parses as 25 contracts at strike 70.50 and neither
    # the row nor its wrap quarantines.
    slv = statement.positions[1]
    assert (slv.instrument.option_root, slv.instrument.option_strike) == ("SLV", 70.5)
    assert slv.instrument.option_expiry == "2026-04-17"
    assert slv.quantity == 25.0
    assert slv.book_value == 17463.20
    assert slv.market_value == 13500.00
    assert all(
        "ISHARES SILVER" not in row.raw_line for row in statement.quarantine
    )

    # Negative quantity and book value printed flush together: the row
    # splits at the minus sign (-200 / -$127,743.05).
    gld = statement.positions[2]
    assert (gld.instrument.option_root, gld.instrument.option_strike) == ("GLD", 340.0)
    assert gld.quantity == -200.0
    assert gld.book_value == -127743.05
    assert gld.market_value == -62000.00

    # Activity rows whose contract description split across lines join the
    # strike-bearing continuation line: the quantity stays in the strike
    # slot and the number printed below the row is the strike.
    sold = next(row for row in statement.transactions
                if row.txn_type == "option_sell_to_close")
    assert sold.instrument.option_root == "SLV"
    assert sold.instrument.option_strike == 63.0
    assert sold.quantity == -50.0
    assert sold.net_amount == 17430.55

    bought = next(row for row in statement.transactions
                  if row.txn_type == "option_buy_to_close")
    assert bought.instrument.option_strike == 70.5
    assert bought.instrument.option_expiry == "2022-09-16"
    assert bought.quantity == 25.0
    assert bought.price == 6.97
    assert bought.net_amount == -17463.20
    assert "70.50 ISHARES SILVER SHARES" in bought.description

    expired = next(row for row in statement.transactions
                   if row.txn_type == "option_expiration")
    assert expired.instrument.option_strike == 70.5
    assert expired.quantity == -25.0
    assert "70.50 ISHARES SILVER SHARES" in expired.description

    # Both printed forms parse; every description line was consumed with
    # its row and nothing option-shaped is left quarantined.
    assert statement.quarantine == []


def test_cibc_tax_documents_are_explicitly_skipped_not_invalid():
    pdf = load_fixture("cibc/tfsa_option.txt")
    pdf.relpath = "tests/fixtures/cibc/Tax-Document_123.pdf"

    result = CIBCParser().parse(pdf)

    assert result.status == "skipped"
    assert result.skip_reason == "tax document; no brokerage statement extraction"
    assert result.errors == []
    assert result.statements == []


def test_cibc_disclosure_only_page_is_not_part_of_statement():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    pdf.pages.append("Disclosures — continued\nGeneral account information only")
    pdf.page_count += 1

    result = CIBCParser().parse(pdf)

    assert result.statements[0].page_numbers == (1,)


def test_cibc_eft_contribution_and_unlabelled_cash_adjustment():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "Nov 30 Closing Cash Balance $1,000.00",
            """Nov 20 EFT DEBIT BANK ACCOUNT — — $500,000.00
Nov 21 Contrib TRANSFER TO 9999999999 — — -$14,000.00
Nov 22 GRANITE REAL ESTATE — — -$0.62
Nov 30 Closing Cash Balance $1,000.00""",
        )
        for page in pdf.pages
    ]

    result = CIBCParser().parse(pdf)
    statement = result.statements[0]
    rows = {row.trade_date: row for row in statement.transactions}

    assert rows["2023-11-20"].txn_type == "deposit"
    assert rows["2023-11-20"].net_amount == 500_000.0
    assert rows["2023-11-21"].txn_type == "transfer_out"
    assert rows["2023-11-21"].instrument is None
    assert rows["2023-11-21"].net_amount == -14_000.0
    assert rows["2023-11-22"].txn_type == "adjustment"
    assert rows["2023-11-22"].net_amount == -0.62
    assert validate_parse_result(result).is_valid


def test_cibc_regular_cash_contributions_do_not_claim_security_identity():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "Nov 30 Closing Cash Balance $1,000.00",
            """Nov 8 Contrib REGULAR CONTRIBUTIO — — $140.00
Nov 17 Contrib REGULAR CONTRIBUTIO — — $600.00
Nov 30 Closing Cash Balance $1,000.00""",
        )
        for page in pdf.pages
    ]
    result = CIBCParser().parse(pdf)
    rows = [row for row in result.statements[0].transactions
            if "REGULAR CONTRIBUTIO" in row.raw_line]
    assert [(row.txn_type, row.net_amount, row.instrument) for row in rows] == [
        ("deposit", 140.0, None),
        ("deposit", 600.0, None),
    ]
    assert validate_parse_result(result).is_valid


def test_cibc_qqq_series_one_option_continuation_is_not_a_separate_row():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "Bought CALL .XYZ DEC 15 2023 100 2 1.500 -$300.00",
            "Bought CALL .QQQ DEC 15 2023 100 2 1.500 -$300.00\n"
            "INVESCO QQQ TRUST SERIES 1",
        ).replace(
            "CALL .XYZ DEC 15 2023 100 2 $300.00 1.500 $300.00 —",
            "CALL .QQQ DEC 15 2023 100 2 $300.00 1.500 $300.00 —\n"
            "INVESCO QQQ TRUST SERIES 1",
        )
        for page in pdf.pages
    ]
    result = CIBCParser().parse(pdf)
    usd = next(statement for statement in result.statements
               if any(row.currency == "USD" for row in statement.positions))
    option = next(row for row in usd.transactions
                  if row.instrument and row.instrument.option_root == "QQQ")
    assert "INVESCO QQQ TRUST SERIES 1" in option.description
    assert all("INVESCO QQQ TRUST SERIES 1" not in row.raw_line
               for row in usd.quarantine)
    assert validate_parse_result(result).is_valid


def test_cibc_printed_dba_listing_remains_etf_despite_fund_in_name():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "Portfolio Assets — U.S. Dollars\nOther",
            """Portfolio Assets — U.S. Dollars
Equities
INVESCO DB MULTI SECTOR 5,000 $115,069.45 20.020 $100,100.00 5,000
COMMODITY TRUST INVESCO DB
AGRICULTURE FUND
(DBA/US)
Other""",
        )
        for page in pdf.pages
    ]
    result = CIBCParser().parse(pdf)
    dba = next(row for statement in result.statements for row in statement.positions
               if row.instrument.symbol == "DBA")
    assert dba.instrument.asset_type == "etf"
    assert dba.quantity == 5000
    assert validate_parse_result(result).is_valid


def test_cibc_woodside_stock_distribution_uses_printed_adr_quantity():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "Nov 1 Opening Cash Balance $500.00",
            """Nov 1 Opening Cash Balance $500.00
Nov 6 Stock Dist WOODSIDE ENERGY GROUP LTD 433 — —
AMERICAN DEPOSITARY SHARES ECH
RPRSNTNG ONE ORD SHR
SPINOFF ON 1200 SHS
***BHP GROUP LIMITED
REC NOV 03 2023
PAY NOV 03 2023
Nov 7 Cash-lieu WOODSIDE ENERGY GROUP LTD — — $16.31
AMERICAN DEPOSITARY SHARES ECH
RPRSNTNG ONE ORD SHR
CASH IN LIEU OF .68000
REC NOV 03 2023
PAY NOV 03 2023 980228308000
Nov 13 Fee WOODSIDE ENERGY GROUP LTD — — -$60.00
AMERICAN DEPOSITARY SHARES ECH
RPRSNTNG ONE ORD SHR
DIV FEE ON 1200.00 SHS
REC NOV 03 2023
PAY NOV 03 2023""",
        ).replace(
            "Portfolio Assets — U.S. Dollars\nOther",
            """Portfolio Assets — U.S. Dollars
Equities
WOODSIDE ENERGY GROUP LTD 433 $10,007.64 21.560 $9,335.48 433
AMERICAN DEPOSITARY SHARES ECH
RPRSNTNG ONE ORD SHR
(WDS/US)
Other""",
        )
        for page in pdf.pages
    ]
    result = CIBCParser().parse(pdf)
    statement = result.statements[0]
    distribution = next(row for row in statement.transactions
                        if row.txn_type == "spinoff")
    assert distribution.instrument.symbol == "WDS"
    assert distribution.quantity == 433
    assert distribution.position_delta == 433
    assert distribution.net_amount is None
    assert all("SPINOFF ON" not in row.raw_line and "CASH IN LIEU" not in row.raw_line
               for row in statement.quarantine)
    assert validate_parse_result(result).is_valid


def test_cibc_unknown_dated_numeric_activity_marks_cash_scope_incomplete():
    pdf = load_fixture("cibc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "Nov 30 Closing Cash Balance $1,000.00",
            "Nov 22 Mystery Event $10.00\nNov 30 Closing Cash Balance $1,000.00",
        )
        for page in pdf.pages
    ]

    result = CIBCParser().parse(pdf)
    statement = result.statements[0]
    cad_cash_scope = next(
        scope
        for scope in statement.snapshot_sets
        if scope.currency == "CAD" and scope.section_type == "cash"
    )

    assert cad_cash_scope.completeness == "unknown"
    assert any("Mystery Event" in row.raw_line for row in statement.quarantine)


def test_cibc_classify_activity_ignores_open_in_equity_issuer_names():
    assert _classify_activity("Bought", "OPEN TEXT CORP 100 45.50 $4,550.00") == "buy"
    assert _classify_activity(
        "Bought",
        "CALL .XYZ DEC 15 2023 100 2 1.500",
    ) == "option_buy_to_close"
    assert _classify_activity(
        "Sold",
        "PUT .ABC JAN 20 2024 50 OPEN CONTRACT 1 2.00",
    ) == "option_sell_to_open"


def test_cibc_corporate_actions_wrapped_names_and_ticker_continuations():
    pdf = load_fixture("cibc/corporate_actions.txt")
    result = CIBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    assert statement.account.account_number == "555-66666"
    assert statement.period_end == "2026-07-31"

    txns = statement.transactions

    # "Shrs in xc" option-contract exchanges: ±qty, blank price/amount cells.
    journals = [row for row in txns if row.txn_type == "journal"]
    assert sorted(row.quantity for row in journals) == [-10.0, 10.0]
    assert all(row.instrument.option_root == "XYZ1" for row in journals)
    assert all(row.net_amount is None for row in journals)
    assert any("SAMPLE DLY SEMICONDUCTOR BR" in row.description for row in journals)
    assert any("SAMPLE DAILY SEMICONDUCTOR" in row.description for row in journals)
    # The digit-bearing corporate-action note lines under the row attach to
    # it: split ratio, and the printed post-event position value.
    out_leg = next(row for row in journals if row.quantity < 0)
    assert "FA 1:10 REV SPLIT & CIL" in out_leg.description
    assert "VALUE $ 2,146.74" in out_leg.description
    in_leg = next(row for row in journals if row.quantity > 0)
    assert "ADJ 1:20 REV SPLIT D:5 SAMPLE" in in_leg.description

    # "Assignment" is CIBC's printed noun form of an assigned option event.
    assigns = [row for row in txns if row.txn_type == "option_assignment"]
    assert len(assigns) == 1
    assert assigns[0].quantity == 2.0
    assert assigns[0].instrument.option_root == "ZYX"
    assert assigns[0].net_amount is None

    # Merger legs print qty, a blank price cell, and a signed cash value.
    mergers = [row for row in txns if row.txn_type == "merger"]
    assert sorted(row.quantity for row in mergers) == [-1500.0, 1500.0]
    assert {row.net_amount for row in mergers} == {4170.0, -4170.0}
    assert all(row.instrument.symbol == "UROY" for row in mergers)
    assert any("SURRENDERED" in row.description for row in mergers)

    buys = [row for row in txns if row.txn_type == "buy"]
    nlr = next(row for row in buys if row.instrument and row.instrument.symbol == "NLR")
    assert nlr.quantity == 100.0
    assert "URANIUM AND NUCLEAR" in nlr.description
    net = next(row for row in buys if row.instrument and row.instrument.symbol == "NET")
    assert net.quantity == 10.0
    sample_buy = next(row for row in buys if "SAMPLE ENERGY" in (row.description or ""))
    assert "COM NEW UNSOLICITED" in sample_buy.description

    # Portfolio rows: a printed (SYM/EXCH) continuation names the holding,
    # and value/par note lines attach too.
    by_symbol = {pos.instrument.symbol: pos for pos in statement.positions}
    assert by_symbol["SEU"].quantity == 1000.0
    assert by_symbol["NET"].quantity == 30.0
    spu = next(
        pos for pos in statement.positions
        if "SAMPLE PHYSICAL URANIUM" in (pos.instrument.name or "")
    )
    assert spu.market_price == 21.5  # the ƒ footnote glyph must not break parsing
    assert "VALUE $0.001 PER SHARE" in spu.instrument.name
    opt = by_symbol["XYZ1"]
    assert opt.instrument.option_root == "XYZ1"  # adjusted roots carry digits

    # The dividend's printed note lines (share count, record/pay dates)
    # attach to the transaction instead of quarantining.
    dividends = [row for row in txns if row.txn_type == "dividend"]
    royal = next(row for row in dividends if "ROYAL SAMPLE" in row.description)
    assert royal.net_amount == 148.20
    for note in ("CASH DIV ON 312 SHS", "REC JUL 02 2026", "PAY JUL 15 2026"):
        assert note in royal.description

    # A cash transfer whose account reference carries a journal suffix
    # (`TRANSFER FROM 555-44444-7`) must not read the suffix as a negative
    # quantity: it is a cash movement, not a position movement.
    cash_xfer = next(
        row for row in txns
        if row.txn_type in {"transfer_in", "transfer_out"}
        and row.net_amount == 2631.60
    )
    assert cash_xfer.quantity is None
    assert cash_xfer.instrument is None
    assert "555-44444-7" in cash_xfer.description

    # An in-kind security transfer carries its source account and printed
    # value as note lines under the row.
    sec_xfer = next(
        row for row in txns
        if "SAMPLE NEVADA CORPORATION" in row.description
    )
    assert sec_xfer.txn_type == "transfer_in"
    assert sec_xfer.quantity == 500.0
    for note in ("TRANSFER FROM 555-44444-7", "VALUE $88,471.95"):
        assert note in sec_xfer.description

    # Cash sections reconcile to the printed closing balances; the CAD-
    # converted presentation total and the note lines are neither recorded
    # as cash nor quarantined.
    assert {c.currency: c.closing_balance for c in statement.cash_balances} == {
        "CAD": 3149.8,
        "USD": 8189.5,
    }
    assert all(
        row.reason != "unrecognized activity row" for row in statement.quarantine
    )
    assert all("FA 1:10" not in row.raw_line for row in statement.quarantine)
    assert all(
        "Total closing" not in row.raw_line for row in statement.quarantine
    )
    # Per-page furniture (period line, previous-statement marker, page footer)
    # is skipped, not quarantined.
    furniture = [
        row for row in statement.quarantine
        if "previous statement" in row.raw_line
        or row.raw_line.startswith("July 1-")
        or "account # 555-66666 page" in row.raw_line
    ]
    assert furniture == []
    # Disclosure/legal footer prose and printer barcodes are skipped too.
    boilerplate = [
        row for row in statement.quarantine
        if "gst/hst" in row.raw_line.lower()
        or "annual fee" in row.raw_line.lower()
        or "conduct of our business" in row.raw_line.lower()
        or "Bay St" in row.raw_line
        or "1-800-" in row.raw_line
        or "HRI-*" in row.raw_line
    ]
    assert boilerplate == []
    scopes = {
        (scope.currency, scope.section_type): scope.completeness
        for scope in statement.snapshot_sets
    }
    assert scopes == {
        ("CAD", "cash"): "complete",
        ("CAD", "positions"): "complete",
        ("USD", "cash"): "complete",
        ("USD", "positions"): "complete",
    }
    assert validate_parse_result(result).is_valid


def test_cibc_rslt_nm_ch_rename_pairs():
    pdf = load_fixture("cibc/name_changes.txt")
    result = CIBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    assert statement.account.account_number == "555-77777"
    assert statement.period_end == "2025-05-30"

    renames = [row for row in statement.transactions if row.txn_type == "name_change"]
    assert len(renames) == 4
    # Each printed row books on its own identity: old name negative, new name
    # positive, blank price/amount cells (a non-cash position delta, no cash
    # movement).
    cad = sorted(row.quantity for row in renames if row.currency == "CAD")
    usd = sorted(row.quantity for row in renames if row.currency == "USD")
    assert cad == [-3500.0, 3500.0]
    assert usd == [-2000.0, 2000.0]
    assert all(row.price is None and row.net_amount is None for row in renames)
    assert all(row.instrument is not None for row in renames)
    surrendered = next(row for row in renames if row.quantity == -3500.0)
    assert "SAMPLE GOLD ROYALTIES LTD" in surrendered.description
    assert "SURRENDERED - NAME CHANGE" in surrendered.description
    resulting = next(row for row in renames if row.quantity == 3500.0)
    assert "SAMPLE ROYALTIES INC" in resulting.description
    assert "RESULT OF NAME CHANGE" in resulting.description

    # The rename rows must not fall back to the quarantine.
    assert all(
        row.reason != "unrecognized activity row" for row in statement.quarantine
    )
    assert validate_parse_result(result).is_valid


def test_cibc_residual_flatten_wire_footer_tax_and_option_wraps():
    pdf = load_fixture("cibc/residual_shapes.txt")
    result = CIBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    assert statement.account.account_number == "555-77777"
    txns = statement.transactions

    # The mutual-fund residual flatten ("Shrs in xc 1000THS <FUND> -2 — —")
    # is a journal movement of the fund its description names: the parser
    # keeps the printed-name identity attempt (a synthetic mutual_fund the
    # staged resolver resolves through the reviewed fund lookup). The
    # printed "1000THS" qualifier states the quantity's unit — thousandths
    # of a fund unit — so -2 records as -0.002, the dust a full redemption
    # leaves behind.
    flatten = next(row for row in txns if row.txn_type == "journal")
    assert flatten.quantity == -0.002
    assert flatten.instrument is not None
    assert flatten.instrument.asset_type == "mutual_fund"
    assert flatten.instrument.resolution_method == "unresolved_printed_identity"
    assert flatten.net_amount is None
    for fragment in ("1000THS SAMPLE DIVIDEND", "INCOME FUND CL F", "FLATTEN RESIDUAL MFD"):
        assert fragment in flatten.description

    # A dividend whose note line prints a reinvest price with a blank cash
    # cell is an in-kind reinvestment, not a cash dividend. The component
    # note block under it (L/T CAP GNS + REC/PAY dates) rides with the row.
    drip = next(row for row in txns if row.txn_type == "reinvest_dividend")
    assert drip.quantity == 34.801
    assert drip.net_amount is None
    assert "REINVESTED DIV @ 15.7635" in drip.description
    for fragment in ("L/T CAP GNS 4000 SHS", "REC JUN 12 2025", "PAY JUL 1 2026"):
        assert fragment in drip.description

    # Year-end return-of-capital tax disclosure (all-dash cells over
    # "RTN OF CAPITAL YEAREND" / "VALUE" lines) and the bare transfer
    # confirmation number are furniture: neither reaches a transaction
    # nor quarantine.
    assert not any(
        "SAMPLE MONTHLY INCOME FUND" in (row.description or "")
        for row in txns
    )
    assert all(
        "VALUE 472.18" not in row.raw_line
        and "111102999888" not in row.raw_line
        for row in statement.quarantine
    )

    # A cash return-of-capital row records as an adjustment with its
    # component note lines merged into the description.
    roc = next(row for row in txns if row.txn_type == "adjustment")
    assert roc.net_amount == 55.00
    for fragment in ("SAMPLE INTEREST RATE HEDGE", "ETF RTN OF CAPTL 100 SHS",
                     "REC JUN 27 2026", "PAY JUL 25 2026"):
        assert fragment in roc.description

    # Squeezed wire-confirmation footer fragments (wire reference, gross
    # amount / transfer fee) are receipt furniture, not quarantined rows.
    assert all("WIRE=" not in row.raw_line for row in statement.quarantine)
    assert all("GA=" not in row.raw_line for row in statement.quarantine)

    # Option assignments carry their underlying-security CUSIP wraps, split
    # or fused, and the stock buy carries the "ASSIGNMENT OF OPTION" note
    # plus the echoed contract description.
    assigns = [row for row in txns if row.txn_type == "option_assignment"]
    assert [(row.quantity, row.instrument.option_root) for row in assigns] == [
        (2.0, "HLC"),
        (35.0, "HLC"),
    ]
    assert all("A/E 9GDQHF6" in row.description for row in assigns)
    buy = next(
        row for row in txns
        if row.txn_type == "buy" and "SAMPLE MINING COMPANY" in (row.description or "")
    )
    assert "ASSIGNMENT OF OPTION" in buy.description
    assert "PUT HLC JUN 18 2026 22" in buy.description
    # The fixed NON-RES TAX WITHHELD label is a cash event with no security
    # identity — recorded without an unresolved-identity marker.
    tax = next(row for row in txns if row.txn_type == "tax_withholding")
    assert tax.net_amount == -22.23
    assert tax.instrument is None
    assert tax.resolution_method is None

    # No activity row was quarantined: the cash scopes stay authoritative.
    assert statement.quarantine == []
    scopes = {
        (scope.currency, scope.section_type): scope.completeness
        for scope in statement.snapshot_sets
    }
    assert scopes == {
        ("CAD", "cash"): "complete",
        ("USD", "cash"): "complete",
    }
    assert validate_parse_result(result).is_valid


def test_cibc_roc_disclosure_and_printer_footer_guards():
    result = CIBCParser().parse(load_fixture("cibc/roc_footer_guards.txt"))
    assert result.errors == []
    statement = result.statements[0]

    # A complete all-dash year-end disclosure is tax/book annotation only.
    assert not any(
        "SAMPLE YEAR END FUND" in (row.description or "")
        for row in statement.transactions
    )
    assert all("VALUE $ 919.37" not in row.raw_line for row in statement.quarantine)

    # A distinct ROC row with a printed amount remains cash activity.
    cash_roc = next(
        row for row in statement.transactions
        if "SAMPLE CASH FUND" in (row.description or "")
    )
    assert cash_roc.txn_type == "adjustment"
    assert cash_roc.net_amount == 55.0

    # A next dated row interrupts an incomplete disclosure. The owner and the
    # orphan VALUE after that dated row remain visible rather than being swept
    # into a cross-row annotation block.
    quarantined = [row.raw_line for row in statement.quarantine]
    assert any("SAMPLE INCOMPLETE FUND" in line for line in quarantined)
    assert any("VALUE 123.45" in line for line in quarantined)

    # Exact printer/protection clusters are furniture. An unrelated numeric
    # line remains quarantined rather than being hidden by a broad digit rule.
    assert all("04013900" not in line and line != "060015" for line in quarantined)
    assert "654321" in quarantined
