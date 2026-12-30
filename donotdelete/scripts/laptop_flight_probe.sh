#!/usr/bin/env bash
# One request with the VPS library versions, in a disposable virtualenv.
# No API keys, collector invocation, output CSVs, or system package changes.
set -euo pipefail
pml_probe_dir=$(mktemp -d "${TMPDIR:-/tmp}/pml-flight-probe.XXXXXX")
trap 'rm -rf -- "$pml_probe_dir"' EXIT
python3 -m venv "$pml_probe_dir/venv"
"$pml_probe_dir/venv/bin/python" -m pip install --quiet fast-flights==3.1.0 primp==1.3.1 typing_extensions==4.16.0
"$pml_probe_dir/venv/bin/python" -B - <<'PY'
import json
from urllib.parse import urlsplit
from fast_flights import FlightQuery, Passengers, create_filter
from primp import Client
from selectolax.lexbor import LexborHTMLParser

query = create_filter(
    flights=[FlightQuery(date="2027-01-06", from_airport="BOM", to_airport="DEL")],
    trip="one-way", seat="economy", passengers=Passengers(adults=1), currency="INR",
)
try:
    response = Client(impersonate="chrome_145", impersonate_os="macos",
                      referer=True, cookie_store=True, timeout=30).get(
        "https://www.google.com/travel/flights", params=query.params())
    location = urlsplit(str(response.url))
    doc = LexborHTMLParser(response.text)
    script = doc.css_first(r"script.ds\:1")
    title = doc.css_first("title")
    report = dict(status=response.status_code, host=location.hostname, path=location.path,
                  title=title.text()[:120] if title else None, has_ds1=script is not None)
    if script:
        try:
            payload = json.loads(script.text().split("data:", 1)[1].rsplit(",", 1)[0])
            report["payload_length"] = len(payload)
            report["flight_count"] = len(payload[3][0]) if payload[3][0] is not None else 0
        except (IndexError, ValueError, TypeError, KeyError) as exc:
            report["payload_error"] = type(exc).__name__
    print(json.dumps(report, indent=2))
except Exception as exc:
    print(json.dumps({"request_error_type": type(exc).__name__}))
PY
