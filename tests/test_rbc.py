"""Self-contained tests for the RBC parser."""
import pytest

from ledger.db import sqlite as sqlite_db
from ledger.ingest.identity_resolution import resolve_parse_result
from ledger.ingest.pipeline import _record_source_file, _write_statement
from ledger.parsers.name_resolver import resolve_ticker
from ledger.parsers.rbc import RBCParser
from ledger.parsers.validation import validate_parse_result
from ledger.pdf_text import PdfLine, PdfWord

from .fixture_loader import load_fixture


def test_rbc_compact_treasury_fund_name_requires_the_specific_maturity():
    assert resolve_ticker("RBBFUNDINC | USTREASURY12MONTHBILLETF", currency="USD") == (
        "OBIL", "etf",
    )
    assert resolve_ticker("RBBFUNDINC", currency="USD") != ("OBIL", "etf")
    assert resolve_ticker("RBBFUNDINC | USTREASURY6MONTHBILLETF", currency="USD") != ("OBIL", "etf")


def test_rbc_dual_currency_blocks_form_one_statement_with_complete_scopes():
    result = RBCParser().parse(load_fixture("rbc/monthly_dual_currency.txt"))
    assert result.errors == []
    assert len(result.statements) == 1
    statement = result.statements[0]
    assert statement.account.account_number == "111-22222-3-4"
    assert statement.account.base_currency == "CAD"
    assert statement.period_start == "2026-01-01"
    assert statement.period_end == "2026-01-30"
    assert {
        (scope.currency, scope.section_type, scope.completeness)
        for scope in statement.snapshot_sets
    } == {
        ("CAD", "cash", "complete"),
        ("CAD", "positions", "complete"),
        ("USD", "cash", "complete"),
        ("USD", "positions", "complete"),
    }
    assert validate_parse_result(result).is_valid

    # A legacy DRIP reinvestment prints as its own dated row with the unit
    # count AND the cash debit it moved: it records as a journal leg with
    # both facts, not a quantity-less adjustment.
    drip = next(
        row for row in statement.transactions
        if "DIVREIN" in (row.description or "")
    )
    assert drip.txn_type == "journal"
    assert drip.quantity == 1.0
    assert drip.net_amount == -12.00
    assert drip.instrument is not None
    assert drip.instrument.name == "ALPHACORP"
    assert "REINV@U$12.0000" in drip.description


def test_rbc_spaced_div_rein_keeps_printed_shares_and_cash():
    # The June 2023 Enbridge statement prints "DIV REIN" with a space,
    # followed by 37 shares and a 1,801.86 debit before the 2,083-share sale.
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace("DIVREIN", "DIV REIN") for page in pdf.pages]

    statement = RBCParser().parse(pdf).statements[0]
    drip = next(row for row in statement.transactions if "DIV REIN" in row.description)

    assert drip.txn_type == "journal"
    assert drip.quantity == 1.0
    assert drip.net_amount == -12.00
    assert drip.instrument is not None
    assert drip.instrument.name == "ALPHACORP"


def test_rbc_drip_uses_symbol_printed_with_full_holding_name():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "ALPHA CORP AAA 10 20.000 200.00 $200.00",
            "BMO MID CORPORATE BOND ZCM 10 20.000 200.00 $200.00",
        ).replace(
            "DIVREIN ALPHACORP", "DIV REIN BMO MID CORPORATE BOND",
        )
        for page in pdf.pages
    ]

    statement = RBCParser().parse(pdf).statements[0]
    drip = next(row for row in statement.transactions if "DIV REIN" in row.description)

    assert drip.quantity == 1.0
    assert drip.instrument is not None
    assert drip.instrument.symbol == "ZCM"
    assert drip.instrument.resolution_method == "same_statement_holding"


@pytest.mark.parametrize("holding,expected", [
    ("BMO MID CORPORATE BOND ZCM 10 20.000 200.00 $200.00", True),
    ("BMO SHORT CORPORATE BOND ZCS 10 20.000 200.00 $200.00", False),
    ("BMO MID CORPORATE BOND ZCM 10 20.000 200.00 $200.00\nBMO MID CORPORATE BOND OTHER 5 20.000 100.00 $100.00", False),
])
def test_rbc_purchase_uses_unique_exact_printed_holding(holding, expected):
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [p.replace("ALPHA CORP AAA 10 20.000 200.00 $200.00", holding)
        .replace("JAN. 05 DIVIDEND ALPHA CORP 50.00",
                 "JAN. 05 BOUGHT BMO MID CORPORATE BOND 2 20.000 40.00\nINDEX ETF") for p in pdf.pages]
    result = RBCParser().parse(pdf)
    row = next(t for s in result.statements for t in s.transactions if "BOUGHT BMO" in t.description)
    assert row.quantity == 2 and row.net_amount == -40
    assert (row.instrument.resolution_method == "same_statement_holding") == expected
    if expected:
        assert row.instrument.symbol == "ZCM"


def test_rbc_short_holding_with_trailing_negative_quantity_is_not_a_wrap():
    # September/October 2023 print TESLA INC TSLA 100- after an XBIL row.
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "ALPHA CORP AAA 10 20.000 200.00 $200.00",
            "ALPHA CORP AAA 10 20.000 200.00 $200.00\n"
            "TESLA INC TSLA 100- 250.220 27,522.32- $25,022.00-",
        )
        for page in pdf.pages
    ]

    statement = RBCParser().parse(pdf).statements[0]
    tesla = next(position for position in statement.positions
                 if position.instrument.symbol == "TSLA")

    assert tesla.quantity == -100.0
    assert tesla.book_value == -27522.32
    assert tesla.market_value == -25022.0
    assert "TESLA" not in statement.positions[0].raw_line


def test_rbc_trailer_fee_rebate_is_cash_without_missing_units():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "JAN. 11 EXCHANGE SAMPLE FUND B 0.021-",
        "JAN. 11 EXCHANGE SAMPLE FUND B 9.96\n"
        "(124)\nMUTUAL FUND TRAILER FEE REBATE\nRBF124",
    ) for page in pdf.pages]
    statement = RBCParser().parse(pdf).statements[0]
    rebate = next(t for t in statement.transactions
                  if "TRAILER FEE REBATE" in t.raw_line)
    assert rebate.txn_type == "adjustment"
    assert rebate.net_amount == 9.96
    assert rebate.quantity is None
    assert rebate.position_delta == 0
    assert rebate.instrument is not None and rebate.instrument.symbol == "RBF124"


