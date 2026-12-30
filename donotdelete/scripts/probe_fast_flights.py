"""Inspect one fast-flights response without running the scraper or writing data.

Run with the existing scraper venv from this checkout. Use --capture-html to
save a failed response for offline inspection; the file is created mode 0600.
The default output contains only response shape and parser diagnostics.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fast_flights import FlightQuery, Passengers, create_filter
from fast_flights.fetcher import URL
from fast_flights import parser as flight_parser
from primp import Client
from selectolax.lexbor import LexborHTMLParser

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scraper import adapter


def inspect_html(html: str) -> dict[str, object]:
    doc = LexborHTMLParser(html)
    script = doc.css_first(r"script.ds\:1")
    title = doc.css_first("title")
    result: dict[str, object] = {
        "html_bytes": len(html.encode("utf-8")),
        "title": title.text()[:120] if title else None,
        "script_count": len(doc.css("script")),
        "has_ds1_script": script is not None,
        "has_consent_word": "consent" in html.lower(),
        "has_captcha_word": "captcha" in html.lower(),
    }
    if script is not None:
        js = script.text()
        result["ds1_bytes"] = len(js.encode("utf-8"))
        result["has_data_marker"] = "data:" in js
        if "data:" in js:
            try:
                payload = json.loads(js.split("data:", 1)[1].rsplit(",", 1)[0])
                result["payload_type"] = type(payload).__name__
                result["payload_length"] = len(payload) if isinstance(payload, list) else None
                flights_root = payload[3][0]
                result["flights_root_type"] = type(flights_root).__name__
                result["flights_root_length"] = len(flights_root) if isinstance(flights_root, list) else None
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                result["payload_shape_error"] = f"{type(exc).__name__}: {exc}"

    adapter._install_parser_patch()
    try:
        flights = flight_parser.parse(html)
        result["parsed_flights"] = len(flights)
        result["priced_flights"] = sum(bool(getattr(f, "price", None)) for f in flights)
    except Exception as exc:  # noqa: BLE001 - diagnostic of the actual failure
        result["parse_error"] = f"{type(exc).__name__}: {exc}"
        result["parse_frames"] = [
            f"{frame.name}:{frame.lineno}" for frame in traceback.extract_tb(exc.__traceback__)
        ]
    return result


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--origin", default="BOM")
    args.add_argument("--destination", default="DEL")
    args.add_argument("--days-out", type=int, default=7)
    args.add_argument("--input-html", type=Path, help="Inspect a saved page without a request")
    args.add_argument("--capture-html", type=Path, help="Save the fetched HTML (new file only, mode 0600)")
    opt = args.parse_args()

    if opt.input_html:
        html = opt.input_html.read_text(encoding="utf-8")
        report: dict[str, object] = {"source": "saved_html"}
    else:
        day = (datetime.now(timezone.utc) + timedelta(days=opt.days_out)).strftime("%Y-%m-%d")
        query = create_filter(
            flights=[FlightQuery(date=day, from_airport=opt.origin, to_airport=opt.destination)],
            seat="economy", trip="one-way", passengers=Passengers(adults=1), currency="INR",
        )
        client = Client(
            impersonate="chrome_145", impersonate_os="macos", referer=True,
            proxy=None, cookie_store=True,
        )
        signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("30s probe limit")))
        signal.alarm(30)
        try:
            response = client.get(URL, params=query.params())
            html = response.text
        except Exception as exc:  # noqa: BLE001 - report network failure without touching data
            print(json.dumps({"request_error": f"{type(exc).__name__}: {exc}"}, indent=2))
            return
        finally:
            signal.alarm(0)
        location = urlsplit(str(response.url))
        report = {
            "source": "one_live_request",
            "route": f"{opt.origin}->{opt.destination}",
            "departure_date": day,
            "status_code": response.status_code,
            "final_host": location.hostname,
            "final_path": location.path,
        }
        if opt.capture_html:
            fd = os.open(opt.capture_html, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.write(html)
            report["captured_html"] = str(opt.capture_html)

    report.update(inspect_html(html))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
