"""Opt-in Google Flights HTML transport with durable, conservative quotas.

Credentials and quota state must live outside Git. Each account's allowance
must be verified for the current UTC month, or explicitly authorized by the
operator as a recurring monthly allowance. No implicit renewal by default.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import sqlite3
import stat
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fast_flights.integrations.base import FetchIntegration
from selectolax.lexbor import LexborHTMLParser

from .adapter import AdapterError, InvalidFlightResponse

log = logging.getLogger('brightdata')


class QuotaUnavailable(AdapterError):
    """No verified free allowance remains; no network request was sent."""


def page_url(query) -> str:
    if len(query.flight_data) != 1 or query.trip != 2:
        raise AdapterError('Bright Data transport supports a single one-way leg')
    proto = query.pb()
    for segment in proto.data:
        segment.from_airport.MergeFromString(b'\x08\x01')
        segment.to_airport.MergeFromString(b'\x08\x01')
    # Public search-page constants, observed in Google's own browser URL.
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
            raise InvalidFlightResponse('Returned itinerary does not match requested route/date')
        if any(a.to_airport.code != b.from_airport.code for a, b in zip(legs, legs[1:])):
            raise InvalidFlightResponse('Returned itinerary has disconnected legs')


def read_accounts(path: Path) -> list[dict]:
    try:
        mode = path.stat()
        if not stat.S_ISREG(mode.st_mode) or mode.st_mode & 0o077:
            raise AdapterError('Bright Data credential file must be private (mode 0600)')
        accounts = json.loads(path.read_text())['accounts']
        configured = [a for a in accounts if a.get('api_key')]
        names, keys = set(), set()
        for account in configured:
            name, key = account['name'], account['api_key']
            if not isinstance(name, str) or not name or not isinstance(key, str):
                raise ValueError
            if not re.fullmatch(r'[A-Za-z0-9._-]+', key):
                raise ValueError
            if name in names or key in keys or not account.get('zone'):
                raise ValueError
            names.add(name)
            keys.add(key)
            limit = account.get('monthly_limit', 0)
            initial = account.get('initial_requests', 0)
            if type(limit) is not int or type(initial) is not int or not 0 <= initial <= limit <= 4900:
                raise ValueError
            policy = account.get('renewal_policy', 'manual')
            if policy not in ('manual', 'operator_assumed_monthly_free'):
                raise ValueError
            if policy == 'operator_assumed_monthly_free':
                if type(account.get('monthly_credit_assumption')) is not int or account['monthly_credit_assumption'] != 5000:
                    raise ValueError
                datetime.strptime(account['verified_month'], '%Y-%m')
        return configured
    except AdapterError:
        raise
    except (OSError, ValueError, TypeError, KeyError):
        raise AdapterError('Invalid or unavailable Bright Data credentials/quota configuration') from None


def reserve_account(accounts: list[dict], database: Path, *, month: str | None = None) -> dict:
    """Atomically reserve one request before sending; never refund uncertain calls.

    The DB persists across processes, crashes and API-key rotation. Round-robin
    selection uses last reservation sequence. Credentials are not stored in DB.
    """
    month = month or datetime.now(timezone.utc).strftime('%Y-%m')
    eligible = [a for a in accounts if a.get('verified_month') == month or (
        a.get('renewal_policy') == 'operator_assumed_monthly_free'
        and a.get('monthly_credit_assumption') == 5000
        and isinstance(a.get('verified_month'), str)
        and re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])', a['verified_month'])
        and a['verified_month'] < month
    )]
    if not eligible:
        raise QuotaUnavailable('No Bright Data allowance verified for the current month')
    database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = database.with_suffix(database.suffix + '.initialized')
    if marker.exists() and (not database.exists() or database.stat().st_size == 0):
        raise QuotaUnavailable('Bright Data quota ledger is missing; restore it rather than reset usage')
    # Creating an empty ledger beside an existing one is not a recovery method.
    # Callers use a fixed path, backed up with the deployment's runtime state.
    fd = os.open(database, os.O_WRONLY | os.O_CREAT, 0o600)
    os.close(fd)
    os.chmod(database, 0o600)
    try:
        with sqlite3.connect(database, timeout=5) as conn:
            conn.execute('PRAGMA synchronous=FULL')
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('CREATE TABLE IF NOT EXISTS usage (month TEXT, account TEXT, used INTEGER NOT NULL, last_seq INTEGER NOT NULL, PRIMARY KEY(month, account))')
            for account in eligible:
                # Carry confirmed initial consumption only into its own month.
                # Explicit recurring authorization starts a new month's count
                # at zero; reopening or changing keys never resets that count.
                initial = account.get('initial_requests', 0) if account.get('verified_month') == month else 0
                conn.execute('INSERT OR IGNORE INTO usage VALUES (?, ?, ?, 0)',
                             (month, account['name'], initial))
            choices = []
            for account in eligible:
                used, sequence = conn.execute('SELECT used,last_seq FROM usage WHERE month=? AND account=?',
                                              (month, account['name'])).fetchone()
                if used < account['monthly_limit']:
                    choices.append((sequence, account['name'], account))
            if not choices:
                raise QuotaUnavailable('Verified Bright Data free request budgets are exhausted')
            selected = min(choices, key=lambda item: item[:2])[2]
            seq = conn.execute('SELECT COALESCE(MAX(last_seq),0)+1 FROM usage').fetchone()[0]
            conn.execute('UPDATE usage SET used=used+1,last_seq=? WHERE month=? AND account=?',
                         (seq, month, selected['name']))
        marker_fd = os.open(marker, os.O_WRONLY | os.O_CREAT, 0o600)
        os.close(marker_fd)
        return selected
    except sqlite3.Error:
        raise QuotaUnavailable('Bright Data quota ledger unavailable; refusing uncounted requests') from None


class BrightDataFetch(FetchIntegration):
    def __init__(self, credentials: Path, database: Path, timeout: int):
        self.credentials, self.database = credentials, database
        self.timeout = max(1, min(timeout, 25))

    def fetch_html(self, query, /):
        if query.currency != 'INR' or query.seat != 1 or list(query.passengers) != [1]:
            raise AdapterError('Bright Data collector supports INR/economy/one adult')
        url = page_url(query)
        account = reserve_account(read_accounts(self.credentials), self.database)
        log.info('Bright Data request reserved: account=%s zone=%s route=%s→%s date=%s',
                 account['name'], account['zone'], query.flight_data[0].from_airport.airport,
                 query.flight_data[0].to_airport.airport, query.flight_data[0].date)
        request = Request('https://api.brightdata.com/request', data=json.dumps({
            'zone': account['zone'], 'url': url, 'format': 'raw',
        }).encode(), headers={'Authorization': 'Bearer ' + account['api_key'], 'Content-Type': 'application/json'})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read(15_000_001)
        except HTTPError as exc:
            raise AdapterError(f'Bright Data HTTP {exc.code}') from None
        except (URLError, TimeoutError):
            raise AdapterError('Bright Data network request failed') from None
        if len(raw) > 15_000_000:
            raise InvalidFlightResponse('Bright Data response exceeds 15 MB')
        html = raw.decode('utf-8')
        doc = LexborHTMLParser(html)
        if not doc.css_first(r'script.ds\:1'):
            raise InvalidFlightResponse('Bright Data returned no Google Flights payload')
        body = doc.body.text(separator=' ', strip=True) if doc.body else ''
        if not re.search(r'Currency\s*INR\b', body) or 'Economy' not in body or '1 adult' not in body:
            raise InvalidFlightResponse('Returned page does not confirm INR/economy/one adult')
        return html


def search(query, credentials: Path, database: Path, timeout: int):
    from fast_flights import get_flights
    flights = get_flights(query, integration=BrightDataFetch(credentials, database, timeout))
    validate_itineraries(query, flights)
    # Empty pages lack itinerary identity checks. Do not label them NoFlights
    # until the request identity in Google's empty-page payload is verified.
    if not flights:
        raise InvalidFlightResponse('Bright Data returned an empty result without verifiable itinerary identity')
    log.info('Bright Data accepted %d itineraries for %s→%s on %s', len(flights),
             query.flight_data[0].from_airport.airport, query.flight_data[0].to_airport.airport,
             query.flight_data[0].date)
    return flights
