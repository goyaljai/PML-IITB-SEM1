# Partial historical fare recovery, December 2026

`provider_price_history.csv` contains **720 provider historical price points**
for December 16–30, recovered from SerpAPI Google Flights price insights. These
are dated route/departure-date price-history points. They do not reconstruct
original Best/Cheapest/Median itineraries or their exact collection times.

Each record retains the provider's historical timestamp, route, departure date,
currency, retrieval time, search ID and a hash of the retained source response.
Raw evidence is stored privately on the VPS, outside Git. No API keys are stored
in this directory. The date is interpreted in Asia/Kolkata, matching the
collector's display timezone.

The separate recovery table deliberately leaves the existing schema-v4 monthly
CSV unchanged. It cannot provide original ranking, result counts, carrier,
aircraft, connections, emissions or observation timestamps for missed searches.
Do not substitute a current itinerary or relabel a provider history point as a
past collector snapshot. Join this supplement explicitly for a model that can
use that distinct type of evidence.

The audit found **5,086 missing route/horizon searches** across the complete UTC
run days December 16–29. December 30 was partial at audit time and is excluded
from that count. The missing-query manifest preserves these gaps. They remain
gaps in the original collector series despite the partial provider histories.

Logs contained 386 priced search entries during the audited period. Every
logged Best/Cheapest price was already represented in the saved CSV snapshot;
no additional original observations were recovered from logs. The user confirmed
there were no other saved responses or backups. SerpAPI archive listing returned
403 with the available account; it cannot create searches never performed.

Recovery used at most 60 new SerpAPI searches plus one earlier control response.
All recovered history rows were checked for unique route/departure/timestamp/
currency identities, positive prices, date range and source provenance. Other
potential sources and their access limitations are documented in
`alternative-source-review.json`. No paid data purchase was made.