def test_rbc_compact_month_day_activity_is_not_dropped():
    result = RBCParser().parse(load_fixture("rbc/compact_month_day_activity.txt"))

    assert result.errors == []
    statement = result.statements[0]
    buys = [row for row in statement.transactions if row.txn_type == "buy"]
    assert [(row.trade_date, row.quantity, row.price) for row in buys] == [
        ("2021-08-10", 14000.0, 14.31),
        ("2021-08-20", 3000.0, 15.36),
        ("2021-08-20", 300.0, 31.463),
        ("2021-08-20", 700.0, 31.45),
        ("2021-08-23", 5000.0, 20.0),
        ("2021-08-25", 1000.0, 48.8),
        ("2021-08-25", 600.0, 76.84),
    ]
    deposit = next(row for row in statement.transactions if row.txn_type == "deposit")
    assert deposit.net_amount == 49000.0
    assert len(statement.transactions) == 8
    assert all(row.txn_type != "adjustment" for row in statement.transactions)
    assert statement.cash_balances[0].opening_balance == 425490.05
    assert statement.cash_balances[0].closing_balance == 1642.4


def test_rbc_full_month_name_activity_is_not_dropped():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    # Some statement months print the full month name in activity dates
    # ("JULY 31 DIVIDEND ..."). Those rows must parse, not silently vanish.
    pdf.pages = [
        page.replace(
            "JAN. 05 DIVIDEND ALPHA CORP 50.00",
            "JANUARY 05 DIVIDEND ALPHA CORP 50.00",
        )
        for page in pdf.pages
    ]
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    dividends = [row for row in statement.transactions if row.txn_type == "dividend"]
    assert [(row.trade_date, row.net_amount) for row in dividends] == [
        ("2026-01-05", 50.0),
    ]


def test_rbc_numeric_product_name_keeps_name_until_financial_tail():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [
        page.replace(
            "JAN. 06 INTEREST CASH 5.00",
            """JAN. 20 SOLD ISHARES 20 PLUS YEAR TREASURY 1,500- 90.00 134,890.00
BOND ETF
EXERCISE OF OPTION
AS OF 01/16/26
JAN. 21 BOUGHT ISHARES 20 PLUS YEAR TREASURY 1,500 86.62 129,936.88
BOND ETF
UNSOLICITED""",
        )
        for page in pdf.pages
    ]

    statement = RBCParser().parse(pdf).statements[0]
    rows = [
        row for row in statement.transactions
        if row.instrument is not None and row.instrument.symbol == "TLT"
    ]

    assert [(row.txn_type, row.quantity, row.price, row.net_amount) for row in rows] == [
        ("sell", -1500.0, 90.0, 134890.0),
        ("buy", 1500.0, 86.62, -129936.88),
    ]
    assert all("ISHARES 20 PLUS YEAR TREASURY" in row.raw_line for row in rows)


def test_rbc_holdings_dividend_option_and_cash():
    result = RBCParser().parse(load_fixture("rbc/monthly_dual_currency.txt"))
    statement = result.statements[0]
    cad_positions = [row for row in statement.positions if row.currency == "CAD"]
    assert {row.instrument.asset_type for row in cad_positions} == {
        "equity",
        "mutual_fund",
    }
    dividend = next(
        row
        for row in statement.transactions
        if row.txn_type == "dividend" and row.currency == "CAD"
    )
    assert dividend.net_amount == 50.0
    assert next(cash for cash in statement.cash_balances if cash.currency == "CAD").closing_balance == 1043.0

    option_transactions = [
        row
        for row in statement.transactions
        if row.instrument and row.instrument.asset_type == "option"
    ]
    assert option_transactions
    option = option_transactions[0].instrument
    assert option.option_expiry == "2026-02-20"
    assert option.option_strike == 35.0
    assert option.option_type == "CALL"
    exercise = next(
        row for row in option_transactions if row.txn_type == "option_exercise"
    )
    assert exercise.instrument is not None
    assert exercise.instrument.symbol == "TRP"
    assert exercise.quantity == -20
    assert all(row.source_span for row in statement.transactions)


def test_rbc_reinvested_fund_dividend_is_units_not_cash(tmp_path):
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages[0] = pdf.pages[0].replace(
        "SYNTHETIC FUND SYNF 100 10.000 1,000.00 $1,000.00",
        "SYNTHETIC FUND RBF123 100 10.000 1,000.00 $1,000.00",
    ).replace(
        "JAN. 05 DIVIDEND ALPHA CORP 50.00",
        """JAN. 05 DIVIDEND SYNTHETIC FUND 2.500
SR F (123)
REINVEST @ $10.0000""",
    )

    result = RBCParser().parse(pdf)
    row = next(
        transaction
        for transaction in result.statements[0].transactions
        if transaction.txn_type == "reinvest_dividend"
    )

    assert row.instrument is not None
    assert row.instrument.symbol == "RBF123"
    assert row.quantity == 2.5
    assert row.price == 10.0
    assert row.net_amount == 0.0
    assert row.cash_delta == 0.0
    assert len(row.raw_line.splitlines()) == 3

    db_path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(db_path)
    with sqlite_db.session(db_path) as conn:
        resolve_parse_result(conn, institution_code="RBC_DI", result=result)
    assert row.instrument is not None
    assert row.instrument.symbol == "RBF123"
    assert row.resolution_method == "printed_fund_code"


def test_rbc_annual_performance_report():
    result = RBCParser().parse(load_fixture("rbc/2022_annual_report.txt"))
    assert result.errors == []
    assert len(result.statements) == 1
    statement = result.statements[0]
    assert statement.statement_type == "annual"
    assert statement.period_start == "2022-01-01"
    assert statement.period_end == "2022-12-31"
    rows = {row.currency: row for row in statement.annual_performance}
    assert rows["CAD"].ending_market_value == 103000.0
    assert rows["CAD"].money_weighted_1y == -2.0
    assert rows["USD"].since_date == "2022-03-28"
    assert rows["USD"].ending_market_value == 15900.0
    assert rows["USD"].money_weighted_since == -20.0


