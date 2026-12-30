# Flight collector repair, recovery and operations plan

Updated 2026-12-30T18:58:49.157691+00:00.

## Scope and current status

The original checkout `/opt/PML-IITB-SEM1` runs the original eight scheduled
cron entries. Bright Data is the primary HTML transport; repaired fast-flights
parses the fares. On an individual route/date failure, the collector tries the
original direct fetch. No flight collection uses SerpAPI at runtime.

Collection, validation, commit and GitHub publication were observed end to end.
The collector is operational with incomplete provider coverage. A successful
cron exit does not mean every planned query returned fares. Missing prices are
retained as explicit gaps, never represented by fabricated production rows.

## Completed work

- [x] Isolated diagnosis and review of the original parser, pipeline and cron flow.
- [x] Parser guards for generic, malformed, service-error and unpriced responses, including upstream NotFound exceptions used for service errors.
- [x] Include Top flights before Other flights, preserving Google's ordering.
- [x] Decode Google's omitted zero hour correctly; preserve unknown external times.
- [x] Capture query time once so dates/horizons stay consistent across midnight/New Year.
- [x] Bright Data transport with route/date/connection and INR/economy/adult validation.
- [x] All four accounts validated; atomic persistent quotas and account rotation.
- [x] Per-search original direct fallback, including quota exhaustion.
- [x] Pin the tested dependency versions, including typing_extensions.
- [x] Repair unsupported Git LFS `--quiet` flags in both cron wrappers.
- [x] Deploy to the main checkout and publish to the original GitHub repository.
- [x] Observe the actual December 30, 15:17 UTC cron through its automatic push.
- [x] Validate available historical recovery and publish separate quality annotations.
- [x] Complete and review the separate full-schema synthetic training copy.
- [x] Enable operator-authorized automatic monthly allowance rollover for four accounts.
- [x] Observe the actual four-account 18:17 UTC slice through its automatic data push; record degraded coverage.
- [ ] Resolve remaining Google/provider fare availability; complete coverage is not established.

## What failed and what was fixed

The sustained failure began December 16 in the 15:17 UTC slice. The VPS often
received HTTP 200 with a generic page or a short/error payload instead of fares.
The parser assumed a flight-list layout and either raised IndexError or could
mistake a response without usable flights for NoFlights. The same pinned query
worked on the user's laptop. Intermittent direct VPS fares were also observed:
a permanent blanket IP ban was not established.

Some current pages have real itinerary entries whose prices are unavailable.
Captured Pune–Surat pages explicitly contain unpriced itineraries or loading
results. The parser cannot reconstruct a price absent from the response. It now
identifies this condition separately and preserves any valid priced itineraries.
The bounded text-query, browser-style and localization probes did not resolve
that route. The managed Bright Data Flights discovery proof returned a provider
crawler timeout; the Fetch proof returned a verification page. Neither proof
became a production fallback or a fabricated fare source.

## Observed original cron

- Scheduled entry: `17 15 * * * .../scripts/cron_slice.sh 6 8` (15:17 UTC, 20:47 IST).
- Run ID: `20261230T151705Z`; completed at about 15:54 UTC.
- Queries: **48 attempted, 33 with fares, 15 errors, zero NoFlights**.
- Output: **91 rows, zero dropped rows**, 68.8% fare rate; configured gate is 60%.
- Primary provider: **89 reserved requests**, including canary and retries;
  account request counts were 28/31/30. Direct fallback ran 15 times, with zero successes.
- Automatic data commit/push succeeded on attempt 1:
  `fd184638443b17a7b7730e6bdc012e72c5fcc2e4`. VPS and GitHub heads matched at observation.
- Full CSV audit: unchanged pre-run prefix and headers, no duplicate identities,
  date/horizon/time/price/category inconsistencies or invalid connection intervals.
- Missing searches: Pune–Surat all six horizons; Surat–Mumbai all six;
  Surat–Ahmedabad horizons 3, 7 and 14. No synthetic rows were added to production.
- Detailed evidence: `donotdelete/docs/CRON_ACCEPTANCE_2026_12_30.json`.

