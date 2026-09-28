"""RBC Direct Investing parser.

A single PDF often contains BOTH a "Cdn. Dollar Statement" and a
"U.S. Dollar Statement" block for the same root account number. Each is
emitted as a separate ParsedStatement.

Layout per block:

    Order Execution Only <MMM. DD>
    {Cdn. Dollar Statement | U.S. Dollar Statement} <YYYY>
    Your Account Number: NNN-NNNNN-D-D
    Date of Last Statement: <MMM. DD, YYYY>
    Asset Summary ...
    Asset Review ...
        SECURITY  SYMBOL  QUANTITY/SEGREGATED  MKT.PRICE  BOOK COST  MARKET VALUE
        Common Shares / Preferred Shares / Foreign Securities / Mutual Funds / Other
    Account Activity ...
        DATE  ACTIVITY  DESCRIPTION  QUANTITY/RATE  DEBIT  CREDIT
        Opening Balance (... ) $X
        ...
        Closing Balance (...) $X
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date

from ..pdf_text import PdfText
from .helpers import parse_money, parse_option_expiry
from .layout import (
    PageTextIndex,
    attach_source_spans,
    declare_snapshot_scopes,
    quarantine_unsupported_rows,
)
from .name_resolver import strip_leading_verbs
from .registry import register
from .types import (
    ParsedAccount,
    ParsedAnnualPerformance,
    ParsedCashBalance,
    ParsedInstrument,
    ParsedPosition,
    ParsedQuarantine,
    ParsedStatement,
    ParsedTxn,
    ParseResult,
)

_MONTH_ABBR = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "SEPT": 9, "OCT": 10, "NOV": 11, "DEC": 12,
    "JANUARY": 1, "FEBRUARY": 2, "MARCH": 3, "APRIL": 4, "JUNE": 6,
    "JULY": 7, "AUGUST": 8, "SEPTEMBER": 9, "OCTOBER": 10, "NOVEMBER": 11,
    "DECEMBER": 12,
}


RE_BLOCK_HDR = re.compile(
    r"\b(Cdn|U\.S\.)\.?\s+Dollar\s+Statement\s+(\d{4})", re.IGNORECASE,
)
RE_PERIOD_END = re.compile(
    r"^Order Execution Only\s+([A-Z]+)\.?\s+(\d{1,2})", re.MULTILINE,
)
RE_LAST_STMT = re.compile(
    r"Date of Last Statement:\s+([A-Z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", re.IGNORECASE,
)
RE_ANNUAL_PERIOD = re.compile(
    r"For the period from\s+([A-Z][a-z]+)\s*(\d{1,2}),\s*(\d{4})\s+"
    r"to\s+([A-Z][a-z]+)\s*(\d{1,2}),\s*(\d{4})",
)
RE_ACCT_NUM = re.compile(
    r"Your Account Number:\s+(\d{3}[- ]?\d{5}(?:-\d-\d)?)"
)
RE_ACCT_TYPE = re.compile(r"^\s*(Margin|Cash|RRSP|TFSA|RRIF|RESP|LIRA)\s*-\s*(Long|Short)?",
                          re.IGNORECASE | re.MULTILINE)

# Activity row: "JAN. 06 BOUGHT NUTRIEN LTD ..." — we capture date prefix.
# Activity rows print either month form: "AUG. 10 BUY ..." or the full
# "JULY 31 DIVIDEND ..." this statement family also uses.
RE_ACT_DATE = re.compile(
    r"^((?:JANUARY|FEBRUARY|MARCH|APRIL|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER|"
    r"JUNE|JULY|SEPT|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC))\.?\s*(\d{1,2})\s+"
    r"([A-Z][A-Z0-9 .'/&-]+?)\s+(.*)$",
    re.IGNORECASE,
)
RE_OPENING_BAL = re.compile(r"Opening\s*Balance\s*\([^)]+\)\s+\$?\s*\(?(-?[\d,]+(?:\.\d+)?)\)?")
RE_CLOSING_BAL = re.compile(r"Closing\s*Balance\s*\([^)]+\)\s+\$?\s*\(?(-?[\d,]+(?:\.\d+)?)\)?")

# RBC option position: "CALL .BCE 09/20/24 54   40   0.020   80.00 ²   $80.00"
RE_RBC_OPT_POS = re.compile(
    # Older RBC statements lose the space between the verb and the root in
    # text extraction ("CALLSHOP", "CALL.NTR"); the optional space keeps them
    # parseable while the six-number tail still guards against false hits.
    r"^(CALL|PUT)\s*\.?([A-Z]{1,6}\d?)\s+(\d{2}/\d{2}/\d{2})\s+(\d+(?:\.\d+)?)\s+"
    r"(-?\d[\d,]*-?)\s+(\d+(?:\.\d+)?)\s+(-?\$?[\d,]+(?:\.\d+)?-?)\s*[#²³¤*�]?\s+"
    r"(-?\$?[\d,]+(?:\.\d+)?-?)"
)
RE_RBC_UNPRICED_OPT_POS = re.compile(
    r"^(CALL|PUT)\s*\.?([A-Z]{1,6}\d?)\s+(\d{2}/\d{2}/\d{2})\s+(\d+(?:\.\d+)?)\s+"
    r"(-?\d[\d,]*-?)\s+(UNPRICED)\s+(-?\$?[\d,]+(?:\.\d+)?-?)"
    r"(?:\s+(-?\$?[\d,]+(?:\.\d+)?-?))?\s*$"
)

# Activity option line e.g. "PUT .NTR 09/20/24 75 8" (assignment)
RE_RBC_OPT_TXN = re.compile(
    r"\b(CALL|PUT)\s*\.?([A-Z]{1,6}\d?)\s+(\d{2}/\d{2}/\d{2})\s+(\d+(?:\.\d+)?)\s+(-?\d[\d,]*-?)"
)

# A stock/ETF trade can contain a meaningful number in its printed name
# ("ISHARES 20 PLUS YEAR ..."). Locate the quantity/price/amount tail as one
# three-column unit rather than treating the first number as the tail.
RE_SECURITY_FINANCIAL_TAIL = re.compile(
    r"\s+[+-]?\$?\d[\d,]*(?:\.\d+)?-?\s+"
    r"\$?[+-]?\d[\d,]*(?:\.\d+)?-?\s+"
    r"\$?[+-]?\d[\d,]*(?:\.\d+)?-?(?:\s|$)"
)

ACT_VERBS = {
    "BOUGHT": "buy", "SOLD": "sell",
    "DIVIDEND": "dividend", "DIST.": "distribution", "DIST": "distribution",
    "INTEREST": "interest_income", "INT FR": "interest_income",
    "INTEREST EXPENSE": "interest_expense",
    "ASSIGN.": "option_assignment", "ASSIGN": "option_assignment",
    "EXERCISE": "option_exercise",
    "EXPIRED": "option_expiration",
    "WIRE TFR": "transfer_out",  # direction inferred from text
    "TFR OUT": "transfer_out",
    "TFR IN": "transfer_in",
    "TFRIN": "transfer_in",
    "TRFIN": "transfer_in",
    "TRANSFER": "transfer_in",
    "JOURNAL": "journal", "JNL": "journal",
    "REINVEST": "dividend",
    "FEE": "fee",
    "NONRES TX": "tax_withholding",
    "NON-RES TAX": "tax_withholding",
    "ADJUSTMENT": "adjustment",
    "WITHDRAWAL": "withdrawal",
    "DEPOSIT": "deposit",
    "CONTRIBUTION": "deposit",
    "RETURN OF CAPITAL": "return_of_capital",
    # RBC prints the abbreviated verb on prior-year book-cost adjustments:
    # "DEC. 31 RTC <FUND WRAP>" over "<YYYY> RETURN OF CAPITAL" /
    # "ADJUSTMENT TO BOOK COST" / "$<amount>" (2024 tax-year figures posted
    # on the 2025 statements). Book-cost only — the cash rollforward does
    # not include them.
    "RTC": "return_of_capital",
    "NAME CHANGE": "name_change",
    "NAME CHG": "name_change",
    "SYMBOL CHANGE": "name_change",
    "TICKER CHANGE": "name_change",
    # Corporate-action legs: merger/exchange legs print an in-kind quantity
    # with no cash, so they flow through the security-transfer row path.
    "MGR": "merger",
    "MERGER": "merger",
    "EXCHANGE": "journal",
}


@dataclass
class _Block:
    currency: str
    text: str
    page_numbers: tuple[int, ...] = ()


def _layout_cash_effects(pdf: PdfText) -> dict[str, list[float]]:
    """Map RBC visual rows to their net printed debit/credit cash effect.

    RBC text extraction preserves numbers but loses the empty debit/credit
    cells. Some rows also print *both* a debit (for example, non-resident tax)
    and a credit (the gross dividend). Derive the cash columns from each page's
    header and return ``credits - debits`` instead of trusting the last number.
    Text-only fixtures and pypdf fallback return no effects and retain the
    parser's semantic signs.
    """
    effects: dict[str, list[float]] = defaultdict(list)
    money = re.compile(r"^\(?-?\$?[\d,]+(?:\.\d+)?\)?-?$")
    for lines in pdf.page_lines:
        cash_start = cutoff = None
        for line in lines:
            rate = next(
                (
                    word
                    for word in line.words
                    if word.text.upper().lstrip("\\/") == "RATE"
                ),
                None,
            )
            debit = next(
                (word for word in line.words if word.text.upper() == "DEBIT"),
                None,
            )
            credit = next(
                (word for word in line.words if word.text.upper() == "CREDIT"),
                None,
            )
            if debit is not None and credit is not None:
                debit_center = (debit.x0 + debit.x1) / 2
                credit_center = (credit.x0 + credit.x1) / 2
                cutoff = (debit_center + credit_center) / 2
                if rate is not None:
                    rate_center = (rate.x0 + rate.x1) / 2
                    cash_start = (rate_center + debit_center) / 2
                else:
                    # The RATE word can be split by a PDF font encoding. The
                    # debit/credit spacing still gives a conservative left
                    # edge that excludes quantity and price columns.
                    cash_start = debit_center - (credit_center - debit_center) * 0.75
                break
        if cutoff is None or cash_start is None:
            continue
        for line in lines:
            debit_values: list[float] = []
            credit_values: list[float] = []
            saw_numeric = False
            for word in line.words:
                if not money.fullmatch(word.text):
                    continue
                saw_numeric = True
                center = (word.x0 + word.x1) / 2
                if center < cash_start:
                    continue
                value = parse_money(word.text)
                if value is None:
                    continue
                if center < cutoff:
                    debit_values.append(abs(value))
                else:
                    credit_values.append(abs(value))
            if not saw_numeric:
                continue
            key = re.sub(r"\s+", " ", line.text).strip().upper()
            effects[key].append(round(sum(credit_values) - sum(debit_values), 2))
    return dict(effects)


def _take_cash_effect(
    effects: dict[str, list[float]],
    line: str,
) -> float | None:
    key = re.sub(r"\s+", " ", line).strip().upper()
    matches = effects.get(key)
    return matches.pop(0) if matches else None


def _is_annual(relpath: str, text: str) -> bool:
    rl = relpath.lower()
    if "_annual_report" in rl or "annualreport" in rl:
        return True
    tl = text.lower()
    return ("annual investment report" in tl
            or "annual investment performance report" in tl)


def _parse_annual_period(text: str, fallback_year: int | None) -> tuple[str, str] | None:
    match = RE_ANNUAL_PERIOD.search(text)
    if match:
        try:
            start_month = _MONTH_ABBR[match.group(1).upper()[:3]]
            start_day = int(match.group(2))
            start_year = int(match.group(3))
            end_month = _MONTH_ABBR[match.group(4).upper()[:3]]
            end_day = int(match.group(5))
            end_year = int(match.group(6))
            return date(start_year, start_month, start_day).isoformat(), date(end_year, end_month, end_day).isoformat()
        except (KeyError, ValueError):
            pass
    if fallback_year is None:
        return None
    return f"{fallback_year}-01-01", f"{fallback_year}-12-31"


def _parse_since_date(block: str) -> str | None:
    match = re.search(r"Since([A-Z][a-z]+)\s*(\d{1,2}),\s*(\d{4})", block)
    if not match:
        return None
    month = _MONTH_ABBR.get(match.group(1).upper()[:3])
    if not month:
        return None
    try:
        return date(int(match.group(3)), month, int(match.group(2))).isoformat()
    except ValueError:
        return None


def _annual_pair(block: str, label: str) -> tuple[float | None, float | None]:
    money = r"(-?[\d,]+(?:\.\d+)?|-)"
    match = re.search(rf"{label}\s+{money}\s+{money}", block)
    if not match:
        return None, None
    return parse_money(match.group(1)), parse_money(match.group(2))


def _parse_percent(token: str) -> float | None:
    token = token.strip()
    if token == "-":
        return None
    return parse_money(token.rstrip("%"))


def _annual_period_or_since(period_value: float | None, since_value: float | None) -> float | None:
    return period_value if period_value is not None else since_value


def _annual_returns(block: str) -> tuple[float | None, float | None, float | None, float | None, float | None]:
    match = re.search(
        r"Money-weighted rate ofreturn\s+Past.*?\n.*?\n([^\n]+)",
        block,
        re.DOTALL,
    )
    if not match:
        return None, None, None, None, None
    tokens = re.findall(r"-?\d+(?:\.\d+)?%|-", match.group(1))
    values = [_parse_percent(token) for token in tokens[:5]]
    while len(values) < 5:
        values.append(None)
    return values[0], values[1], values[2], values[3], values[4]


def _parse_annual_performance(text: str, period_start: str, period_end: str) -> list[ParsedAnnualPerformance]:
    anchors = [("CAD", "Your Canadian dollar account"), ("USD", "Your U.S. dollar account")]
    out: list[ParsedAnnualPerformance] = []
    for idx, (currency, heading) in enumerate(anchors):
        start = text.find(heading)
        if start < 0:
            continue
        next_starts = [text.find(next_heading, start + len(heading)) for _, next_heading in anchors[idx + 1:]]
        next_starts.append(text.find("Additionalnotes:", start + len(heading)))
        end_candidates = [pos for pos in next_starts if pos > start]
        end = min(end_candidates) if end_candidates else len(text)
        block = text[start:end]
        beginning, beginning_since = _annual_pair(block, "Beginningmarketvalue")
        deposits, deposits_since = _annual_pair(block, "Depositsandtransfers-in")
        withdrawals, withdrawals_since = _annual_pair(block, "Withdrawalsandtransfers-out")
        net_return, net_return_since = _annual_pair(block, "Netinvestmentreturn")
        ending, ending_since = _annual_pair(block, r"Endingmarketvalueat[A-Z][a-z]+\d{1,2},\d{4}")
        mwrr_1y, mwrr_3y, mwrr_5y, mwrr_10y, mwrr_since = _annual_returns(block)
        out.append(ParsedAnnualPerformance(
            currency=currency,
            period_start=period_start,
            period_end=period_end,
            since_date=_parse_since_date(block),
            beginning_market_value=_annual_period_or_since(beginning, beginning_since),
            deposits_transfers_in=_annual_period_or_since(deposits, deposits_since),
            withdrawals_transfers_out=_annual_period_or_since(withdrawals, withdrawals_since),
            net_investment_return=_annual_period_or_since(net_return, net_return_since),
            ending_market_value=_annual_period_or_since(ending, ending_since),
            money_weighted_1y=mwrr_1y,
            money_weighted_3y=mwrr_3y,
            money_weighted_5y=mwrr_5y,
            money_weighted_10y=mwrr_10y,
            money_weighted_since=mwrr_since,
        ))
    return out


def _parse_block_period(text: str, year: int) -> tuple[str, str] | None:
    m_end = RE_PERIOD_END.search(text)
    m_last = RE_LAST_STMT.search(text)
    if not m_end:
        return None
    end_mon = _MONTH_ABBR.get(m_end.group(1).upper())
    end_day = int(m_end.group(2))
    if not end_mon:
        return None
    try:
        period_end = date(year, end_mon, end_day).isoformat()
    except ValueError:
        return None
    if m_last:
        try:
            last_y = int(m_last.group(3))
            last_m = _MONTH_ABBR.get(m_last.group(1).upper())
            last_d = int(m_last.group(2))
            if last_m:
                from datetime import timedelta
                d = date(last_y, last_m, last_d)
                period_start = (d + timedelta(days=1)).isoformat()
                return period_start, period_end
        except ValueError:
            pass
    # Fallback: first day of month
    return (date(year, end_mon, 1).isoformat(), period_end)


def _split_currency_blocks(
    text: str,
    *,
    page_index: PageTextIndex | None = None,
) -> list[_Block]:
    """Each PDF page repeats the 'Cdn. Dollar Statement' / 'U.S. Dollar Statement'
    header. We only split when currency CHANGES."""
    matches = list(RE_BLOCK_HDR.finditer(text))
    blocks: list[_Block] = []
    cur_ccy: str | None = None
    cur_start: int | None = None
    for m in matches:
        ccy = "CAD" if m.group(1).upper() == "CDN" else "USD"
        if cur_ccy is None:
            cur_ccy = ccy
            cur_start = m.start()
        elif ccy != cur_ccy:
            end = m.start()
            blocks.append(_Block(
                currency=cur_ccy,
                text=text[cur_start:end],
                page_numbers=page_index.pages_for_range(cur_start, end) if page_index else (),
            ))
            cur_ccy = ccy
            cur_start = m.start()
    if cur_ccy is not None and cur_start is not None:
        blocks.append(_Block(
            currency=cur_ccy,
            text=text[cur_start:],
            page_numbers=(
                page_index.pages_for_range(cur_start, len(text)) if page_index else ()
            ),
        ))
    return blocks


def _classify_activity(verb: str, desc: str = "") -> str | None:
    v = verb.upper().strip()
    # Try longest prefix match
    for k, t in ACT_VERBS.items():
        if v.startswith(k):
            # Refine WIRE TFR direction by description
            if k == "WIRE TFR":
                return "transfer_out" if "TO" in desc.upper() else "transfer_in"
            if k == "TRANSFER":
                desc_upper = desc.upper()
                return "transfer_out" if "TRANSFER TO" in desc_upper or " TO " in desc_upper else "transfer_in"
            return t
    return None


def _parse_asset_review(body: str, currency: str, stmt: ParsedStatement) -> bool:
    section = "Common Shares"
    saw_section = False
    # The holding row a continuation line may still extend, plus that row's
    # printed quantity for the duplicate-number check.
    open_pos: ParsedPosition | None = None
    open_qty: float | None = None
    for ln in body.splitlines():
        s = ln.strip()
        # The same page furniture the activity parser skips (statement-year
        # line, account-number/page footer) also lands inside Asset Review.
        # The repeated page header "Order Execution Only <MMM. DD>" carries a
        # date and would otherwise quarantine as an unrecognized numeric row.
        # A holding that wraps across a page break prints the page-continuation
        # marker and the footnotes block between its lines; both are furniture
        # and must neither attach to the open holding nor quarantine it.
        # 2021-2022 statements lose spaces in text extraction, so the FX-rate
        # and section-total furniture also appears squeezed
        # ("(Exchangerate1USD=...)", "TotalValueofOther"); match that too.
        squeezed = s.replace(" ", "")
        if not s or s.startswith("___") or s.startswith("Total ") or "Asset Review" in s \
           or s.startswith("SECURITY") or s.startswith("SYMBOL") or "Exchange rate" in s \
           or s.startswith("Cdn. Dollar Statement") or s.startswith("U.S. Dollar Statement") \
           or s.startswith("Your Account Number:") or s.startswith("Page ") \
           or s.startswith("Order Execution Only") \
           or s.startswith("-CONTINUEDONNEXTPAGE-") or s.startswith("FOOTNOTES") \
           or s.startswith("*-") \
           or "Exchangerate" in squeezed or squeezed.startswith("TotalValueof"):
            continue
        if s in {"Common Shares", "Preferred Shares", "Foreign Securities",
                  "Mutual Funds", "Fixed Income", "Other"}:
            section = s
            saw_section = True
            open_pos = None
            continue

        # Footnote markers such as "#" (book cost obtained from a source other
        # than RBC) are printed between the value columns. They are furniture
        # and never part of a symbol or amount, so drop them before matching;
        # raw_line keeps the printed row unchanged.
        s = s.replace("#", " ")

        if section == "Other" and (mo := RE_RBC_OPT_POS.match(s) or RE_RBC_UNPRICED_OPT_POS.match(s)):
            cp, root, ddstr, strike_s, qty_s, mp_s, book_s, mv_s = mo.groups()
            expiry = parse_option_expiry(ddstr)
            instr = ParsedInstrument(
                asset_type="option", symbol=root, currency=currency,
                option_root=root, option_expiry=expiry, option_strike=float(strike_s),
                option_type=cp, option_multiplier=100,
            )
            quantity = parse_money(qty_s)
            if quantity is None:
                stmt.quarantine.append(ParsedQuarantine(
                    raw_line=ln,
                    reason="option holding has no valid quantity",
                ))
                open_pos = None
                continue
            pos = ParsedPosition(
                instrument=instr,
                quantity=quantity,
                avg_cost=None, book_value=parse_money(book_s),
                market_price=parse_money(mp_s), market_value=parse_money(mv_s),
                unrealized_pnl=None, currency=currency, raw_line=ln,
            )
            stmt.positions.append(pos)
            open_pos, open_qty = pos, quantity
            continue
        # A non-option row under "Other" falls through: the section also
        # carries miscellaneous securities printed in the standard
        # holding-row shape (e.g. BHP depositary shares).

        # Equity / mutual-fund holding line:
        # e.g. "CAMECO CORP CCO 3,022 168.410 155,728.83 $508,935.02"
        # Pattern: <name (greedy)> <SYMBOL> <qty> <price> <bookcost> <mktvalue>
        m = re.match(
            r"^(.+?)\s+([A-Z][A-Z0-9.\-]{0,8})\s+(-?[\d,]+(?:\.\d+)?-?)\s+([\d,]+(?:\.\d+)?)\s+"
            r"(-?\$?[\d,]+(?:\.\d+)?-?)\s+(-?\$?[\d,]+(?:\.\d+)?-?)$",
            s,
        )
        if not m:
            # Wrapped holding row: RBC prints the share-class / security-type
            # text under the holding line and restates the quantity — e.g.
            # "COM NEW 1,500" or a bare "2,000" under a Common Shares row,
            # "AMERICAN DEPOSITARY SHARES ON 1,700" plus "ECH RPSNTNG TWO ORD
            # SHS" for a two-line depositary wrap. The text belongs to the
            # previous holding row and the restated number is duplicate
            # evidence: it is preserved in raw_line only, never recorded as a
            # second position. A number that disagrees with the holding row
            # quarantines instead of being dropped.
            if open_pos is None:
                if re.search(r"\d", s):
                    stmt.quarantine.append(ParsedQuarantine(
                        raw_line=ln,
                        reason="unrecognized asset-review row",
                    ))
                continue
            trailing = s.split()[-1] if s.split() else ""
            text = s
            series_name = re.search(r"\b(?:SERIES|SER)\s+\d+$", s)
            if re.fullmatch(r"-?[\d,]+(?:\.\d+)?-?", trailing) and not series_name:
                wrapped_qty = parse_money(trailing)
                # Under QUANTITY/SEGREGATED the second number is the
                # segregated subset, not a restatement of total ownership.
                segregated = (
                    "SEGREGATED" in body.upper()
                    and wrapped_qty is not None and open_qty is not None
                    and 0 <= wrapped_qty <= abs(open_qty)
                )
                if wrapped_qty is None or open_qty is None or (wrapped_qty != open_qty and not segregated):
                    stmt.quarantine.append(ParsedQuarantine(
                        raw_line=ln,
                        reason="continuation quantity does not match the holding row",
                    ))
                    continue
                text = s[: s.rfind(trailing)].strip()
            text = " ".join(text.split())
            if text:
                open_pos.security_description = " ".join(
                    part for part in (open_pos.security_description, text) if part
                )[:200]
            open_pos.raw_line = "\n".join(
                part for part in (open_pos.raw_line, ln) if part
            )
            continue
        name, sym, qty_s, price_s, book_s, mv_s = m.groups()
        atype = ("mutual_fund" if section == "Mutual Funds" else
                 "etf" if "ETF" in name.upper() else "equity")
        instr = ParsedInstrument(
            asset_type=atype, symbol=sym, currency=currency, name=name.strip()[:120],
            resolution_method=(
                "printed_fund_code"
                if atype == "mutual_fund" and re.fullmatch(r"RBF\d{3,4}[A-Z]?", sym)
                else None
            ),
            resolution_confidence=(
                1.0
                if atype == "mutual_fund" and re.fullmatch(r"RBF\d{3,4}[A-Z]?", sym)
                else None
            ),
        )
        quantity = parse_money(qty_s)
        if quantity is None:
            stmt.quarantine.append(ParsedQuarantine(
                raw_line=ln,
                reason="holding has no valid quantity",
            ))
            open_pos = None
            continue
        pos = ParsedPosition(
            instrument=instr, quantity=quantity,
            avg_cost=None, book_value=parse_money(book_s),
            market_price=parse_money(price_s), market_value=parse_money(mv_s),
            unrealized_pnl=None, currency=currency, raw_line=ln,
        )
        stmt.positions.append(pos)
        open_pos, open_qty = pos, quantity
    return saw_section


def _norm_words(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", (value or "").upper()).strip()


def _transfer_holding_identity(
    stmt: ParsedStatement, cleaned: str, currency: str,
) -> ParsedInstrument | None:
    """The same-statement holding an account-transfer security row names.

    Transfer rows print a short company name and no ticker, so the parser's
    name-to-ticker fallback can pick the wrong cross-listing (a CAD
    statement's Foreign Securities section holds the US listing under the
    same company name). The statement's own Asset Review is the better
    witness: when exactly one holding's name extends the row's printed name
    at a word boundary, the transferred shares are that holding — its book
    cost matches the row's printed BOOK VALUE.
    """
    norm = _norm_words(cleaned)
    if len(norm) < 4 or not stmt.positions:
        return None
    matches = []
    for position in stmt.positions:
        instrument = position.instrument
        if instrument is None or instrument.currency != currency:
            continue
        held = _norm_words(instrument.name or instrument.symbol or "")
        if held == norm or held.startswith(norm + " "):
            matches.append(instrument)
    distinct = {
        (
            item.asset_type, item.symbol, item.currency, item.exchange,
            item.option_root, item.option_expiry, item.option_strike,
            item.option_type, item.option_multiplier,
        ): item
        for item in matches
    }
    return next(iter(distinct.values())) if len(distinct) == 1 else None


def _finish_roc(pending: dict, currency: str) -> ParsedTxn:
    year0, mn, dd = pending["date_parts"]
    note_year = pending["year_note"]
    if pending.get("kind") == "adjustment" and (mn, dd) != (12, 31):
        # A current-month correction can refer to an earlier tax year in its
        # note; that year is not the date of the correction itself.
        note_year = None
    trade_date = date(note_year or year0, mn, dd).isoformat()
    return ParsedTxn(
        trade_date=trade_date,
        settle_date=None,
        txn_type=pending.get("kind", "return_of_capital"),
        instrument=None,
        quantity=None,
        price=None,
        gross_amount=None,
        commission=None,
        other_fees=None,
        net_amount=pending["amount"],
        currency=currency,
        description=" | ".join(pending["lines"]),
        raw_line="\n".join([pending["head"], *pending["folded"]]),
        cash_delta=0.0 if pending["book_cost"] else None,
    )


def _parse_activity(
    body: str,
    currency: str,
    year: int,
    stmt: ParsedStatement,
    cash_effects: dict[str, list[float]],
) -> bool:
    opening = closing = None
    cash_lines: list[str] = []
    cash_complete = False
    # A "DEC. 31 RTC <name>" head line folds its continuation lines (fund
    # name wrap, "<YYYY> RETURN OF CAPITAL", "ADJUSTMENT TO BOOK COST", the
    # amount) into one pending return-of-capital row until the amount line
    # completes it.
    pending_roc: dict | None = None
    for ln in body.splitlines():
        s = ln.strip()
        if not s:
            continue
        cash_effect = _take_cash_effect(cash_effects, s)
        # Skip page footers, headers, and column-name rows.
        if (s.startswith("-CONTINUEDONNEXTPAGE-") or s.startswith("0017") or
            s.startswith("Member-Canadian") or s.startswith("DATE ACTIVITY") or
            s.startswith("PRICE") or s.startswith("Account Activity") or
            s.startswith("Order Execution Only") or s.startswith("Cdn. Dollar Statement") or
            s.startswith("U.S. Dollar Statement") or s.startswith("Your Account Number:") or
            s.startswith("___") or s.startswith("YAT") or s.startswith("WAH FONG") or
            s.startswith("JERT") or s.startswith("Page ")):
            continue
        mo = RE_OPENING_BAL.search(s)
        if mo:
            opening = cash_effect if cash_effect is not None else parse_money(mo.group(1))
            cash_lines.append(ln)
            continue
        mc = RE_CLOSING_BAL.search(s)
        if mc:
            closing = cash_effect if cash_effect is not None else parse_money(mc.group(1))
            if closing is None:
                stmt.quarantine.append(ParsedQuarantine(
                    raw_line=ln,
                    reason="closing cash balance has no valid amount",
                ))
            else:
                cash_lines.append(ln)
                cash_complete = True
            # Open Orders and other non-ledger sections can contain dated BUY
            # rows after the closing balance. They are instructions, not
            # executed transactions, so the activity scope ends here.
            break
        if "closing balance" in s.lower():
            stmt.quarantine.append(ParsedQuarantine(
                raw_line=ln,
                reason="closing cash balance has no valid amount",
            ))
            continue

        m = RE_ACT_DATE.match(s)
        if not m:
            # continuation line
            if pending_roc is not None:
                note_year = re.match(r"^(\d{4})\s+(?:RETURN OF CAPITAL|NOTIONAL DISTRIBUTION)\b", s)
                if note_year:
                    pending_roc["year_note"] = int(note_year.group(1))
                    if "NOTIONAL DISTRIBUTION" in s.upper():
                        pending_roc["notional_note"] = True
                elif "NOTIONAL DISTRIBUTION" in s.upper():
                    pending_roc["notional_note"] = True
                elif "ADJUSTMENT TO BOOK COST" in s.upper():
                    pending_roc["book_cost"] = True
                elif pending_roc["amount"] is None:
                    amount = cash_effect
                    if (
                        not amount
                        and re.fullmatch(r"\$?-?[\d,]+(?:\.\d+)?-?", s)
                    ):
                        # Geometry marks the prior-year adjustment amounts as
                        # outside the cash columns (zero effect); the printed
                        # value is still the row's book-cost amount.
                        amount = parse_money(s)
                    if amount is not None:
                        pending_roc["amount"] = amount
                    else:
                        pending_roc["name"] = (
                            (pending_roc["name"] + " " + s).strip()
                        )
                pending_roc["lines"].append(s)
                pending_roc["folded"].append(ln)
                if pending_roc["amount"] is not None:
                    if (pending_roc.get("kind") != "adjustment"
                            or (pending_roc["book_cost"] and pending_roc["notional_note"])):
                        stmt.transactions.append(_finish_roc(pending_roc, currency))
                    else:
                        stmt.quarantine.append(ParsedQuarantine(
                            raw_line="\n".join([pending_roc["head"], *pending_roc["folded"]]),
                            reason="notional book-cost adjustment is incomplete",
                        ))
                    pending_roc = None
                continue
            if stmt.transactions:
                last = stmt.transactions[-1]
                last.description = (last.description or "") + " | " + s
                last.raw_line = "\n".join(part for part in (last.raw_line, ln) if part)
                if (
                    s.upper() == "MUTUAL FUND TRAILER FEE REBATE"
                    and last.txn_type == "journal"
                    and last.quantity is None
                    and last.net_amount is not None and last.net_amount != 0
                ):
                    # RBC labels these cash credits EXCHANGE, but the
                    # explicit rebate note supplies their cash-only meaning.
                    last.txn_type = "adjustment"
                    last.position_delta = 0.0
                if (
                    last.txn_type in {"transfer_in", "transfer_out", "buy", "sell"}
                    and last.instrument is not None
                    and last.instrument.resolution_method == "unresolved_printed_identity"
                    and "ETFUNITUSD" in last.description.upper()
                ):
                    from .name_resolver import resolve_ticker

                    known = resolve_ticker(last.description or "", currency)
                    if known is not None:
                        symbol, asset_type = known
                        last.instrument = ParsedInstrument(
                            asset_type=asset_type, symbol=symbol,
                            currency=currency, name=last.description[:120],
                        )
                split_note = re.fullmatch(
                    r"STK\s*SPLIT\s*ON\s+(\d[\d,]*)\s*SHS", s,
                    re.IGNORECASE,
                )
                if split_note and last.txn_type == "distribution":
                    head = RE_ACT_DATE.match(last.raw_line.splitlines()[0])
                    split_head = (
                        re.fullmatch(
                            r"DISTRIB\.?\s+([A-Z][A-Z0-9 ]+?)\s+(\d[\d,]*)",
                            f"{head.group(3)} {head.group(4)}",
                            re.IGNORECASE,
                        ) if head else None
                    )
                    if split_head:
                        printed_name, delta_text = split_head.groups()
                        prior_shares = parse_money(split_note.group(1))
                        delta = parse_money(delta_text)
                        matching = [
                            position for position in stmt.positions
                            if position.currency == currency
                            and _norm_words(position.instrument.name) == _norm_words(printed_name)
                            and prior_shares is not None and delta is not None
                            and position.quantity is not None
                            and abs(position.quantity - prior_shares - delta) < 1e-6
                        ]
                        if len(matching) == 1:
                            # Printed distribution units and split base agree
                            # with this statement's closing holding. A split
                            # moves shares without changing cash.
                            last.txn_type = "journal"
                            last.instrument = matching[0].instrument
                            last.quantity = delta
                            last.net_amount = 0.0
                            last.cash_delta = 0.0
                if (
                    last.txn_type in {"dividend", "distribution"}
                    and last.instrument is not None
                    and last.instrument.resolution_method == "unresolved_printed_identity"
                ):
                    from .name_resolver import resolve_ticker

                    known = resolve_ticker(last.description or "", currency)
                    if known is not None:
                        symbol, asset_type = known
                        last.instrument = ParsedInstrument(
                            asset_type=asset_type, symbol=symbol,
                            currency=currency, name=last.description[:120],
                        )
                fund_code = re.search(r"\((\d{3,4})\)", s)
                if fund_code and last.txn_type in {"dividend", "distribution"}:
                    suffix = fund_code.group(1)
                    holding = next(
                        (
                            position
                            for position in stmt.positions
                            if position.currency == currency
                            and position.instrument.asset_type == "mutual_fund"
                            and position.instrument.symbol.upper().endswith(suffix)
                        ),
                        None,
                    )
                    if holding is not None:
                        last.instrument = holding.instrument
                    elif last.instrument is None or last.instrument.resolution_method == "unresolved_printed_identity":
                        # The fund may no longer be held (e.g. it merged away
                        # this period); the printed broker code still names it.
                        last.instrument = ParsedInstrument(
                            asset_type="mutual_fund",
                            symbol=f"RBF{fund_code.group(1)}",
                            currency=currency,
                            name=strip_leading_verbs(
                                re.sub(r"\s*\(\d{3,4}\)", "", last.description or "")
                            )[:120],
                            resolution_method="printed_fund_code",
                            resolution_confidence=0.9,
                        )
                elif (
                    fund_code
                    and last.txn_type in {"merger", "journal", "transfer_in", "transfer_out",
                                          "buy", "sell"}
                    and (last.instrument is None or last.instrument.resolution_method
                         == "unresolved_printed_identity")
                ):
                    # In-kind corporate-action and fund-trade legs identify the
                    # fund by the printed broker code — the same number the
                    # Asset Review prints as the RBFNNN symbol.
                    cleaned_name = re.sub(r"\s*\(\d{3,4}\)", "", last.description or "")
                    last.instrument = ParsedInstrument(
                        asset_type="mutual_fund",
                        symbol=f"RBF{fund_code.group(1)}",
                        currency=currency,
                        name=strip_leading_verbs(cleaned_name)[:120],
                        resolution_method="printed_fund_code",
                        resolution_confidence=0.9,
                    )
                reinvest = re.search(
                    r"\bREINVEST(?:ED)?\s*@\s*\$?([\d,]+(?:\.\d+)?)",
                    s,
                    re.IGNORECASE,
                )
                if reinvest and last.txn_type in {"dividend", "distribution"}:
                    printed_numbers = re.findall(
                        r"-?[\d,]+(?:\.\d+)?",
                        last.raw_line.splitlines()[0],
                    )
                    quantity = parse_money(printed_numbers[-1]) if printed_numbers else None
                    if quantity is not None:
                        last.txn_type = "reinvest_dividend"
                        last.quantity = abs(quantity)
                        last.price = parse_money(reinvest.group(1))
                        last.net_amount = 0.0
                        last.cash_delta = 0.0
                        if last.instrument is not None and "FUND" in (
                            last.instrument.name or ""
                        ).upper():
                            last.instrument.asset_type = "mutual_fund"
            continue

        # A new dated row starts: flush an unterminated return-of-capital
        # row with whatever its printed lines carried.
        if pending_roc is not None:
            if pending_roc.get("kind") != "adjustment":
                stmt.transactions.append(_finish_roc(pending_roc, currency))
            else:
                stmt.quarantine.append(ParsedQuarantine(
                    raw_line="\n".join([pending_roc["head"], *pending_roc["folded"]]),
                    reason="notional book-cost adjustment is incomplete",
                ))
            pending_roc = None
        mon, dd, verb_part, rest = m.groups()
        mn = _MONTH_ABBR.get(mon.upper())
        if not mn:
            continue
        try:
            trade_date = date(year, mn, int(dd)).isoformat()
        except ValueError:
            continue

        # The "verb" may consume multiple words (e.g. "INT FR"). Try each prefix.
        full = (verb_part + " " + rest).strip()
        txn_type = _classify_activity(verb_part, rest)
        if txn_type is None:
            # Try the first 2-3 tokens as compound verb
            tokens = full.split()
            for ntok in (3, 2, 1):
                if ntok <= len(tokens):
                    candidate = " ".join(tokens[:ntok])
                    txn_type = _classify_activity(candidate, full)
                    if txn_type:
                        break
        if txn_type == "return_of_capital" or (
            txn_type is None and verb_part.upper() == "ADJUST" and rest.strip()
        ):
            # Both the abbreviated ("RTC") and spelled-out verbs fold their
            # continuation lines into one pending row; the amount line
            # completes it (see the continuation branch above).
            pending_roc = {
                "head": ln,
                "date_parts": (year, mn, int(dd)),
                "name": rest.strip(),
                "lines": [s],
                "folded": [],
                "year_note": None,
                "book_cost": False,
                "amount": None,
                "kind": txn_type or "adjustment",
                "notional_note": False,
            }
            continue
        if txn_type is None:
            # Legacy DRIP rows: the reinvestment prints as its own dated row
            # ("SEPT16 DIVREIN FIRSTMAJESTICSILVERCORP 1 16.12" or
            # "JUNE 01 DIV REIN ENBRIDGE INC 37 1,801.86" over
            # "REINV@U$12.8182"). Both printed facts are load-bearing — the
            # unit count moves the position and the debit moves the cash —
            # so the row records as a journal leg on the security its
            # squeezed name prints, the one type that carries both (the
            # staged resolver ties the synthetic name to the same-statement
            # holding, exactly as for the adjacent DIVIDEND rows).
            drip_match = re.match(r"DIV\s*REIN\s+(.+)$", full, re.IGNORECASE)
            if drip_match:
                drip_rest = drip_match.group(1)
                drip_nums = re.findall(r"-?[\d,]+(?:\.\d+)?-?", drip_rest)
                drip_qty = parse_money(drip_nums[0]) if drip_nums else None
                if cash_effect is not None:
                    drip_amount: float | None = cash_effect
                elif drip_nums:
                    # The trailing value prints in the debit column.
                    drip_amount = parse_money(drip_nums[-1])
                    if drip_amount is not None and drip_amount > 0:
                        drip_amount = -drip_amount
                else:
                    drip_amount = None
                drip_name = re.split(
                    r"\s+-?[\d,]+(?:\.\d+)?-?", drip_rest, maxsplit=1,
                )[0].strip()
                instrument = None
                if drip_name:
                    from .name_resolver import resolve_ticker, synthetic_symbol

                    # The same statement can print the full activity name
                    # beside a symbol in Asset Review even when its catalog
                    # name abbreviates that name (BMO MID CORPORATE BOND /
                    # ZCM). Require the complete printed name and symbol on
                    # one holding line in this currency; a company-name
                    # resemblance or a residual is not enough evidence.
                    holdings = [
                        position.instrument for position in stmt.positions
                        if position.currency == currency
                        and position.raw_line
                        and re.match(
                            rf"^{re.escape(drip_name)}\s+"
                            rf"{re.escape(position.instrument.symbol)}\s+\d",
                            position.raw_line.splitlines()[0].strip(),
                            re.IGNORECASE,
                        )
                    ]
                    if len(holdings) == 1:
                        held = holdings[0]
                        instrument = ParsedInstrument(
                            asset_type=held.asset_type, symbol=held.symbol,
                            currency=currency, name=drip_name[:120],
                            resolution_method="same_statement_holding",
                            resolution_confidence=1.0,
                        )
                    elif known := resolve_ticker(drip_name, currency):
                        tkr, atype = known
                        instrument = ParsedInstrument(
                            asset_type=atype, symbol=tkr,
                            currency=currency, name=drip_name[:120],
                        )
                    else:
                        instrument = ParsedInstrument(
                            asset_type="equity",
                            symbol=synthetic_symbol(drip_name),
                            currency=currency, name=drip_name[:120],
                            resolution_method="unresolved_printed_identity",
                            resolution_confidence=0.0,
                        )
                stmt.transactions.append(ParsedTxn(
                    trade_date=trade_date,
                    settle_date=None,
                    txn_type="journal",
                    instrument=instrument,
                    quantity=drip_qty,
                    price=None,
                    gross_amount=None,
                    commission=None,
                    other_fees=None,
                    net_amount=drip_amount,
                    currency=currency,
                    description=full,
                    raw_line=ln,
                ))
                continue
            if cash_effect is not None and abs(cash_effect) > 0:
                # Some RBC rows leave the Activity column blank but still
                # print a dated description and an unambiguous debit/credit
                # cash value. Preserve that source fact as a generic
                # adjustment; do not invent an income/security subtype.
                stmt.transactions.append(ParsedTxn(
                    trade_date=trade_date,
                    settle_date=None,
                    txn_type="adjustment",
                    instrument=None,
                    quantity=None,
                    price=None,
                    gross_amount=None,
                    commission=None,
                    other_fees=None,
                    net_amount=cash_effect,
                    currency=currency,
                    description=full,
                    raw_line=ln,
                ))
                continue
            stmt.quarantine.append(ParsedQuarantine(
                raw_line=ln,
                reason=f"unknown verb: {verb_part}",
            ))
            continue

        # Pull DEBIT and CREDIT trailing numbers.
        nums = re.findall(r"-?\$?[\d,]+(?:\.\d+)?-?", full)
        qty = price = amount = None
        security_transfer = (
            txn_type in {"transfer_in", "transfer_out", "journal", "merger", "name_change"}
            and (cash_effect == 0.0 or (txn_type in {"merger", "name_change"}
                                        and cash_effect is None))
            and bool(nums)
        )
        # If the description contains an option token, treat as option txn.
        opm = RE_RBC_OPT_TXN.search(full)
        if txn_type in {"buy", "sell"} and opm:
            cp, root, ddstr, strike_s, qty_s = opm.groups()
            expiry = parse_option_expiry(ddstr)
            instrument = ParsedInstrument(
                asset_type="option", symbol=root, currency=currency,
                option_root=root, option_expiry=expiry, option_strike=float(strike_s),
                option_type=cp, option_multiplier=100,
            )
            qty = parse_money(qty_s)
            # Trailing numbers after the option token: <price> <amount>
            tail = full[opm.end():]
            tail_nums = re.findall(r"-?\$?[\d,]+(?:\.\d+)?-?", tail)
            if len(tail_nums) >= 2:
                price = parse_money(tail_nums[0])
                amount = parse_money(tail_nums[1])
            elif tail_nums:
                amount = parse_money(tail_nums[0])
            if txn_type == "buy" and amount and amount > 0:
                amount = -amount
            if cash_effect is not None:
                amount = cash_effect
            # Open vs close: RBC doesn't say, infer by sign.
            if txn_type == "buy":
                if qty is not None:
                    if qty > 0:
                        txn_type = "option_buy_to_open"
                    elif qty < 0:
                        txn_type = "option_buy_to_close"
            elif qty is not None:
                if qty < 0:
                    txn_type = "option_sell_to_open"
                elif qty > 0:
                    txn_type = "option_sell_to_close"
            stmt.transactions.append(ParsedTxn(
                trade_date=trade_date, settle_date=None, txn_type=txn_type,
                instrument=instrument, quantity=qty, price=price,
                gross_amount=None, commission=None, other_fees=None,
                net_amount=amount, currency=currency,
                description=full, raw_line=ln,
            ))
            continue
        if (
            txn_type in {"transfer_in", "transfer_out", "journal"}
            and cash_effect in {None, 0.0} and opm
        ):
            # Both legs print the complete BCE contract and signed units;
            # the currency sections and direction notes identify the side.
            # Keep native-currency option instruments distinct.
            cp, root, ddstr, strike_s, qty_s = opm.groups()
            expiry = parse_option_expiry(ddstr)
            option_qty = parse_money(qty_s)
            if expiry is not None and option_qty is not None and option_qty != 0:
                if txn_type != "journal":
                    txn_type = "transfer_out" if option_qty < 0 else "transfer_in"
                stmt.transactions.append(ParsedTxn(
                    trade_date=trade_date, settle_date=None, txn_type=txn_type,
                    instrument=ParsedInstrument(
                        asset_type="option", symbol=root, currency=currency,
                        option_root=root, option_expiry=expiry,
                        option_strike=float(strike_s), option_type=cp,
                        option_multiplier=100,
                    ),
                    quantity=option_qty, price=None, gross_amount=None,
                    commission=None, other_fees=None, net_amount=0.0,
                    currency=currency, description=full, raw_line=ln,
                    cash_delta=0.0,
                ))
                continue
        if txn_type in {"buy", "sell"}:
            if len(nums) >= 3:
                qty = parse_money(nums[-3])
                price = parse_money(nums[-2])
                amount = parse_money(nums[-1])
                if txn_type == "buy" and amount and amount > 0:
                    amount = -amount
            elif len(nums) == 2 and cash_effect is not None:
                # Nominal-cost corporate distributions can print quantity and
                # only one other value. Geometry distinguishes a rate-column
                # value with zero cash from a cash-column amount.
                qty = parse_money(nums[0])
                if cash_effect == 0.0:
                    price = parse_money(nums[1])
                    amount = 0.0
                else:
                    amount = parse_money(nums[1])
                    if txn_type == "buy" and amount and amount > 0:
                        amount = -amount
        elif txn_type in {"dividend", "distribution", "interest_income"}:
            if nums:
                amount = parse_money(nums[-1])
                if len(nums) >= 2:
                    # Could be (rate, amount)
                    pass
        elif txn_type in {"option_expiration", "option_assignment", "option_exercise"}:
            opm = RE_RBC_OPT_TXN.search(full)
            if opm:
                cp, root, ddstr, strike_s, qty_s = opm.groups()
                expiry = parse_option_expiry(ddstr)
                instr = ParsedInstrument(
                    asset_type="option", symbol=root, currency=currency,
                    option_root=root, option_expiry=expiry, option_strike=float(strike_s),
                    option_type=cp, option_multiplier=100,
                )
                qty = parse_money(qty_s)
                stmt.transactions.append(ParsedTxn(
                    trade_date=trade_date, settle_date=None, txn_type=txn_type,
                    instrument=instr, quantity=qty, price=None,
                    gross_amount=None, commission=None, other_fees=None,
                    net_amount=None, currency=currency,
                    description=full, raw_line=ln,
                ))
                continue
        else:
            if nums:
                amount = parse_money(nums[-1])

        if security_transfer:
            qty = parse_money(nums[-1])
            amount = None
            if txn_type in {"transfer_in", "transfer_out"} and qty is not None:
                txn_type = "transfer_out" if qty < 0 else "transfer_in"

        if cash_effect is not None:
            amount = cash_effect
        if txn_type == "interest_income" and amount is not None and amount < 0:
            txn_type = "interest_expense"

        # Derive instrument from leading description tokens
        instrument = None
        if txn_type in {"buy", "sell", "dividend", "distribution",
                        "return_of_capital"} or security_transfer:
            name_change_head = (
                re.fullmatch(r"NAME CHG\s+(.+?)\s+-?\d[\d,]*-?", full,
                             flags=re.IGNORECASE)
                if txn_type == "name_change" else None
            )
            financial_tail = RE_SECURITY_FINANCIAL_TAIL.search(full)
            if name_change_head:
                # Product names can contain digits ("0-3 MONTH"); the final
                # signed unit column is the only quantity in this row shape.
                desc_only = name_change_head.group(1).strip()
            elif financial_tail:
                desc_only = full[:financial_tail.start()].strip()
            else:
                desc_only = re.split(
                    r"\s+\(?-?\$?[\d,]+(?:\.\d+)?", full, maxsplit=1,
                )[0].strip()
            if desc_only:
                # Strip leading verbs (BOUGHT/SOLD/DIVIDEND/...) so the first
                # token isn't mistaken for a ticker. Account-transfer rows
                # also lead with a TRFIN reference number; it is not part of
                # the security name.
                if security_transfer:
                    desc_only = re.sub(r"^TRFIN\d*\b\s*", "", desc_only)
                from .name_resolver import resolve_ticker, synthetic_symbol

                cleaned = strip_leading_verbs(desc_only)
                if txn_type == "name_change":
                    cleaned = re.sub(r"^NAME CHG\s+", "", cleaned, flags=re.IGNORECASE)
                instrument = None
                held = (
                    _transfer_holding_identity(stmt, cleaned, currency)
                    if security_transfer else None
                )
                if held is not None:
                    # The statement's own Asset Review pairs the transferred
                    # shares with their holding (same printed name, matching
                    # BOOK VALUE) — a stronger witness than any name-to-
                    # ticker guess, which can pick the wrong cross-listing.
                    instrument = ParsedInstrument(
                        asset_type=held.asset_type, symbol=held.symbol,
                        currency=held.currency, exchange=held.exchange,
                        name=held.name,
                        resolution_method="same_statement_transfer",
                        resolution_confidence=1.0,
                    )
                else:
                    from .name_resolver import resolve_ticker, synthetic_symbol

                    known = resolve_ticker(cleaned, currency)
                    if known is not None:
                        tkr, atype = known
                        instrument = ParsedInstrument(
                            asset_type=atype, symbol=tkr,
                            currency=currency, name=cleaned[:120],
                        )
                    else:
                        sym = synthetic_symbol(cleaned) if cleaned else "UNKNOWN"
                        instrument = ParsedInstrument(
                            asset_type="equity", symbol=sym,
                            currency=currency, name=cleaned[:120],
                            resolution_method="unresolved_printed_identity",
                            resolution_confidence=0.0,
                        )

        if (txn_type in {"buy", "sell"} and instrument is not None
                and instrument.resolution_method == "unresolved_printed_identity"
                and instrument.name):
            # Require the complete printed activity name directly beside a
            # unique holding symbol in the same currency, as for DIV REIN.
            matches = [p.instrument for p in stmt.positions
                       if p.currency == currency and p.raw_line and re.match(
                           rf"^{re.escape(instrument.name)}\s+"
                           rf"{re.escape(p.instrument.symbol)}\s+\d",
                           p.raw_line.splitlines()[0].strip(), re.IGNORECASE)]
            if len(matches) == 1:
                instrument = replace(matches[0], resolution_method="same_statement_holding",
                                     resolution_confidence=1.0)
        parsed = ParsedTxn(
            trade_date=trade_date, settle_date=None, txn_type=txn_type,
            instrument=instrument, quantity=qty, price=price,
            gross_amount=None, commission=None, other_fees=None,
            net_amount=amount, currency=currency,
            description=full, raw_line=ln,
            cash_delta=0.0 if security_transfer else None,
        )
        stmt.transactions.append(parsed)

    if pending_roc is not None:
        if pending_roc.get("kind") != "adjustment":
            stmt.transactions.append(_finish_roc(pending_roc, currency))
        else:
            stmt.quarantine.append(ParsedQuarantine(
                raw_line="\n".join([pending_roc["head"], *pending_roc["folded"]]),
                reason="notional book-cost adjustment is incomplete",
            ))
        pending_roc = None

    if cash_complete:
        for transaction in stmt.transactions:
            if (
                transaction.currency == currency
                and transaction.txn_type == "journal"
                and "DIVREIN" in transaction.raw_line.upper()
                and ("CORRECTDRIPPRICE" in transaction.raw_line.upper()
                     or "INCORRECTDRIPPRICE" in transaction.raw_line.upper())
                and transaction.trade_date < stmt.period_start
                and transaction.quantity is not None
                and transaction.net_amount is not None
            ):
                # RBC prints the signed correction pair in September's cash
                # activity even though both rows retain the August pay date.
                transaction.cash_effective_precision = "statement_period"
            reversal_as_of = re.search(
                r"\bAS\s+OF\s+(\d{1,2})/(\d{1,2})/(\d{2})\b",
                transaction.raw_line,
                re.IGNORECASE,
            )
            if (
                transaction.txn_type == "tax_withholding"
                and "REV QI TAX" in transaction.raw_line.upper()
                and reversal_as_of is not None
            ):
                # The continuation explicitly prints the effective source date.
                # Use it instead of the activity row's statement-year inference.
                month, day, short_year = map(int, reversal_as_of.groups())
                transaction.trade_date = date(2000 + short_year, month, day).isoformat()
            if (
                transaction.currency == currency
                and transaction.txn_type == "tax_withholding"
                and "REV QI TAX" in transaction.raw_line.upper()
                and transaction.net_amount is not None
                and transaction.trade_date < stmt.period_start
            ):
                transaction.cash_effective_precision = "statement_period"

    if closing is not None:
        stmt.cash_balances.append(ParsedCashBalance(
            currency=currency, opening_balance=opening,
            closing_balance=closing,
            raw_line="\n".join(cash_lines) or None,
        ))
    elif opening is not None:
        stmt.quarantine.append(ParsedQuarantine(
            raw_line="\n".join(cash_lines),
            reason="opening cash balance has no valid closing balance",
        ))
    return cash_complete


# ----------------------------------------------------------------- Parser
class RBCParser:
    NAME = "rbc"
    VERSION = "2.8.22"

    def can_handle(self, folder_name: str, first_page_text: str) -> bool:
        if folder_name == "RBC Invest Direct":
            return True
        return "RBC Direct Investing" in first_page_text

    def parse(self, pdf: PdfText) -> ParseResult:
        result = ParseResult(parser_name=self.NAME, parser_version=self.VERSION)
        page_index = PageTextIndex.from_pdf(pdf)
        text = page_index.text
        cash_effects = _layout_cash_effects(pdf)

        if _is_annual(pdf.relpath, text):
            # Emit empty annual entry to record the file
            ym = re.search(r"(20\d{2})", pdf.relpath)
            year = int(ym.group(1)) if ym else None
            acct_m = RE_ACCT_NUM.search(text)
            acct = acct_m.group(1) if acct_m else None
            if acct is None:
                # Fall back to filename: 66844715-... -> 668-44715-?-?
                fn = re.search(r"(\d{3})(\d{5})", pdf.relpath)
                if fn:
                    acct = f"{fn.group(1)}-{fn.group(2)}-?-?"
            if acct and year:
                annual_period = _parse_annual_period(text, year)
                if annual_period is None:
                    result.errors.append("could not parse annual performance period")
                    return result
                ps, pe = annual_period
                result.statements.append(ParsedStatement(
                    account=ParsedAccount(account_number=acct,
                                          account_type="Margin",
                                          base_currency="CAD"),
                    period_start=ps, period_end=pe,
                    statement_type="annual",
                    annual_performance=_parse_annual_performance(text, ps, pe),
                    page_numbers=page_index.all_pages,
                ))
            return result

        # RBC's CAD and USD blocks are scopes of one physical broker account
        # and period, not independent statements.  Preserve both blocks under
        # one ParsedStatement so persistence cannot overwrite either currency.
        statements: dict[tuple[str, str, str], ParsedStatement] = {}
        scope_state: dict[tuple[str, str, str], tuple[dict[str, str], dict[str, str]]] = {}

        # Year is in the block header line.
        for block in _split_currency_blocks(text, page_index=page_index):
            ym = re.search(r"Statement\s+(\d{4})", block.text)
            if not ym:
                continue
            year = int(ym.group(1))
            period = _parse_block_period(block.text, year)
            if not period:
                result.errors.append("could not parse period in block")
                continue
            ps, pe = period

            acct_m = RE_ACCT_NUM.search(block.text)
            if not acct_m:
                result.errors.append("could not parse account number")
                continue
            acct = acct_m.group(1).replace(" ", "")

            atype_m = RE_ACCT_TYPE.search(block.text)
            atype = atype_m.group(1).title() if atype_m else None

            key = (acct, ps, pe)
            stmt = statements.get(key)
            if stmt is None:
                stmt = ParsedStatement(
                    account=ParsedAccount(account_number=acct, account_type=atype,
                                          base_currency="CAD"),
                    period_start=ps, period_end=pe, statement_type="monthly",
                    page_numbers=block.page_numbers,
                )
                statements[key] = stmt
                scope_state[key] = ({}, {})
            else:
                stmt.page_numbers = tuple(
                    sorted(set(stmt.page_numbers) | set(block.page_numbers))
                )
            position_scopes, cash_scopes = scope_state[key]

            # Asset Review block
            ar = re.search(r"Asset Review", block.text)
            ac = re.search(r"Account Activity", block.text)
            if ar and ac and ac.start() > ar.start():
                if _parse_asset_review(block.text[ar.end():ac.start()],
                                       block.currency, stmt):
                    position_scopes[block.currency] = "complete"
                # Activity body extends until FOOTNOTES heading. The
                # "-CONTINUEDONNEXTPAGE-" markers are page footers, not
                # section terminators — we filter them out at the line level.
                tail = block.text[ac.end():]
                fn = re.search(r"\bFOOTNOTES\b", tail)
                act_body = tail[:fn.start()] if fn else tail
                if _parse_activity(
                    act_body,
                    block.currency,
                    year,
                    stmt,
                    cash_effects,
                ):
                    cash_scopes[block.currency] = "complete"
            elif ar:
                # A currency block can carry holdings with no printed activity
                # (a month with no trades in that currency); the Asset Review
                # still owns the positions scope.
                if _parse_asset_review(block.text[ar.end():], block.currency, stmt):
                    position_scopes[block.currency] = "complete"
                # No-activity months still print an opening/closing cash
                # table on the currency cover. Preserve that checkpoint;
                # otherwise the following month falsely appears to have a
                # missing cash period. Only an unchanged balance proves the
                # no-activity cash scope without a transaction section.
                cash_table = re.search(
                    r"Cash\s+Balance\s*\nACCOUNT OPENING BALANCE CLOSING BALANCE\s*\n"
                    r"TYPE[^\n]*\n((?:Margin|Cash|RRSP|TFSA|RRIF|RESP|LIRA)[^\n]*?)\s+"
                    r"(\$?\(?-?[\d,]+\.\d{2}\)?-?)\s+(\$?\(?-?[\d,]+\.\d{2}\)?-?)",
                    block.text,
                )
                if cash_table:
                    opening = parse_money(cash_table.group(2))
                    closing = parse_money(cash_table.group(3))
                    stmt.cash_balances.append(ParsedCashBalance(
                        currency=block.currency, opening_balance=opening,
                        closing_balance=closing, raw_line=cash_table.group(0),
                    ))
                    cash_scopes[block.currency] = "complete" if opening == closing else "partial"

        for key, stmt in statements.items():
            position_scopes, cash_scopes = scope_state[key]
            declare_snapshot_scopes(
                stmt,
                position_scopes=position_scopes,
                cash_scopes=cash_scopes,
            )
            result.statements.append(stmt)
        quarantine_unsupported_rows(result)
        attach_source_spans(pdf, result, parser_name=self.NAME)
        return result


register(RBCParser())