def test_rbc_layout_columns_control_cash_signs():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")

    def word(text: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=text, x0=x0, top=10, x1=x1, bottom=20)

    header = PdfLine(
        page_number=1,
        line_number=1,
        text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
        words=(
            word("RATE", 390, 420),
            word("DEBIT", 470, 495),
            word("CREDIT", 540, 570),
        ),
    )
    interest = PdfLine(
        page_number=1,
        line_number=2,
        text="JAN. 06 INTEREST CASH 5.00",
        words=(
            word("JAN.", 35, 55),
            word("06", 60, 70),
            word("INTEREST", 75, 115),
            word("CASH", 130, 155),
            word("5.00", 475, 495),
        ),
    )
    pdf.page_lines = [[header, interest], []]

    result = RBCParser().parse(pdf)
    row = next(
        transaction
        for transaction in result.statements[0].transactions
        if transaction.description == "INTEREST CASH 5.00"
    )

    assert row.txn_type == "interest_expense"
    assert row.net_amount == -5.0


def test_rbc_layout_nets_withholding_debit_against_dividend_credit():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")

    def word(text: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=text, x0=x0, top=10, x1=x1, bottom=20)

    line_text = "JAN. 06 DIVIDEND BCE INC 0.2944 176.64 1,177.60"
    pdf.page_lines = [[
        PdfLine(
            page_number=1,
            line_number=1,
            text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
            words=(
                word("RATE", 390, 420),
                word("DEBIT", 470, 495),
                word("CREDIT", 540, 570),
            ),
        ),
        PdfLine(
            page_number=1,
            line_number=2,
            text=line_text,
            words=(
                word("0.2944", 390, 425),
                word("176.64", 475, 510),
                word("1,177.60", 545, 590),
            ),
        ),
    ], []]
    pdf.pages = [
        page.replace("JAN. 06 INTEREST CASH 5.00", line_text)
        for page in pdf.pages
    ]

    result = RBCParser().parse(pdf)
    row = next(
        transaction
        for transaction in result.statements[0].transactions
        if transaction.description == "DIVIDEND BCE INC 0.2944 176.64 1,177.60"
    )

    assert row.net_amount == 1000.96


def test_rbc_reviewed_backdated_tax_reversal_is_statement_period_cash():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    line_text = "DEC. 31 NONRES TX GLADSTONE LAND CORPORATION 77.75"
    pdf.pages = [
        page.replace(
            "JAN. 06 INTEREST CASH 5.00",
            f"{line_text}\nCOM\nAS OF 12/31/25 REV QI TAX",
        )
        for page in pdf.pages
    ]

    def word(text: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=text, x0=x0, top=10, x1=x1, bottom=20)

    pdf.page_lines = [[
        PdfLine(
            page_number=1,
            line_number=1,
            text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
            words=(word("RATE", 390, 420), word("DEBIT", 470, 495), word("CREDIT", 540, 570)),
        ),
        PdfLine(
            page_number=1,
            line_number=2,
            text=line_text,
            words=(word("77.75", 545, 575),),
        ),
    ], []]

    result = RBCParser().parse(pdf)
    statement = result.statements[0]
    reversal = next(row for row in statement.transactions if "REV QI TAX" in row.raw_line)
    assert reversal.trade_date == "2025-12-31"
    assert reversal.net_amount == 77.75
    assert reversal.cash_effective_date is None
    assert reversal.cash_effective_precision == "statement_period"
    assert validate_parse_result(result).is_valid


def test_rbc_backdated_drip_price_correction_keeps_both_printed_effects():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    credit = "AUG.31 DIVREIN ALPHACORP 3- 22.70"
    debit = "AUG.31 DIVREIN ALPHACORP 2 19.73"
    pdf.pages = [page.replace("Statement 2026", "Statement 2025")
                 .replace("JAN.", "SEPT").replace("Jan.", "Sept.")
                 .replace("DEC.", "AUG.").replace("Dec.", "Aug.").replace(
        "Opening Balance (Aug. 31) $1,000.00",
        "Opening Balance (Aug. 31) $1,000.00\n"
        f"{debit}\nCORRECTDRIPPRICE\n{credit}\nINCORRECTDRIPPRICE",
    ) for page in pdf.pages]

    def word(value: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=value, x0=x0, top=10, x1=x1, bottom=20)

    pdf.page_lines = [[
        PdfLine(page_number=1, line_number=1,
                text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
                words=(word("DEBIT", 470, 495), word("CREDIT", 540, 570))),
        PdfLine(page_number=1, line_number=2, text=debit,
                words=(word("19.73", 475, 510),)),
        PdfLine(page_number=1, line_number=3, text=credit,
                words=(word("22.70", 545, 580),)),
    ], []]
    result = RBCParser().parse(pdf)
    assert result.statements[0].period_start == "2025-09-01"
    corrected = [t for t in result.statements[0].transactions
                 if "DRIPPRICE" in t.raw_line]
    assert {t.trade_date for t in corrected} == {"2025-08-31"}
    assert sorted((t.quantity, t.net_amount) for t in corrected) == [
        (-3, 22.70), (2, -19.73),
    ]
    assert all(t.cash_effective_precision == "statement_period" for t in corrected)
    assert all("DRIPPRICE" not in q.raw_line for q in result.statements[0].quarantine)


def test_rbc_dividend_uses_specific_wrapped_fund_name_after_rate():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "JAN. 06 INTEREST CASH 5.00",
        "JAN. 06 DIVIDEND ISHARES INC 1.32712 199.06 NRT 1,327.13\n"
        "ISHARES MSCI MEXICO ETF\nCASH DIV ON 1000 SHS",
    ) for page in pdf.pages]
    statement = RBCParser().parse(pdf).statements[0]
    row = next(t for t in statement.transactions if "MSCI MEXICO" in t.description)
    assert row.instrument is not None and row.instrument.symbol == "EWW"


