# Flight collector repair, recovery and operations plan

Updated 2026-12-30T15:57:13.933240+00:00.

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
- [x] Parser guards for generic, malformed, service-error and unpriced responses.
- [x] Include Top flights before Other flights, preserving Google's ordering.
- [x] Decode Google's omitted zero hour correctly; preserve unknown external times.
- [x] Capture query time once so dates/horizons stay consistent across midnight/New Year.
- [x] Bright Data transport with route/date/connection and INR/economy/adult validation.
- [x] All three accounts validated; atomic persistent quotas and account rotation.
- [x] Per-search original direct fallback, including quota exhaustion.
- [x] Pin the tested dependency versions, including typing_extensions.
- [x] Repair unsupported Git LFS `--quiet` flags in both cron wrappers.
- [x] Deploy to the main checkout and publish to the original GitHub repository.
- [x] Observe the actual December 30, 15:17 UTC cron through its automatic push.
- [x] Validate available historical recovery and publish separate quality annotations.
- [ ] Complete and review the user-requested full-schema synthetic training copy.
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

The user authorized generating missing values for this limited gap and requested
all original columns. A parallel offline task is preparing a separate training
copy, using pre-gap historical itinerary templates and provider price anchors
where identities are supported. It will include explicit synthetic source/run
identifiers and a row-level provenance sidecar. Estimated itinerary details,
ranking, result counts and observation times are not recovered observations.

Keep generated rows out of the production collector CSVs. Preserve every real
row and retain missingness/uncertainty flags. Validate the estimation method on
held-out real observations; never evaluate a forecasting model on fabricated
labels as if they were ground truth. Review the artifact before integration
with downstream models. No extra API searches are required for offline synthesis.

## Three-account capacity and monthly operations

The user selected **three accounts for now**. Each dashboard allowance was
confirmed at 5,000. Local caps are 4,900 per account, total 14,700, reserving
100 credits per account. Every uncertain request is counted before sending;
quotas persist across processes, crashes and key changes. Do not delete the
ledger or restore stale quota counts. The accounts must be dedicated or other
usage must be included in balance confirmations.

A 31-day minimum is 13,020 route/date searches plus 248 canaries: **13,268**
before retries, leaving **1,432** local retry credits. This observed slice used
89 requests against a 49-request minimum. One sparse-route slice is not a
month-wide forecast, but it does not establish that three accounts cover future
retries. A fourth is recommended as additional capacity if supplied; it does
not repair unavailable fares. Monitor a complete rotation before projecting
monthly consumption. The local caps prevent accidental use beyond the verified
free budget; exhaustion immediately permits the original direct fallback.

The user chose manual monthly balance confirmation because all current keys
return 403 on the balance endpoint. Bright Data's documented free allowance is
recurring, but future availability, pricing, eligibility and key expiry cannot
be guaranteed for 1.5–2 years. Key expiry dates remain unverified. Confirm actual
dashboard balances after renewal using
`scripts/confirm_brightdata_month.py --month YYYY-MM --remaining ...`.
Unverified new months disable Bright Data until confirmation; direct fallback
remains eligible. January is not pre-authorized from an assumed future balance.
See `donotdelete/docs/BRIGHTDATA_OPERATIONS.md` for the exact procedure.

The separate `goyaljai/flight-data` context collector still uses its existing
SerpAPI weather snapshots: 15 cities twice daily, at least 30 searches/day.
It was not changed by this flight repair. No flight-backfill process remains
scheduled or running.

## Deployment, rollback and next checks

Production code is in the original repository and cron paths. Debug code is not
scheduled. Original eight UTC times remain 00:17, 03:17, 06:17, 09:17, 12:17,
15:17, 18:17 and 21:17. The next scheduled slice is 18:17 UTC today.

Latest follow-up backup: `/root/pml-flight-deploy-backups/20261230T155452Z-post-cron`. It includes Git bundle, exact
post-cron CSV, crontab and private quota state. Initial deployment backup is
`/root/pml-flight-deploy-backups/20261230T130431Z`.

Rollback by reverting reviewed code commits while retaining data commits and
current quota state. Never reset --hard, restore an old monthly CSV or reset
account usage. Preserve the quota database and its initialized marker together.
Future reviews should check fare coverage, source errors, retry consumption and
remote data publication as well as process exit status. Schema-v4 duration
continues to mean the sum of flight-leg durations, with layovers recorded separately.
