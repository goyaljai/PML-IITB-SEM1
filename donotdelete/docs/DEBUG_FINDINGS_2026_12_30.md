# Flight collection investigation — December 30, 2026

## Current conclusion

The parser has demonstrated defects, and live retrieval from this VPS is also
unreliable. The debug branch fixes malformed-response classification and missing
Top flights. It does **not yet restore reliable live collection**. Production,
cron and stored observations have not been modified by this investigation.

Production baseline: `fd1dd6f6ccae91c108aad0385dd5e3a85f964d40`.
Debug checkout: `/root/PML-IITB-SEM1-debug`, branch `debug/fast-flights-parser`.
Installed production versions: fast-flights 3.1.0, primp 1.3.1, Python 3.12.3.

## What broke

The existing fast-flights fetcher expects Google to return a results page with
flight data in `script.ds:1`. Captured VPS responses instead contain a generic
page with empty origin/destination and a two-element payload. Accessing
`payload[3][0]` raises IndexError. Other responses lack the script entirely.

The earlier parser patch handles malformed individual itineraries. It cannot
recover fare data absent from the response. It also turned a wholly unparseable
list into an empty result, and interpreted a service-error marker as NoFlights.

A real browser form search for BOM–DEL on January 6 returned 57 itineraries.
The old parser reads only 54 Other flights from payload[3], omitting the 3 Top
flights in payload[2]. The debug patch reads both groups in Google's order.

Direct requests using the browser-generated URL, additional query fields, an
explicit locale, IPv6 and an isolated curl_cffi 0.18.0 client did not restore the
fare payload. Normal browser searches for other dates returned service errors;
a fresh browser session reached an explicit Google `/sorry/` bot-check.

The user ran the same pinned fast-flights/primp probe on a macOS laptop:
HTTP 200, correct route title, 31-element payload and 54 Other flights. Python
there is 3.12.12. This strongly suggests VPS-specific access/environment behavior
rather than a universal schema change. It does not isolate every platform or
network variable, or establish Google's exact reason for the December change.

## Recent data coverage

Audit window: December 21–29, nine complete UTC days. December 30 is partial and
excluded from the following totals. Collection runs are grouped by their UTC run
dates; display timestamps are Asia/Kolkata.

- 72 scheduled slices: 28 canary failures, 43 completed scrapes, one incomplete log.
- 3,780 planned route/horizon searches; 419 distinct searches represented in CSV.
- 960 rows: 297 Best, 297 Cheapest, 244 Median, 122 NoFlights.
- Completed scrapes: 2,208 attempted searches, 293 with fares, 120 empty, 1,795 errors.
- The incomplete run accounts for four additional fare searches and two empties.

| UTC date | CSV rows | Searches represented | NoFlights rows |
| --- | ---: | ---: | ---: |
| December 21 | 151 | 68 | 22 |
| December 22 | 229 | 100 | 31 |
| December 23 | 57 | 22 | 4 |
| December 24 | 95 | 39 | 9 |
| December 25 | 114 | 52 | 14 |
| December 26 | 70 | 29 | 6 |
| December 27 | 124 | 56 | 19 |
| December 28 | 70 | 32 | 11 |
| December 29 | 50 | 21 | 6 |

Stored priced rows were within the configured band (observed range ₹3,488–₹113,275).
No missing prices, duplicate run/route/horizon/category identities, or mismatched
departure-date/horizon combinations were found. Nine priced rows lack departure
ISO timestamps and sixteen lack arrival ISO timestamps. These checks do not
independently verify Google's fare freshness. Missing raw responses prevent
retrospective classification of every NoFlights record as genuine or erroneous.

The sustained degradation begins December 16 at 15:17 UTC: 45 errors in 48
attempts, versus two errors in the preceding 12:17 slice. December 1–15 had
203 errors in 6,300 attempts; December 16–29 had 2,824 errors in 3,612 attempts.
No tracked scraper/config change or installed fast-flights version change was
identified at that onset.

## Debug validation

124 tests pass, including existing collector tests and new checks for malformed
responses, service errors, all-invalid entries, Top-before-Other ordering,
Top-only results, pipeline rejection of failed responses, January file rollover
and route rotation across New Year.

An offline replay of the captured 57-itinerary response verified every origin,
destination and departure date. Adapter → pipeline → validator → writer produced
three valid rows with zero drops/errors: Best ₹6,093, Cheapest ₹6,093, Median ₹6,557.
Output is isolated under `/tmp/pml-offline-replay-eidi32bz`, with a manifest stating
that it is a replay, **not new collection or historical backfill**.

Including Top flights intentionally changes result counts and potentially
Best/Median selections. Document this correction at rollout for downstream
modeling. The patch preserves schema, per-entry recovery, normalization,
timeouts, retries and append behavior. Live reliability acceptance remains open.

## Backfill and rollout limits

SerpAPI is restricted by the user to backfill. No production fallback uses it.
An already-saved, authorized SerpAPI response contains 61 historical price points
for BOM–DEL departing January 6. These may support a separate historical minimum
price series after validating provider semantics. They do not supply the missing
collector itineraries, result counts or exact observation times.

The context repository supplies weather/calendar/events/fuel features, not fare
snapshots. Do not relabel current fares as December observations or replace
missing itinerary fields with inferred values.

January file naming and rotation work in tests, but a calendar rollover cannot
repair failed retrieval. Cron's existing below-gate behavior can return success
with very few fares; monitor coverage as well as exit status. A rollout requires
representative live success, explicit dependency/rollback handling and a reviewed
publication plan. Nothing has been pushed or deployed.