def test_rbc_notional_distribution_book_cost_adjustment_is_cash_free():
    pdf = load_fixture("rbc/transfer_and_roc.txt")
    pdf.pages = [page.replace(
        "DEC. 31 RTC SAMPLE BOND ETF\nINDEX ETF CAD UNITS\n"
        "2024 RETURN OF CAPITAL\nADJUSTMENT TO BOOK COST\n$479.22",
        "DEC. 31 ADJUST SAMPLE BOND ETF\nINDEX ETF CAD UNITS\n"
        "2024 NOTIONAL DISTRIBUTION\nADJUSTMENT TO BOOK COST\n$383.46-\n"
        "MAY 13 ADJUST SAMPLE BOND ETF\nINDEX ETF CAD UNITS\n"
        "CXL NOTIONAL DISTRIBUTION\nADJUSTMENT TO BOOK COST\n$383.46\n"
        "MAY 13 ADJUST SAMPLE BOND ETF\nINDEX ETF CAD UNITS\n"
        "2024 NOTIONAL DISTRIBUTION\nADJUSTMENT TO BOOK COST\n$17.83",
    ) for page in pdf.pages]
    statement = RBCParser().parse(pdf).statements[0]
    rows = [t for t in statement.transactions if t.txn_type == "adjustment"]
    assert [(t.trade_date, t.net_amount, t.cash_delta) for t in rows] == [
        ("2024-12-31", -383.46, 0.0),
        ("2025-05-13", 383.46, 0.0),
        ("2025-05-13", 17.83, 0.0),
    ]
    assert not any("ADJUST" in q.raw_line for q in statement.quarantine)


def test_rbc_layout_keeps_in_kind_transfer_out_of_cash():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")

    def word(text: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=text, x0=x0, top=10, x1=x1, bottom=20)

    line_text = "JAN. 06 TRANSFER NUTRIEN LTD 3,000-"
    pdf.page_lines = [[
        PdfLine(
            page_number=1,
            line_number=1,
            text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
            words=(
                word("RATE", 390, 420),
                word("DEBIT", 470, 495),
                word("CREDIT", 540, 570),
            ),
        ),
        PdfLine(
            page_number=1,
            line_number=2,
            text=line_text,
            words=(word("3,000-", 330, 375),),
        ),
    ], []]
    pdf.pages = [
        page.replace("JAN. 06 INTEREST CASH 5.00", line_text)
        for page in pdf.pages
    ]

    result = RBCParser().parse(pdf)
    row = next(
        transaction
        for transaction in result.statements[0].transactions
        if transaction.description == "TRANSFER NUTRIEN LTD 3,000-"
    )

    assert row.txn_type == "transfer_out"
    assert row.quantity == -3000.0
    assert row.net_amount == 0.0
    assert row.cash_delta == 0.0
    assert row.instrument is not None
    assert row.instrument.symbol == "NTR"


def test_rbc_layout_parses_nominal_cost_buy_without_unit_price():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")

    def word(text: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=text, x0=x0, top=10, x1=x1, bottom=20)

    line_text = "JAN. 06 BOUGHT SOUTH BOW CORP 400 0.01"
    pdf.page_lines = [[
        PdfLine(
            page_number=1,
            line_number=1,
            text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
            words=(
                word("RATE", 390, 420),
                word("DEBIT", 470, 495),
                word("CREDIT", 540, 570),
            ),
        ),
        PdfLine(
            page_number=1,
            line_number=2,
            text=line_text,
            words=(word("400", 330, 360), word("0.01", 475, 495)),
        ),
    ], []]
    pdf.pages = [
        page.replace("JAN. 06 INTEREST CASH 5.00", line_text)
        for page in pdf.pages
    ]

    result = RBCParser().parse(pdf)
    row = next(
        transaction
        for transaction in result.statements[0].transactions
        if transaction.description == "BOUGHT SOUTH BOW CORP 400 0.01"
    )

    assert row.txn_type == "buy"
    assert row.quantity == 400.0
    assert row.price is None
    assert row.net_amount == -0.01


def test_rbc_layout_parses_transfer_reference_and_unlabelled_cash():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")

    def word(text: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=text, x0=x0, top=10, x1=x1, bottom=20)

    transfer_text = "JAN. 06 TRFIN146 ACCOUNT TRANSFER 50,000.00"
    adjustment_text = "JAN. 07 MACKENZIE US TIPS INDEX 0.205 1,189.99"
    pdf.page_lines = [[
        PdfLine(
            page_number=1,
            line_number=1,
            text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
            words=(
                word("RATE", 390, 420),
                word("DEBIT", 470, 495),
                word("CREDIT", 540, 570),
            ),
        ),
        PdfLine(
            page_number=1,
            line_number=2,
            text=transfer_text,
            words=(word("50,000.00", 540, 590),),
        ),
        PdfLine(
            page_number=1,
            line_number=3,
            text=adjustment_text,
            words=(word("0.205", 390, 425), word("1,189.99", 540, 590)),
        ),
    ], []]
    pdf.pages = [
        page.replace(
            "JAN. 06 INTEREST CASH 5.00",
            transfer_text + "\n" + adjustment_text,
        )
        for page in pdf.pages
    ]

    result = RBCParser().parse(pdf)
    transfer = next(
        row for row in result.statements[0].transactions
        if row.raw_line == transfer_text
    )
    adjustment = next(
        row for row in result.statements[0].transactions
        if row.raw_line == adjustment_text
    )

    assert transfer.txn_type == "transfer_in"
    assert transfer.net_amount == 50_000.0
    assert adjustment.txn_type == "adjustment"
    assert adjustment.net_amount == 1189.99


def test_rbc_asset_review_skips_page_furniture():
    result = RBCParser().parse(load_fixture("rbc/monthly_dual_currency.txt"))
    assert result.errors == []
    statement = result.statements[0]
    # Statement-year and account-number/page lines inside Asset Review are
    # page furniture: never quarantined, never row data.
    assert all(
        "Dollar Statement" not in row.raw_line
        and "Your Account Number" not in row.raw_line
        for row in statement.quarantine
    )
    # The holdings printed around the furniture still parse.
    assert {pos.instrument.symbol for pos in statement.positions} >= {
        "AAA", "SYNF", "BBB",
    }


