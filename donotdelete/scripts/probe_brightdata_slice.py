"""Run the existing collector CLI with a bounded Bright Data fetch integration.

All data, locks, logs and raw responses go into a NEW debug directory. This
does not run cron's git/pip/push wrapper. Credentials stay outside the repo.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import os
import sys
import tempfile
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fast_flights.integrations.base import FetchIntegration
from scraper import adapter, cli, pipeline, validator
from scraper.config import load


def page_url(query) -> str:
    """Use typed IATA entities and the public one-way search-page envelope.

    These protobuf fields were verified against Google's own browser URL.
    No session tokens or challenge headers are generated or replayed.
    """
    if len(query.flight_data) != 1 or query.trip != 2:
        raise ValueError("Debug transport supports a single one-way leg only")
    proto = query.pb()
    for segment in proto.data:
        segment.from_airport.MergeFromString(b'\x08\x01')
        segment.to_airport.MergeFromString(b'\x08\x01')
    proto.MergeFromString(b'\x08\x1c\x10\x02\x70\x01')
    token = base64.urlsafe_b64encode(proto.SerializeToString()).decode().rstrip('=')
    return 'https://www.google.com/travel/flights/search?' + urlencode({
        'tfs': token, 'hl': 'en', 'curr': query.currency,
    })


def validate_itineraries(query, flights) -> None:
    leg = query.flight_data[0]
    expected = datetime.strptime(leg.date, '%Y-%m-%d').date()
    for flight in flights:
        legs = flight.flights
        if (not legs or legs[0].from_airport.code != leg.from_airport.airport
                or legs[-1].to_airport.code != leg.to_airport.airport
                or list(legs[0].departure.date) != [expected.year, expected.month, expected.day]):
            raise adapter.InvalidFlightResponse('Returned itinerary does not match requested route/date')
        if any(a.to_airport.code != b.from_airport.code for a, b in zip(legs, legs[1:])):
            raise adapter.InvalidFlightResponse('Returned itinerary has disconnected legs')


def write_private(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


class BoundedFetch(FetchIntegration):
    def __init__(self, account, output: Path, max_requests: int):
        self.account = account
        self.output = output
        self.max_requests = max_requests
        self.count = 0
        self.records = []

    def fetch_html(self, query, /):
        if self.count >= self.max_requests:
            raise adapter.AdapterError('Debug request budget exhausted')
        if query.currency != 'INR' or query.seat != 1 or list(query.passengers) != [1]:
            raise adapter.AdapterError('Proof requires INR/economy/one adult')
        url = page_url(query)
        self.count += 1
        record = {'request': self.count, 'account': self.account['name'],
                  'requested_at': datetime.now(timezone.utc).isoformat(),
                  'origin': query.flight_data[0].from_airport.airport,
                  'destination': query.flight_data[0].to_airport.airport,
                  'departure_date': query.flight_data[0].date,
                  'currency': 'INR', 'cabin': 'economy', 'adults': 1}
        self.records.append(record)
        # Reserve before sending. Even a crash/timeout remains counted.
        write_private(self.output / f'request-{self.count:03d}.json', json.dumps(record).encode())
        body = json.dumps({'zone': self.account['zone'], 'url': url, 'format': 'raw'}).encode()
        request = Request('https://api.brightdata.com/request', data=body, headers={
            'Authorization': 'Bearer ' + self.account['api_key'], 'Content-Type': 'application/json',
        })
        started = time.monotonic()
        try:
            with urlopen(request, timeout=25) as response:
                record['http_status'] = response.status
                raw = response.read(15_000_001)
        except HTTPError as exc:
            record['http_status'] = exc.code
            raise adapter.AdapterError(f'Bright Data HTTP {exc.code}') from None
        except (URLError, TimeoutError):
            raise adapter.AdapterError('Bright Data network request failed') from None
        finally:
            record['elapsed_seconds'] = round(time.monotonic() - started, 2)
        if len(raw) > 15_000_000:
            raise adapter.InvalidFlightResponse('Response exceeds 15 MB debug limit')
        write_private(self.output / f'response-{self.count:03d}.html', raw)
        record['html_sha256'] = hashlib.sha256(raw).hexdigest()
        return raw.decode('utf-8')


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--credentials', type=Path, default=Path('/root/.config/pml-flight-debug/brightdata.json'))
    args.add_argument('--account', default='account_1')
    args.add_argument('--max-requests', type=int, default=6)
    args.add_argument('collector_args', nargs=argparse.REMAINDER)
    opt = args.parse_args()
    if not 1 <= opt.max_requests <= 300:
        args.error('max-requests must be between 1 and 300')
    supplied = opt.collector_args
    if supplied[:1] == ['--']:
        supplied = supplied[1:]
    if any(s.split('=')[0] in ('--base-dir', '--config') for s in supplied):
        args.error('The debug runner owns all output/config paths')
    account = next(a for a in json.loads(opt.credentials.read_text())['accounts'] if a['name'] == opt.account)
    if not account.get('api_key'):
        args.error('Selected account has no configured API key')
    output = Path(tempfile.mkdtemp(prefix='pml-brightdata-proof-'))
    os.chmod(output, 0o700)
    source = Path(__file__).resolve().parents[1] / 'config/scraper.yaml'
    (output/'config').mkdir()
    import yaml
    config = yaml.safe_load(source.read_text())
    # This legacy proof harness injects the fetcher itself. The native adapter
    # has separate regression/live checks and must not be injected twice.
    config['fetch_provider'] = 'direct'
    (output/'config/scraper.yaml').write_text(yaml.safe_dump(config))
    # Eliminate inherited environment overrides; use the checked-in settings.
    env = {k: v for k, v in os.environ.items() if not k.startswith('SCRAPER_')}
    fetch = BoundedFetch(account, output, opt.max_requests)
    import fast_flights
    original_get = fast_flights.get_flights
    original_run = pipeline.run
    summary = {}

    def integrated_get(query):
        result = original_get(query, integration=fetch)
        validate_itineraries(query, result)
        record = fetch.records[-1]
        record.update(parsed_flights=len(result), priced_flights=sum(bool(f.price) for f in result),
                      route_date_match=True)
        return result

    def tracked_run(*a, **kw):
        run_summary, csv_path = original_run(*a, **kw)
        summary.update(asdict(run_summary))
        summary['csv_path'] = str(csv_path)
        return run_summary, csv_path

    print(json.dumps({'debug_output': str(output), 'request_limit': opt.max_requests}), flush=True)
    code = 5
    try:
        with patch.dict(os.environ, env, clear=True), patch.object(fast_flights, 'get_flights', integrated_get), patch.object(pipeline, 'run', tracked_run):
            code = cli.main(['--base-dir', str(output), *supplied])
        config = load(base_dir=output)
        rows = []
        for file in (output/'data').glob('*.csv'):
            with file.open() as stream:
                rows.extend(csv.DictReader(stream))
        invalid = [reason for row in rows for ok, reason in [validator.validate_row(
            row, min_price_inr=config.min_plausible_price_inr,
            max_price_inr=config.max_plausible_price_inr)] if not ok]
        summary.update(csv_rows=len(rows), invalid_csv_rows=len(invalid))
        if invalid:
            code = 5
    finally:
        report = {'kind': 'isolated live debug collection; unpublished', 'exit_code': code,
                  'requests_sent': fetch.count, 'requests': fetch.records, 'summary': summary}
        write_private(output/'report.json', json.dumps(report, indent=2).encode())
        print(json.dumps(report, indent=2), flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
