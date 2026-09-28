from ledger.db import sqlite as sqlite_db
from ledger.identity import canonical_instrument_key
from ledger.ingest.identity_resolution import _resolve_instrument
from ledger.parsers.types import ParsedInstrument


def test_reused_ticker_generations_remain_distinct_after_bootstrap(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        old = sqlite_db.upsert_instrument(conn, asset_type="equity", symbol="ARNC",
                                         currency="USD", listing_start_date="2016-11-01")
        new = sqlite_db.upsert_instrument(conn, asset_type="equity", symbol="ARNC", currency="USD")
        assert old != new
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        assert sqlite_db.upsert_instrument(conn, asset_type="equity", symbol="ARNC",
                                           currency="USD", listing_start_date="2016-11-01") == old
        assert sqlite_db.upsert_instrument(conn, asset_type="equity", symbol="ARNC", currency="USD") == new
        assert not conn.execute("SELECT * FROM instrument_market_symbols").fetchall()


def test_arconic_generation_uses_reviewed_date_and_exact_old_name(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        for name, day, currency, expected in (
            ("ARCONIC INC", "2020-03-31", "USD", True),
            ("ARCONIC INC * -166 257.72 901.78", "2020-04-03", "USD", True),
            ("ARCONIC CORP", "2020-04-03", "USD", False),
            ("ARCONIC INC WARRANTS", "2020-04-03", "USD", False),
            ("ARCONIC INC", "2020-04-03", "CAD", False),
            ("ARCONIC INC", "2021-04-03", "USD", False),
        ):
            instrument = ParsedInstrument(asset_type="equity", symbol="UNKNOWN", currency=currency,
                                          name=name, resolution_method="unresolved_printed_identity")
            _resolve_instrument(conn, institution_code="TD_WB", instrument=instrument, as_of=day)
            assert (instrument.listing_start_date == "2016-11-01") == expected
            if name == "ARCONIC CORP":
                assert instrument.symbol == "ARNC"
                assert instrument.security_key == "security:arconic-corporation-common"


def test_reviewed_escrow_identifier_is_currency_and_name_specific(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        claim = ParsedInstrument(asset_type="equity", symbol="ESCROW_ALTABA", currency="USD",
                                 name="ESCROW-ALTABA INC", resolution_method="unresolved_printed_identity")
        assert _resolve_instrument(conn, instrument=claim, institution_code="TD_WB") == "reviewed_security_identifier"
        assert claim.symbol == "" and claim.security_key == "cusip:021ESC017"
        assert claim.market_symbol is None and claim.asset_type == "other"
        for name, currency in (("ESCROW-ALTABA INC", "CAD"),
                               ("ALTABA INC", "USD"),
                               ("ESCROW-ALTABA INC WARRANTS", "USD")):
            other = ParsedInstrument(asset_type="equity", symbol="UNKNOWN", currency=currency,
                                     name=name, resolution_method="unresolved_printed_identity")
            assert _resolve_instrument(conn, instrument=other, institution_code="TD_WB") != "reviewed_security_identifier"


def test_alcoa_printed_nyse_generations_do_not_use_a_provider_symbol(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        for name, day, generation in (("ALCOAINC-NEW", "2016-10-31", None),
                                      ("ALCOAINC *", "2016-11-04", None),
                                      ("ALCOACORP", "2016-11-04", "2016-11-01"),
                                      ("ALCOA CORP 55 -0.83 123.45", "2021-11-19", "2016-11-01")):
            instrument = ParsedInstrument(asset_type="equity", symbol="UNKNOWN", currency="USD",
                                          name=name, resolution_method="unresolved_printed_identity")
            assert _resolve_instrument(conn, institution_code="TD_WB", instrument=instrument, as_of=day) == "reviewed_listing_generation"
            assert instrument.symbol == "AA" and instrument.listing_start_date == generation
            assert instrument.market_symbol is None and instrument.exchange == "NYSE"


def test_com_dev_common_shares_do_not_absorb_temporary_entitlements(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        for name, currency, expected in (("COM DEVINTLLTD *", "CAD", True),
                                         ("COM DEVINTLLTD-TEMP", "CAD", False),
                                         ("COM DEVINTLLTD", "USD", False)):
            instrument = ParsedInstrument(asset_type="equity", symbol="UNKNOWN", currency=currency,
                                          name=name, resolution_method="unresolved_printed_identity")
            method = _resolve_instrument(conn, institution_code="TD_WB", instrument=instrument)
            assert (method == "reviewed_printed_name") == expected
            if expected:
                assert instrument.symbol == "CDV"


def test_nortel_common_identity_requires_exact_name_currency_and_date(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        for name, currency, day, accepted in (
            ("NORTELNETWORKS CORP", "CAD", "2016-01-31", True),
            ("NORTEL NETWORKS CORP", "CAD", "2022-01-31", True),
            ("NORTEL NETWORKS LIMITED", "CAD", "2022-01-31", False),
            ("NORTEL NETWORKS CORP PREFERRED", "CAD", "2022-01-31", False),
            ("NORTEL NETWORKS CORP", "USD", "2022-01-31", False),
            ("NORTEL NETWORKS CORP", "CAD", "2005-01-31", False),
        ):
            instrument = ParsedInstrument(asset_type="equity", symbol="UNKNOWN", currency=currency,
                                          name=name, resolution_method="unresolved_printed_identity")
            method = _resolve_instrument(conn, institution_code="TD_WB", instrument=instrument, as_of=day)
            assert (method == "reviewed_security_identifier") == accepted
            if accepted:
                assert instrument.symbol == "" and instrument.security_key == "cusip:656568508"
                assert instrument.market_symbol is None and not instrument.journalable


def test_battery_identifier_requires_exact_class_currency_and_date(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        for name, currency, day, accepted in (
            ("BATTERYTECHNOLOGIESINC", "CAD", "2016-01-31", True),
            ("BATTERY TECHNOLOGIES INC", "CAD", "2021-09-02", True),
            ("ADVANCED BATTERY TECHNOLOGIES INC", "CAD", "2021-09-02", False),
            ("BATTERY TECHNOLOGIES INC PREFERRED", "CAD", "2021-09-02", False),
            ("BATTERY TECHNOLOGIES", "CAD", "2021-09-02", False),
            ("BATTERY TECHNOLOGIES INC", "USD", "2021-09-02", False),
            ("BATTERY TECHNOLOGIES INC", "CAD", "2010-01-31", False),
        ):
            instrument = ParsedInstrument(asset_type="equity", symbol="UNKNOWN", currency=currency,
                                          name=name, resolution_method="unresolved_printed_identity")
            method = _resolve_instrument(conn, institution_code="TD_WB", instrument=instrument, as_of=day)
            assert (method == "reviewed_security_identifier") == accepted
            if accepted:
                assert instrument.symbol == "" and instrument.security_key == "cusip:07132T102"
                assert instrument.market_symbol is None and not instrument.journalable


def test_identifier_claims_stay_distinct_and_survive_bootstrap(tmp_path):
    path = tmp_path / "ledger.sqlite"
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        ids = []
        for code in ("CUSIP:021ESC017", "CUSIP:TEST00001"):
            ids.append(sqlite_db.upsert_instrument(
                conn, asset_type="other", symbol="", currency="USD",
                issuer_key="issuer:test", issuer_name="Test issuer",
                security_key=code, security_name="Escrow claim",
                name="Escrow claim", resolution_method="reviewed_security_identifier",
            ))
        old = sqlite_db.upsert_instrument(conn, asset_type="equity", symbol="AABA", currency="USD")
        shares = sqlite_db.upsert_instrument(
            conn, asset_type="equity", symbol="", currency="CAD",
            issuer_key="issuer:nortel-networks-corporation", issuer_name="Nortel Networks Corporation",
            security_key="cusip:656568508", security_name="Nortel Networks Corporation common shares",
            resolution_method="reviewed_security_identifier",
        )
        assert len(set([*ids, old, shares])) == 4
    sqlite_db.init_db(path)
    with sqlite_db.session(path) as conn:
        rows = conn.execute("SELECT instrument_id,instrument_key,symbol FROM instruments ORDER BY instrument_id").fetchall()
        assert len(rows) == 4
        assert rows[0]["symbol"] == rows[1]["symbol"] == ""
        assert rows[0]["instrument_key"] != rows[1]["instrument_key"]
        assert rows[2]["instrument_key"] == canonical_instrument_key(
            asset_type="equity", symbol="AABA", currency="USD")
        assert rows[3]["instrument_key"] == "ik1|EQUITY|SECURITY|CUSIP%3A656568508|CAD"
        assert not conn.execute("SELECT * FROM instrument_market_symbols").fetchall()