def test_rbc_asset_review_ignores_order_execution_only_header():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    # On multi-page holdings the repeated "Order Execution Only <MMM. DD>"
    # page header lands inside Asset Review; its date makes it a numeric
    # candidate, but it is page furniture, never a holding row.
    pdf.pages = [
        page.replace(
            "Mutual Funds\n",
            "Order Execution Only APR. 30\nMutual Funds\n",
        )
        for page in pdf.pages
    ]
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    assert all(
        "Order Execution Only" not in row.raw_line
        for row in statement.quarantine
    )
    assert {pos.instrument.symbol for pos in statement.positions} >= {
        "AAA", "SYNF", "BBB",
    }


def test_rbc_holding_line_ignores_footnote_marker():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    # RBC prints footnote markers between the value columns (e.g. "#" marks a
    # book cost obtained from a non-RBC source); the row must still parse as
    # a holding and the printed line is preserved verbatim.
    pdf.pages = [
        page.replace(
            "ALPHA CORP AAA 10 20.000 200.00 $200.00",
            "ALPHA CORP AAA 10 20.000 200.00 # $200.00",
        )
        for page in pdf.pages
    ]
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    alpha = next(
        pos for pos in statement.positions if pos.instrument.symbol == "AAA"
    )
    assert (alpha.book_value, alpha.market_value) == (200.0, 200.0)
    assert "ALPHA CORP" not in " ".join(
        row.raw_line or "" for row in statement.quarantine
    )
    assert alpha.raw_line.endswith("# $200.00")


def test_rbc_other_section_holds_securities_beside_options():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    # RBC prints miscellaneous securities (e.g. BHP depositary shares) in
    # the standard holding-row shape under "Other", next to option
    # contracts; the section is not options-only.
    pdf.pages = [
        page.replace(
            "Other\nCALL .BBB",
            "Other\nBHP GROUP LIMITED BHP 5 30.000 150.00 $150.00\nCALL .BBB",
        )
        for page in pdf.pages
    ]
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    bhp = next(
        pos for pos in statement.positions
        if pos.instrument and pos.instrument.symbol == "BHP"
    )
    assert bhp.instrument.asset_type == "equity"
    assert (bhp.quantity, bhp.market_value) == (5.0, 150.0)
    # The option printed in the same section still parses as an option.
    call = next(
        pos for pos in statement.positions
        if pos.instrument and pos.instrument.asset_type == "option"
    )
    assert call.instrument.option_root == "BBB"
    assert all("BHP" not in (row.raw_line or "") for row in statement.quarantine)


def test_rbc_merger_and_exchange_legs_print_in_kind_quantities():
    result = RBCParser().parse(load_fixture("rbc/monthly_dual_currency.txt"))
    statement = result.statements[0]

    mergers = [row for row in statement.transactions if row.txn_type == "merger"]
    assert sorted(row.quantity for row in mergers) == [-1000.0, 1583.0]
    assert all(row.net_amount is None for row in mergers)
    assert all(row.cash_delta == 0.0 for row in mergers)
    # The printed verb is stripped from the security identity.
    assert all(
        not (row.instrument and row.instrument.name or "").startswith("MGR")
        for row in mergers
    )
    # The surrendered leg identifies its fund by the printed broker code.
    out_leg = next(row for row in mergers if row.quantity < 0)
    assert out_leg.instrument.symbol == "RBF123"
    assert out_leg.instrument.asset_type == "mutual_fund"
    assert out_leg.instrument.resolution_method == "printed_fund_code"

    exchanges = [
        row for row in statement.transactions
        if row.txn_type == "journal" and "DIVREIN" not in (row.description or "")
    ]
    assert len(exchanges) == 1
    # Text-only fixtures carry no debit/credit columns, so the in-kind journal
    # quantity arrives via layout effects in production; the verb itself and
    # the printed value still parse here through the amount fallback.
    assert exchanges[0].net_amount == -0.021


def test_rbc_asset_review_without_activity_still_owns_positions():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    # A month with no CAD trades prints no Account Activity for the currency;
    # the Asset Review block must still declare the CAD positions scope.
    pdf.pages = [
        page.replace(
            "Account Activity\nOpening Balance (Dec. 31) $1,000.00\n"
            "JAN. 05 DIVIDEND ALPHA CORP 50.00",
            "",
        ).replace(
            "Account Activity\nJAN. 06 INTEREST CASH 5.00\n"
            "Closing Balance (Jan. 30) $1,055.00",
            "",
        )
        for page in pdf.pages
    ]
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    scopes = {
        (scope.currency, scope.section_type): scope.completeness
        for scope in statement.snapshot_sets
    }
    assert scopes[("CAD", "positions")] == "complete"
    assert {pos.instrument.symbol for pos in statement.positions} >= {"AAA", "SYNF"}


def _pages_with(pdf, old, new):
    pdf.pages = [page.replace(old, new) for page in pdf.pages]
    return pdf


def test_rbc_wrapped_share_class_attaches_to_holding_row():
    # RBC wraps the share-class / security-type text under the holding row
    # and restates the quantity (live shapes: "COM NEW 1,500", bare "2,000").
    # The text belongs to the holding row; the restated number is duplicate
    # evidence kept in raw_line, never a second position.
    pdf = _pages_with(
        load_fixture("rbc/monthly_dual_currency.txt"),
        "ALPHA CORP AAA 10 20.000 200.00 $200.00",
        "ALPHA CORP AAA 10 20.000 200.00 $200.00\nCOM NEW 10\n10",
    )
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    aaa = next(pos for pos in statement.positions if pos.instrument.symbol == "AAA")
    assert aaa.security_description == "COM NEW"
    assert aaa.quantity == 10.0
    assert (aaa.raw_line or "").splitlines() == [
        "ALPHA CORP AAA 10 20.000 200.00 $200.00",
        "COM NEW 10",
        "10",
    ]
    assert [pos.instrument.symbol for pos in statement.positions].count("AAA") == 1
    assert not [row for row in statement.quarantine if "asset-review" in row.reason]


