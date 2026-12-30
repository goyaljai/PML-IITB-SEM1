"""Response failures must never become synthetic NoFlights observations.

Use the installed library's real models/parser and synthetic, credential-free
payloads. No network calls or production files are involved.
"""

import csv
import json

import pytest

from scraper import adapter, pipeline


@pytest.fixture
def patched_parser(monkeypatch):
    parser = pytest.importorskip("fast_flights.parser")
    # Restore the real function after each test, including its source fingerprint.
    monkeypatch.setattr(parser, "parse_js", parser.parse_js)
    monkeypatch.setattr(adapter, "_PARSER_PATCHED", False)
    adapter._install_parser_patch()
    assert parser.parse_js.__name__ == "_resilient_parse_js"
    return parser


def script(payload):
    return "AF_initDataCallback({key:'ds:1',data:" + json.dumps(payload) + ",sideChannel:{}});"


def payload_with(entries):
    return [None, None, None, [entries], None, None, None, [None, [[], []]]]


def good_entry():
    leg = [None] * 22
    leg[3:7] = ["BOM", "Mumbai", "Delhi", "DEL"]
    leg[8], leg[10], leg[11], leg[17] = [18, 15], [20, 25], 130, "Airbus A320"
    leg[20], leg[21] = [2027, 1, 6], [2027, 1, 6]
    flight = [None] * 23
    flight[:3] = ["nonstop", ["Test airline"], [leg]]
    flight[22] = [None] * 7 + [80000, 100000]
    return [flight, [[None, 6093]]]


@pytest.mark.parametrize("payload", [
    # Observed generic-page shape: two top-level elements, no fare list.
    [[None, None, 0, "redacted"], [[8, None]]],
    None, {}, [], [None] * 4, [None, None, None, []],
    [None, None, None, ["unexpected"]],
])
def test_unrecognized_payload_is_error(patched_parser, payload):
    with pytest.raises(adapter.InvalidFlightResponse):
        patched_parser.parse_js(script(payload))


@pytest.mark.parametrize("js", [
    "AF_initDataCallback({key:'ds:1'});",
    "data:not-json,end",
    "data:null,errorHasStatus: true,end",
    "data:null,errorHasStatus:true,end",
])
def test_missing_invalid_or_service_error_is_not_empty(patched_parser, js):
    with pytest.raises(adapter.InvalidFlightResponse):
        patched_parser.parse_js(js)


def test_all_malformed_entries_is_error(patched_parser):
    with pytest.raises(adapter.InvalidFlightResponse, match="none could be parsed"):
        patched_parser.parse_js(script(payload_with([[], [None, []]])))


def test_mixed_entries_preserve_good_fares(patched_parser):
    flights = patched_parser.parse_js(script(payload_with([[], good_entry()])))
    assert len(flights) == 1
    flight = adapter._normalize(flights[0])
    assert flight.price == 6093
    assert flight.departure_dt.isoformat() == "2027-01-06T18:15:00"
    assert flight.duration_mins == 130
    assert flight.co2_g == 80000
    assert flights[0].flights[0].from_airport.code == "BOM"
    assert flights[0].flights[-1].to_airport.code == "DEL"


@pytest.mark.parametrize("offer", [[], [None, None]])
def test_unavailable_prices_are_errors_not_zero_fares(patched_parser, offer):
    entry = good_entry()
    entry[1][0] = offer
    with pytest.raises(adapter.InvalidFlightResponse, match="prices unavailable"):
        patched_parser.parse_js(script(payload_with([entry])))


def test_unpriced_itineraries_do_not_discard_available_prices(patched_parser):
    unpriced = good_entry()
    unpriced[1][0] = []
    flights = patched_parser.parse_js(script(payload_with([unpriced, good_entry()])))
    assert len(flights) == 1
    assert adapter._normalize(flights[0]).price == 6093


def test_google_omitted_zero_hour_is_midnight(patched_parser):
    entry=good_entry()
    entry[0][2][0][8]=[None,45]
    entry[0][2][0][10]=[2,25]
    flights=patched_parser.parse_js(script(payload_with([entry])))
    normalized=adapter._normalize(flights[0])
    assert normalized.departure_dt.isoformat()=='2027-01-06T00:45:00'
    assert normalized.arrival_dt.isoformat()=='2027-01-06T02:25:00'


def test_top_flights_are_included_before_other_flights(patched_parser):
    top, other = good_entry(), good_entry()
    top[1][0][1], other[1][0][1] = 7000, 6093
    payload = payload_with([other])
    payload[2] = [[top]]
    flights = patched_parser.parse_js(script(payload))
    # Best ordering is Google's, not the cheapest-first ordering.
    assert [flight.price for flight in flights] == [7000, 6093]


@pytest.mark.parametrize("other_group", [None, [None], [[]]])
def test_top_only_response_is_not_no_flights(patched_parser, other_group):
    payload = payload_with([])
    payload[2], payload[3] = [[good_entry()]], other_group
    assert len(patched_parser.parse_js(script(payload))) == 1


def test_bad_top_group_does_not_silently_change_best_flight(patched_parser):
    payload = payload_with([good_entry()])
    payload[2] = "unknown format"
    with pytest.raises(adapter.InvalidFlightResponse):
        patched_parser.parse_js(script(payload))


@pytest.mark.parametrize("entries", [None, []])
def test_recognized_empty_list_preserves_existing_behavior(patched_parser, entries):
    assert patched_parser.parse_js(script(payload_with(entries))) == []


@pytest.mark.parametrize("content", [
    "<html><title>Generic page</title></html>",
    '<script class="ds:1">' + script([[None], []]) + '</script>',
    '<script class="ds:1">' + script(payload_with([[]])) + '</script>',
])
def test_response_failure_writes_no_csv_observation(patched_parser, monkeypatch, fake_config, content):
    import fast_flights.fetcher as fetcher

    monkeypatch.setattr(fetcher, "fetch_flights_html", lambda *a, **k: content)
    summary, output = pipeline.run(
        fake_config, run_id="invalid-response", routes_override=[("BOM", "DEL")],
        days_out_override=[7], sleep_fn=lambda _: None,
    )
    assert summary.attempted == summary.errored == 1
    assert summary.no_flights == summary.with_fares == 0
    if output.exists():
        with output.open() as stream:
            assert list(csv.DictReader(stream)) == []
