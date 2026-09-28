from ledger.ingest.reconcile import _security_name_words
from ledger.parsers.name_resolver import resolve_ticker


def test_halliburton_name_uses_same_account_printed_tax_symbol():
    assert resolve_ticker("HALLIBURTON CO", "USD") == ("HAL", "equity")


def test_td_assigned_ieps_delivered_name_uses_printed_option_root():
    assert resolve_ticker("ICAHN ENTERPRISES LPU AS", "USD") == ("IEP", "equity")
    assert resolve_ticker("ICAHN ENTERPRISES LPU", "CAD") is None


def test_cibc_woodside_adr_class_uses_same_statement_printed_symbol():
    printed = "WOODSIDE ENERGY GROUP LTD AMERICAN DEPOSITARY SHARES ECH"
    assert resolve_ticker(printed, "USD") == ("WDS", "equity")
    assert resolve_ticker(printed, "CAD") is None


def test_historical_names_use_printed_account_symbols_in_native_currency():
    assert resolve_ticker("BOARDWALK REAL ESTATE INVT", "CAD") == ("BEI.UN", "equity")
    assert resolve_ticker("BOARDWALK REAL ESTATE INVT", "USD") is None
    assert resolve_ticker("YAHOO INC *", "USD") == ("YHOO", "equity")
    assert resolve_ticker("YAHOO INC *", "CAD") is None


def test_wrapped_share_class_and_recent_exercised_trade_names():
    assert resolve_ticker("ROGERS COMMUNICATIONS INC 0.50 1,000.00 | CL B NON-VTG", "CAD") == ("RCI.B", "equity")
    assert resolve_ticker("ROGERS COMMUNICATIONS INC", "CAD") is None
    assert resolve_ticker("CARVANA CO CL-A AS OF", "USD") == ("CVNA", "equity")
    assert resolve_ticker("CARVANA CO CL-A", "CAD") is None


def test_journaled_ethereum_usd_units_require_printed_class():
    assert resolve_ticker("CIGALAXYETHEREUMETF | ETFUNITUSD", "CAD") == ("ETHX.U", "etf")
    assert resolve_ticker("CIGALAXYETHEREUMETF | ETFUNITUSD", "USD") == ("ETHX.U", "etf")
    assert resolve_ticker("CIGALAXYETHEREUMETF", "USD") is None


def test_cibc_fund_name_truncation_and_notes_preserve_holding_match():
    assert _security_name_words(
        "CIBC DIVIDEND GROWT CLASS F REINVESTED DIV @ 13.1115"
    ) == _security_name_words("CIBC DIVIDEND GROWTH FUND CLASS F")
    assert resolve_ticker("INTERNATIONAL PAPER CO", "USD") == ("IP", "equity")
    assert resolve_ticker("INTERNATIONAL PAPER CO", "CAD") is None


def test_cibc_merger_surrender_note_preserves_nova_holding_match():
    assert _security_name_words(
        "NOVA RTY CORP COM SHRS SURRENDERED - MERGER"
    ) == _security_name_words("NOVA RTY CORP COM 2,500 $4,361.95 1.550 $3,875.00")


def test_rbc_wrapped_etf_name_excludes_transfer_and_execution_notes():
    name = _security_name_words("ISHARES MSCI SINGAPORE ETF")
    assert _security_name_words(
        "TFR OUT ISHARES INC 1,000- | ISHARES MSCI SINGAPORE ETF | "
        "ACCOUNT TRANSFER | MARKET VALUE 19180.00 | TO ACCOUNT 669-28036-27"
    ) == name
    assert _security_name_words(
        "TRFIN146 ISHARES INC 1,000 | ISHARES MSCI SINGAPORE ETF | "
        "ACCOUNT TRANSFER | MARKET VALUE 19180.00 | FROM ACCOUNT 670-27469-23"
    ) == name
    assert _security_name_words(
        "BOUGHT ISHARES INC 500 58.087 29,053.45 | ISHARES MSCI MEXICO ETF | "
        "UNSOLICITED | AVG PRICE SHOWN-DETAILS ON REQ"
    ) == _security_name_words("ISHARES MSCI MEXICO ETF")


def test_dual_listed_security_names_resolve_in_native_currency():
    assert resolve_ticker("BARRICK MINING CORP", "CAD") == ("ABX", "equity")
    assert resolve_ticker("CAMECO CORP", "CAD") == ("CCO", "equity")
    assert resolve_ticker("CAMECO CORP", "USD") == ("CCJ", "equity")
    assert resolve_ticker("NEWMONT CORPORATION", "CAD") == ("NGT", "equity")
    assert resolve_ticker("NEWMONT CORPORATION", "USD") == ("NEM", "equity")


def test_barrick_rename_name_selects_the_usd_identity_of_that_era():
    # The May 9, 2025 rename (Barrick Gold Corp -> Barrick Mining Corp)
    # moved the NYSE ticker GOLD -> B while the TSX listing stayed ABX. The
    # printed name dates a row to one side of the rename, so each name must
    # resolve to the USD identity the holdings snapshots use on that side:
    # GOLD before the effective date, B after. CAD keeps ABX throughout.
    assert resolve_ticker("BARRICK GOLD CORP", "USD") == ("GOLD", "equity")
    assert resolve_ticker("BARRICK GOLD CORP", "CAD") == ("ABX", "equity")
    assert resolve_ticker("BARRICK MNG CORP", "CAD") == ("ABX", "equity")
    assert resolve_ticker("BARRICK MNG CORP", "USD") == ("B", "equity")
    assert resolve_ticker("BARRICK MINING CORP", "USD") == ("B", "equity")


def test_td_abbreviated_tbill_names_resolve_to_ubil_u():
    # TD WebBroker prints the 0-3 Month U.S. T-Bill ETF in an abbreviated
    # form the spelled-out entries do not match, including the May 2024
    # Horizons->Global X rename pair: the converted-symbol row keeps the
    # legacy Horizons name with TD's "-*" marker, the successor row prints
    # "GLB X ... TBILL-A". The ticker survived the rename unchanged, so both
    # printed names are the same USD-units identity (UBIL.U).
    assert resolve_ticker("HORIZONS 0-3M US TB ETF-*", "USD") == ("UBIL.U", "etf")
    assert resolve_ticker("HORIZONS 0-3M US TB ETF-A", "USD") == ("UBIL.U", "etf")
    assert resolve_ticker("GLB X 0-3M US TBILL-A ETF", "USD") == ("UBIL.U", "etf")
    # The DLR.U shorthand is a different fund and must not be captured.
    assert resolve_ticker("GLB X US DOLL CURR", "USD") == ("DLR.U", "etf")