def test_rbc_wrapped_quantity_mismatch_quarantines():
    # A restated number that disagrees with the holding row is real evidence
    # of a misread and must quarantine, never be dropped or attached.
    pdf = _pages_with(
        load_fixture("rbc/monthly_dual_currency.txt"),
        "ALPHA CORP AAA 10 20.000 200.00 $200.00",
        "ALPHA CORP AAA 10 20.000 200.00 $200.00\nCOM 9",
    )
    result = RBCParser().parse(pdf)
    statement = result.statements[0]
    aaa = next(pos for pos in statement.positions if pos.instrument.symbol == "AAA")
    assert aaa.security_description is None
    mismatches = [
        row for row in statement.quarantine
        if row.reason == "continuation quantity does not match the holding row"
    ]
    assert [(row.raw_line, row.reason) for row in mismatches] == [
        ("COM 9", "continuation quantity does not match the holding row"),
    ]


def test_rbc_other_section_wraps_cover_depositary_and_option_underlying():
    # BHP-style depositary shares wrap over two printed lines; option rows
    # carry the underlying issuer name on the next line. Both texts attach to
    # their holding row as security descriptions.
    pdf = _pages_with(
        load_fixture("rbc/monthly_dual_currency.txt"),
        "Other\nCALL .BBB 02/20/26 35 1 2.000 100.00 200.00",
        "Other\n"
        "BHP GROUP LIMITED BHP 5 30.000 150.00 $150.00\n"
        "AMERICAN DEPOSITARY SHARES ON 5\n"
        "ECH RPSNTNG TWO ORD SHS\n"
        "CALL .BBB 02/20/26 35 1 2.000 100.00 200.00\n"
        "MOSAIC COMPANY (THE)",
    )
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    bhp = next(pos for pos in statement.positions if pos.instrument.symbol == "BHP")
    assert bhp.security_description == (
        "AMERICAN DEPOSITARY SHARES ON ECH RPSNTNG TWO ORD SHS"
    )
    assert bhp.quantity == 5.0
    call = next(
        pos for pos in statement.positions if pos.instrument.asset_type == "option"
    )
    assert call.security_description == "MOSAIC COMPANY (THE)"
    assert all("AMERICAN" not in (row.raw_line or "") for row in statement.quarantine)


def test_rbc_page_break_furniture_inside_a_wrap_is_skipped():
    # A wrap that crosses a page break prints the continuation marker and the
    # footnotes block before the wrapped text; furniture is neither attached
    # to the open holding nor quarantined.
    pdf = _pages_with(
        load_fixture("rbc/monthly_dual_currency.txt"),
        "ALPHA CORP AAA 10 20.000 200.00 $200.00",
        "ALPHA CORP AAA 10 20.000 200.00 $200.00\n"
        "-CONTINUEDONNEXTPAGE- FOOTNOTES *- Indicates fully paid\n"
        "COM 10",
    )
    result = RBCParser().parse(pdf)
    statement = result.statements[0]
    aaa = next(pos for pos in statement.positions if pos.instrument.symbol == "AAA")
    assert aaa.security_description == "COM"
    assert not [row for row in statement.quarantine if "asset-review" in row.reason]


def test_rbc_legacy_squeezed_option_rows_and_furniture():
    # 2021-2022 statements lose spaces in text extraction: option verbs print
    # squeezed to their root ("CALLSHOP", "CALL.NTR") and the FX-rate and
    # section-total furniture prints without any spaces. The options still
    # parse; the furniture is skipped, not quarantined.
    pdf = _pages_with(
        load_fixture("rbc/monthly_dual_currency.txt"),
        "Other\nCALL .BBB 02/20/26 35 1 2.000 100.00 200.00",
        "Other\n"
        "(Exchangerate1USD=1.24705CADasofJULY30,2021)\n"
        "CALL.NTR 04/14/22 120 3- 10.450 4,501.30- $3,135.00-\n"
        "CALLSHOP 01/20/23 700 1 138.000 14,661.20 $13,800.00\n"
        "CALLSHOP 01/20/23 70 10 0.600 920.00 ² $600.00\n"
        "TotalValueofOther 4,501.30- $3,135.00-\n"
        "TotalValueofAllSecurities 6,872.44 $5,800.00\n"
        "CALL .BBB 02/20/26 35 1 2.000 100.00 200.00",
    )
    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    assert statement.quarantine == []
    options = {
        (pos.instrument.option_root, pos.instrument.option_strike): pos
        for pos in statement.positions if pos.instrument.asset_type == "option"
    }
    ntr = options[("NTR", 120.0)]
    assert ntr.quantity == -3.0
    assert ntr.book_value == -4501.30
    shop700 = options[("SHOP", 700.0)]
    assert (shop700.quantity, shop700.market_value) == (1.0, 13800.0)
    shop70 = options[("SHOP", 70.0)]
    assert (shop70.quantity, shop70.market_value) == (10.0, 600.0)


def test_rbc_squeezed_option_activity_retains_contract_identity():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "JAN. 06 BOUGHT CALL .BBB 02/20/26 35 1 2.000 200.00",
        "JAN. 06 BOUGHT CALLSHOP 01/20/27 700 1 146.50 14,661.20\n"
        "SHOPIFYINC\nOPENCONTRACT\n"
        "JAN. 07 SOLD CALL.NTR 04/14/26 120 3- 15.05 4,501.30\n"
        "NUTRIENLTD\nOPENCONTRACT",
    ) for page in pdf.pages]
    result = RBCParser().parse(pdf)
    rows = [t for t in result.statements[0].transactions
            if t.instrument is not None and t.instrument.asset_type == "option"
            and t.trade_date in {"2026-01-06", "2026-01-07"}]
    assert [(t.txn_type, t.instrument.option_root, t.instrument.option_expiry,
             t.instrument.option_strike, t.quantity) for t in rows] == [
        ("option_buy_to_open", "SHOP", "2027-01-20", 700.0, 1.0),
        ("option_sell_to_open", "NTR", "2026-04-14", 120.0, -3.0),
    ]