The follow-up code commit is `ea89a817cd7fc4d0fa29d96141f0b4ffa9cf02ba`. All **151 regression tests** passed in
both debug and deployed environments. `pip check`, shell syntax, supported LFS
commands in an isolated Git rehearsal, and whitespace checks passed. The
follow-up deployment preserved the exact CSV bytes and all crontab entries.

## Observed four-account 18:17 UTC cron

The actual original slice 7/8 ran from 18:17 to 18:57 UTC on December 30.
Run `20261230T181705Z` attempted all 48 searches: **24 with fares, 24 source
errors, zero NoFlights; 67 valid rows written, zero dropped**. Fare coverage was
**50%, below the configured 60% gate**. The existing `commit_below_gate` policy
correctly published the valid rows despite degraded coverage; exit zero does
not establish complete data health.

All six horizons succeeded for Surat to Hyderabad, Jaipur, Lucknow and Chennai.
All six horizons failed for Surat to Indore, Chandigarh, Pune and Visakhapatnam.
Responses lacked a recognized flight payload or contained itineraries without
prices. Direct fallback ran for all 24 failed searches and recovered no fares.
These gaps remain unresolved; no prices or itinerary rows were fabricated in
the production dataset.

The canary and retries reserved 108 Bright Data requests, distributed across
accounts 1/2/3/4 as 28/26/28/26. Two separately reserved diagnostic URL-view
requests also ran during observation without CSV writes; they did not recover
prices. No counter was reset and no new SerpAPI fare request was made.

The wrapper automatically pushed `d8dc39eb8469a3f21d959146cf46e20dcd8376e3`
on its first attempt. VPS/GitHub heads matched immediately afterward. The
post-run audit passed original-prefix preservation, all 33 headers, duplicate,
row validation, itinerary/date/horizon, category and connection checks. India
midnight was crossed within the run with consistent query dates. Publication
and data integrity passed; full coverage and the fare-rate gate failed. No new
collector regression was identified during this observation.

Evidence: `donotdelete/docs/CRON_ACCEPTANCE_2026_12_30_1817.json`.
The separate combined training copy was refreshed offline after the wrapper
finished to include these 67 new real rows; historical synthetic rows remain
unchanged. No further observation process is left running after this acceptance.

## Historical recovery: December 16–29 complete UTC run days

The complete window has 5,880 planned searches: 592 represented by priced
observations, 202 by unverified NoFlights markers and 5,086 with no rows.
December 30 is partial and excluded from that full-day gap audit.

The recovery supplement contains **25,721 unique
provider daily historical prices across 1,746 route/departure series**,
covering provider history dates December 16–30. It includes 910
daily prices matched to originally failed query dates using exact adapter logs.
These values are retrospective daily provider history, not reconstructed
Best/Cheapest/Median itinerary snapshots. Source IDs, retrieval timestamps,
response hashes, exclusions and job counts are retained in the manifests.

SerpAPI was used only for this flight backfill. The bounded recovery and retry
jobs have finished; the final verified remaining allowance was 8,632 searches.
Some provider searches ended with HTTP 503 Error responses after long processing.
The collector CSVs/logs are the only original material available. All 592 priced
log entries were checked: their prices were already represented in the CSV.
No additional original itinerary observations were recovered or invented.

Quality annotations flag **291 of 1,892 historical rows**: 202 unverified
NoFlights markers and 89 priced rows with missing departure/arrival time
metadata. No itinerary/date mismatch was found in this window. Unverified
NoFlights is not evidence of verified absence of supply; preserve this distinction
for model training. Identical prices across days alone do not prove stale data.

Files: `donotdelete/recovery/2026_12/`. The canonical monthly CSV is unchanged by
recovery. Retrospective histories must not be used as features claimed to have
been known at the original forecast time.

## Synthetic training copy requested by the user

Completed an offline, separately labelled33-column training artifact at
`donotdelete/training/synthetic-gap-2026-12/`. It contains15,258 syntheticrows
for 5,086 missingsearches over complete UTC run days December16–29. A combined
copy preserves all 199,042 original June–December rows and adds those generated
rows, for 214,300 rows total. No production collector CSV was rewritten.

