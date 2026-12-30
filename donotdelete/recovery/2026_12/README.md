# Partial historical fare recovery, December 2026

`provider_price_history.csv` contains **25,721 unique provider historical price points**
for December 16–30, across 1,746 route/departure-date series. These
are dated daily provider price-history values. They do not reconstruct original
Best/Cheapest/Median itineraries or their exact intraday observation times.

Each row retains historical timestamp, route, departure date, INR price, retrieval
time, source search ID and a hash of the retained private response. All requests
use one-way, economy, one adult and INR. Raw source evidence remains on the VPS.
Only validated fields are published; API keys are excluded. Exact duplicate
history identities are deduplicated by latest retrieval. Provider revisions are
listed separately; they are not silently treated as separate observations.

`daily_prices_for_logged_failed_queries.csv` links 910 available daily
provider values to originally failed queries using the actual requested dates
from original adapter logs. Those logs preserve query identity, not a successful
historical fare observation. This mapping must not be interpreted as recovery of
the original intraday price, itinerary ranking, result count or flight details.

The existing schema-v4 monthly itinerary CSV is unchanged. Do not relabel these
daily histories as original collector rows or infer missing carriers, aircraft,
connections, emissions, result counts, category ranking or observation times.
Join this supplement explicitly for models that can use the distinct evidence.
Keep retrieval timestamps and provider revision records: later-retrieved histories
must not be treated as features known at the original forecast time.

The coverage audit records **5,086 missing route/horizon searches** across the
complete UTC run days December 16–29. December 30 was partial at audit time and
is excluded. The original itinerary gaps remain explicit. All 592 priced log
entries were checked: every logged Best/Cheapest price was already in the CSV
snapshot. No original itinerary observations could be recovered from logs, and
the user confirmed no saved responses/backups existed elsewhere.

Recovery queried still-searchable departure dates associated with the gaps,
then added exact logged dates where midnight behavior made scheduled-date
estimation insufficient. Provider accounts were checked periodically, with a
2,000-search reserve plus a scheduling margin for other use. Network failures
were retained for bounded retry. Job counts and final verified balances are in
the publication manifest. No paid data purchase was made.

`historical_quality_flags.csv` separately annotates 291 of
1,892 original rows examined over complete UTC run days
December 16–29. There are 202 unverified
NoFlights markers and 89 priced rows with missing departure or arrival time
metadata. Unverified does not mean proven false: absent raw responses prevent
checking the original empty-page claim. Keep these labels out of models that
require verified absence of supply. The audit found no recorded itinerary/date
mismatches in this window. Original rows and timestamps are preserved. Identical
fares across days alone do not establish stale data.

Other providers and access limitations are recorded in the source review. No
verified free source recreates the original complete Google itinerary snapshots.