def test_rbc_printed_stock_split_is_noncash_position_movement():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "ALPHA CORP AAA 10 20.000 200.00 $200.00",
        "SAMPLECOMPANY SMP 1,000 20.000 200.00 $200.00",
    ).replace(
        "JAN. 06 INTEREST CASH 5.00",
        "JAN. 06 DISTRIB. SAMPLECOMPANY 900\n"
        "STKSPLITON 100SHS",
    ) for page in pdf.pages]
    statement = RBCParser().parse(pdf).statements[0]
    split = next(t for t in statement.transactions if "STKSPLITON" in t.raw_line)
    assert split.txn_type == "journal"
    assert split.instrument is not None and split.instrument.symbol == "SMP"
    assert split.quantity == 900
    assert split.net_amount == 0 and split.cash_delta == 0


def test_rbc_spaced_split_note_with_multiword_issuer():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "ALPHA CORP AAA 10 20.000 200.00 $200.00",
        "CANADIAN NATURAL RESOURCES CNQ 1,400 35.600 49,812.57 $49,840.00",
    ).replace(
        "JAN. 06 INTEREST CASH 5.00",
        "JAN. 06 DISTRIB. CANADIAN NATURAL RESOURCES 700\n"
        "LTD\nSTK SPLIT ON 700 SHS",
    ) for page in pdf.pages]
    statement = RBCParser().parse(pdf).statements[0]
    split = next(t for t in statement.transactions if "STK SPLIT ON" in t.raw_line)
    assert split.txn_type == "journal"
    assert split.instrument is not None and split.instrument.symbol == "CNQ"
    assert split.quantity == 700
    assert split.net_amount == 0 and split.cash_delta == 0


def test_rbc_currency_side_option_transfer_retains_printed_contract():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "JAN. 06 INTEREST CASH 5.00",
        "JAN. 06 TRANSFER CALL .BCE 09/20/26 54 40\n"
        "BCE INC NEW\nMOVE FROM USD SIDE OF ACCOUNT\n"
        "JAN. 06 INTEREST CASH 5.00",
    ).replace(
        "JAN. 06 BOUGHT CALL .BBB 02/20/26 35 1 2.000 200.00",
        "JAN. 06 TRANSFER CALL .BCE 09/20/26 54 40-\n"
        "BCE INC NEW\nMOVE TO CDN SIDE OF ACCOUNT\n"
        "JAN. 06 BOUGHT CALL .BBB 02/20/26 35 1 2.000 200.00",
    ) for page in pdf.pages]
    statement = RBCParser().parse(pdf).statements[0]
    transfers = [t for t in statement.transactions if "CALL .BCE" in t.raw_line]
    assert sorted((t.currency, t.txn_type, t.quantity) for t in transfers) == [
        ("CAD", "transfer_in", 40), ("USD", "transfer_out", -40),
    ]
    assert all(t.instrument is not None and t.instrument.option_root == "BCE"
               and t.instrument.option_strike == 54 and t.instrument.option_type == "CALL"
               and t.instrument.option_expiry == "2026-09-20"
               and t.net_amount == 0 for t in transfers)


def test_rbc_adjusted_option_exchange_keeps_two_printed_contracts():
    # October 2024 prints TRP-out and TRP1-in, then holds TRP1. The
    # replacement glyph between book cost and market value is a PDF marker.
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "Account Activity\nOpening Balance (Dec. 31) $1,000.00",
        "Other\nCALL .TRP1 09/19/26 65 20 3.850 0.00 � $7,700.00\n"
        "TC ENERGY CORPORATION\nAccount Activity\n"
        "Opening Balance (Dec. 31) $1,000.00",
    ).replace(
        "JAN. 05 DIVIDEND ALPHA CORP 50.00",
        "JAN. 02 EXCHANGE CALL .TRP 09/19/26 65 20-\n"
        "TC ENERGY CORP\nADJ FOR NAME CHANGE\n"
        "JAN. 02 EXCHANGE CALL .TRP1 09/19/26 65 20\n"
        "TC ENERGY CORPORATION\nADJ FOR NAME CHANGE\n"
        "JAN. 05 DIVIDEND ALPHA CORP 50.00",
    ) for page in pdf.pages]

    statement = RBCParser().parse(pdf).statements[0]
    adjusted = [p for p in statement.positions
                if p.instrument.option_root == "TRP1"]
    exchanges = [t for t in statement.transactions
                 if t.raw_line.startswith("JAN. 02 EXCHANGE CALL .TRP")]

    assert len(adjusted) == 1
    assert adjusted[0].quantity == 20
    assert adjusted[0].market_value == 7700
    assert [(t.txn_type, t.quantity, t.instrument.option_root)
            for t in exchanges] == [
                ("journal", -20, "TRP"), ("journal", 20, "TRP1"),
            ]
    assert all(t.cash_delta == 0 and t.net_amount == 0 for t in exchanges)
    assert all(t.instrument.option_expiry == "2026-09-19"
               and t.instrument.option_strike == 65
               for t in exchanges)


def test_rbc_printed_name_change_keeps_both_sides_and_numeric_product_name():
    pdf = load_fixture("rbc/monthly_dual_currency.txt")
    pdf.pages = [page.replace(
        "JAN. 06 INTEREST CASH 5.00",
        "JAN. 06 NAME CHG GLOBAL X HIGH INT SVGS ETF 10,000\n"
        "CL A UNIT\nRESULT OF NAME CHANGE\n"
        "JAN. 06 NAME CHG HORIZONS HIGH INT SVGS ETF 10,000-\n"
        "UNIT CL A\nTO GLOBAL X HIGH INT SVGS ETF\n"
        "JAN. 06 INTEREST CASH 5.00",
    ).replace(
        "JAN. 06 BOUGHT CALL .BBB 02/20/26 35 1 2.000 200.00",
        "JAN. 06 NAME CHG GLOBAL X 0-3 MONTH U S 400\n"
        "T BILL ETF CL A UNITS USD\nRESULT OF NAME CHANGE\n"
        "JAN. 06 NAME CHG HORIZONS 0-3 MONTH U S T 400-\n"
        "BILL ETF CL A UNITS USD\nTO GLOBAL X 0-3 MONTH U S\n"
        "JAN. 06 BOUGHT CALL .BBB 02/20/26 35 1 2.000 200.00",
    ) for page in pdf.pages]
    statement = RBCParser().parse(pdf).statements[0]
    rows = [row for row in statement.transactions if row.txn_type == "name_change"]
    assert sorted((row.currency, row.quantity, row.instrument.symbol)
                  for row in rows if row.instrument is not None) == [
        ("CAD", -10000, "CASH"), ("CAD", 10000, "CASH"),
        ("USD", -400, "UBIL.U"), ("USD", 400, "UBIL.U"),
    ]
    assert all(row.net_amount in {None, 0} and row.cash_delta == 0 for row in rows)
    assert not any("NAME CHG" in item.raw_line for item in statement.quarantine)