Every generated row carries `Data_Source=synthetic-bootstrap`, a synthetic run
ID and a SYN flight number. A row-level sidecar records templates, exact or
inferred dates, fare methods, clipping, first-layover inference and uncertainty.
910 queries use retrospective provider daily fare proxies;4,176 use prior-only
fare estimates.2,856 requested dates are supported by exact logs;2,230 are
explicitly inferred. Aircraft, flight times, emissions, result counts and
category rankings remain fictional proxies. Original202 NoFlights rows remain
unchanged with separate uncertainty flags.

Self-review corrected first-versus-total layover semantics for multi-stop
itineraries, shared result counts, and 12 Median proxies above the existing
INR 200,000 cap. Generated quotes are now withinINR1,000–200,000; clipping is
retained in provenance. Inapplicable nonstop layover fields remain blank.
The offline generator is portable, reproducible and makes no API calls.

A chronological original-only holdout had649 observations: fare MAE INR 3,374.71,
MAPE24.54%, nominal80%interval empirical coverage79.51%. These metrics do not
validate fictional flight details or prove that daily provider prices equal
original Cheapest quotes. Keep synthetic rows out of test ground truth and
regenerate with the correct training cutoff for historical evaluation folds.

## Four-account capacity and automatic monthly operation

All four accounts were confirmed at 5,000 credits. Account4 passed one live
production-adapter request:57 fares, cheapestINR6,093, with no CSV write.
The user explicitly authorized assuming5,000 renewedcredits per account each
month and requested unattended operation under stable provider conditions.

The configured private policy is `operator_assumed_monthly_free`, with a5,000
monthly credit assumption and a4,900 localcap per account. Combined local budget
is19,600 against20,000 assumedrenewedcredits. New UTC months get new counters;
existing month counts, initial consumption and key-rotation usage are preserved.
No monthly manual confirmation is required in this authorized mode. Manual
renewal remains the default for unconfigured accounts and can be selected again
with the operator helper. All keys return403 for live balance reads, so these
future renewals are assumed, not independently measured.

The 31-daybaseline is13,020 mainqueries plus248 canaries:13,268 requests before
retries, leaving6,332 localretrycredits. The observed sparse-route slice used89
requests against49 minimum, so monitor a complete rotation before projecting
monthly usage. Caps remain effective, and exhaustion immediately permits the
original direct fallback. No counter reset or paid-plan change was made.

Under the user's assumptions of recurring credits, stable service and valid
keys, routine scheduling, rotation, month rollover, retries/fallback, validation,
append and GitHub publication are automatic for 1–2 years without a fixed year
limit. This is not a guarantee of complete fare coverage: source failures remain
explicit gaps. Final runtime regression suite:160 tests passed; dependency and
shell checks passed. See `donotdelete/docs/BRIGHTDATA_OPERATIONS.md` for the
procedure and optional manual balance/policy adjustment.

The separate `goyaljai/flight-data` context collector retains its existing
SerpAPI weather snapshots:15 cities twice daily, at least30 searches/day.
Flight runtime uses no SerpAPI. All bounded fare-recovery API jobs have ended.

## Deployment, rollback and next checks

Production code is in the original repository and cron paths. The unused debug checkout is archived in the post-cron backup; no debug code is
scheduled. The legacy-named private quota directory remains active production state. Original eight UTC times remain 00:17, 03:17, 06:17, 09:17, 12:17,
15:17, 18:17 and 21:17. The next scheduled slice is 21:17 UTC on December 30 (02:47 IST December 31).

Latest follow-up backup: `/root/pml-flight-deploy-backups/20261230T155452Z-post-cron`. It includes Git bundle, exact
post-cron CSV, crontab and private quota state. Initial deployment backup is
`/root/pml-flight-deploy-backups/20261230T130431Z`.

Rollback by reverting reviewed code commits while retaining data commits and
current quota state. Never reset --hard, restore an old monthly CSV or reset
account usage. Preserve the quota database and its initialized marker together.
Future reviews should check fare coverage, source errors, retry consumption and
remote data publication as well as process exit status. Schema-v4 duration
continues to mean the sum of flight-leg durations, with layovers recorded separately.
