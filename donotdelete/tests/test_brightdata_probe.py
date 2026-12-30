"""Offline safety and query correctness for the isolated API proof."""
import base64
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
from urllib.parse import parse_qs, urlsplit

import pytest

from scraper.adapter import AdapterError, InvalidFlightResponse


@pytest.fixture
def probe():
    path = Path(__file__).parents[1] / 'scripts/probe_brightdata_slice.py'
    spec = importlib.util.spec_from_file_location('brightdata_probe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def query():
    ff = pytest.importorskip('fast_flights')
    return ff.create_filter(flights=[ff.FlightQuery(date='2027-01-06', from_airport='BOM', to_airport='DEL')],
                            trip='one-way', seat='economy', passengers=ff.Passengers(adults=1), currency='INR')


def test_url_preserves_query_without_mutation(probe, query):
    original = query.to_bytes()
    params = parse_qs(urlsplit(probe.page_url(query)).query)
    from fast_flights.pb.flights_pb2 import Info
    token = params['tfs'][0]
    proto = Info.FromString(base64.urlsafe_b64decode(token + '=' * (-len(token) % 4)))
    assert proto.data[0].date == '2027-01-06'
    assert proto.data[0].from_airport.airport == 'BOM'
    assert proto.data[0].to_airport.airport == 'DEL'
    assert proto.trip == 2 and proto.seat == 1 and list(proto.passengers) == [1]
    assert params['curr'] == ['INR'] and params['hl'] == ['en']
    assert query.to_bytes() == original


def test_budget_is_reserved_before_network_and_cannot_overrun(probe, query, tmp_path, monkeypatch):
    def fail(*a, **kw):
        raise probe.URLError('network unavailable')
    monkeypatch.setattr(probe, 'urlopen', fail)
    fetch = probe.BoundedFetch({'name':'test', 'zone':'test', 'api_key':'dummy'}, tmp_path, 1)
    with pytest.raises(AdapterError, match='network'):
        fetch.fetch_html(query)
    assert fetch.count == 1
    assert (tmp_path/'request-001.json').exists()
    with pytest.raises(AdapterError, match='budget'):
        fetch.fetch_html(query)
    assert fetch.count == 1


@pytest.mark.parametrize('origin,destination,date', [
    ('DEL', 'BOM', [2027,1,6]), ('BOM', 'BLR', [2027,1,6]), ('BOM','DEL',[2027,1,7]),
])
def test_wrong_itinerary_rejected(probe, query, origin, destination, date):
    flight = NS(flights=[NS(from_airport=NS(code=origin), to_airport=NS(code=destination), departure=NS(date=date))])
    with pytest.raises(InvalidFlightResponse):
        probe.validate_itineraries(query, [flight])


def test_private_capture_never_overwrites(probe, tmp_path):
    path = tmp_path/'capture'
    probe.write_private(path, b'original')
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        probe.write_private(path, b'overwrite')
    assert path.read_bytes() == b'original'