def test_rbc_security_description_persists_to_position_snapshots(tmp_path):
    pdf_text = load_fixture("rbc/monthly_dual_currency.txt")
    pdf = _pages_with(
        load_fixture("rbc/monthly_dual_currency.txt"),
        "ALPHA CORP AAA 10 20.000 200.00 $200.00",
        "ALPHA CORP AAA 10 20.000 200.00 $200.00\nCOM NEW 10",
    )
    result = RBCParser().parse(pdf)
    db_path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(db_path)
    with sqlite_db.session(db_path) as conn:
        source_file_id = _record_source_file(
            conn,
            pdf_text,
            parser_name="rbc",
            parser_version="2.8.0",
            parse_status="ok",
        )
        for statement in result.statements:
            _write_statement(
                conn,
                source_file_id=source_file_id,
                institution_code="RBC_DI",
                stmt=statement,
            )
        rows = conn.execute(
            "SELECT security_description FROM position_snapshots WHERE quantity = 10"
        ).fetchall()
    assert [tuple(row) for row in rows] == [("COM NEW",)]


def test_rbc_no_activity_cash_and_segregated_subset_are_reported_evidence():
    result = RBCParser().parse(load_fixture("rbc/no_activity_cash.txt"))
    statement = result.statements[0]
    assert not statement.quarantine
    assert statement.cash_balances[0].opening_balance == 120
    assert statement.cash_balances[0].closing_balance == 120
    assert statement.positions[0].quantity == 10
    assert statement.positions[0].security_description == "CLASS A"
    assert "CLASS A 8" in statement.positions[0].raw_line
    assert statement.positions[1].security_description == "SAMPLE TRUST SERIES 1"
    assert all(s.completeness == "complete" for s in statement.snapshot_sets)


def test_rbc_explicit_unpriced_option_retains_quantity_and_unknown_value():
    pdf = _pages_with(load_fixture("rbc/no_activity_cash.txt"),
                      "CALL .BBB 06/19/26 35 1 2.000 100.00 200.00",
                      "CALL .BBB 06/19/26 35 1 UNPRICED 100.00")
    statement = RBCParser().parse(pdf).statements[0]
    option = statement.positions[-1]
    assert option.quantity == 1 and option.book_value == 100
    assert option.market_price is None and option.market_value is None
    assert not statement.quarantine


def test_rbc_roc_book_cost_and_transfer_identity_from_holding():
    pdf = load_fixture("rbc/transfer_and_roc.txt")

    # Geometry: the TRFIN row's 10 prints in the quantity column (left of
    # the cash columns), so the row is an in-kind security transfer.
    def word(text: str, x0: float, x1: float) -> PdfWord:
        return PdfWord(text=text, x0=x0, top=10, x1=x1, bottom=20)

    header = PdfLine(
        page_number=1,
        line_number=1,
        text="DATE ACTIVITY DESCRIPTION QUANTITY RATE DEBIT CREDIT",
        words=(
            word("RATE", 390, 420),
            word("DEBIT", 470, 495),
            word("CREDIT", 540, 570),
        ),
    )
    trfin = PdfLine(
        page_number=1,
        line_number=2,
        text="MAY 28 TRFIN146 SAMPLE GOLD CORPORATION 10",
        words=(
            word("MAY", 35, 55),
            word("28", 60, 70),
            word("TRFIN146", 75, 125),
            word("SAMPLE", 130, 175),
            word("GOLD", 180, 210),
            word("CORPORATION", 215, 280),
            word("10", 300, 320),
        ),
    )
    pdf.page_lines = [[header, trfin], []]

    result = RBCParser().parse(pdf)
    assert result.errors == []
    statement = result.statements[0]
    assert statement.account.account_number == "111-33333-2-1"

    # The abbreviated "RTC" row folds its wrap, year note, and book-cost
    # marker into one prior-year return of capital: dated from the printed
    # "<YYYY> RETURN OF CAPITAL" note (not the statement year), carrying the
    # amount as evidence, and explicitly cash-free because it is an
    # adjustment to book cost.
    rocs = [t for t in statement.transactions if t.txn_type == "return_of_capital"]
    assert len(rocs) == 1
    roc = rocs[0]
    assert roc.trade_date == "2024-12-31"
    assert roc.net_amount == 479.22
    assert roc.cash_delta == 0.0
    assert roc.quantity is None and roc.instrument is None
    assert "2024 RETURN OF CAPITAL" in roc.description
    assert "ADJUSTMENT TO BOOK COST" in roc.description
    assert "SAMPLE BOND ETF" in roc.description

    # The TRFIN security row names no ticker; the statement's own Asset
    # Review holding (same printed name, matching book value) supplies the
    # identity instead of a name-to-ticker guess that could pick the wrong
    # cross-listing.
    security = next(
        t for t in statement.transactions
        if t.txn_type == "transfer_in" and t.instrument is not None
    )
    assert security.instrument.symbol == "SGD"
    assert security.instrument.resolution_method == "same_statement_transfer"
    assert security.quantity == 10.0
    assert security.cash_delta == 0.0
    assert "BOOK VALUE 643.52" in security.description

    # The cash row is ordinary transfer cash. The book-cost RTC never
    # enters the cash rollforward, and the TRFIN quantity is in-kind under
    # geometry — so the printed closing balance is opening + the cash TFR
    # IN + 6,000 for the security row's text-only reading.
    cash = next(
        t for t in statement.transactions
        if t.txn_type == "transfer_in" and t.instrument is None
    )
    assert cash.net_amount == 6000.0
    assert statement.cash_balances[0].opening_balance == 2836.92
    assert statement.cash_balances[0].closing_balance == 8846.92
    assert not statement.quarantine
    assert validate_parse_result(result).is_valid
