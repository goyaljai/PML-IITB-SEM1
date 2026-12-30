# Fare collector repair and one-day proof

## Agreed sample

Run one small sample on December 30, 2026 using account 1, with a hard ceiling
of six Bright Data requests including canary and retries. Use the existing CLI,
canary, adapter, pipeline, validator, writer and production pacing. Select
PNQ–COK and PNQ–DEL from today's rotation slice 5, with horizons 1 and 7 days.
This is four scheduled searches plus the BOM–DEL canary. All output is isolated
under `/tmp/pml-brightdata-proof-*`; production cron, files and GitHub are untouched.

## Evidence already obtained

- Production direct fetching frequently gets generic pages, service errors or
  bot checks; the same versions/query worked on the user's laptop. A permanent
  IP ban has not been established.
- Local parser patches distinguish invalid responses from true empty searches
  and include Google's Top flights before Other flights. Baseline plus regression
  suite: 124 passing tests before the API proof harness was added.
- Account 1 authenticates and exposes SERP zone `serp_api1`. Its key cannot read
  `/trials/free_tier` (403), so the remaining credit balance is not verified.
- Initial SERP request returned a Proxy Error page. A subsequent browser-style
  search URL returned 57 priced BOM–DEL itineraries for January 6; all routes
  and departure dates matched. This is proof of access, not sustained reliability.
- The two request formats differ, and one observation each does not establish
  which difference caused success. The trial tests the new URL across routes.
- Six offline harness tests pass: query preservation, no query mutation,
  reservation before sending, request-budget enforcement, route/date rejection,
  and exclusive private captures.

## Acceptance for this sample

1. Canary succeeds, and all four requested route/horizon searches complete.
2. Every returned itinerary matches the requested origin, destination and date;
   connecting legs are continuous. Requests are INR, economy, one adult.
3. No unexpected payload becomes a NoFlights observation. Inspect any genuine
   empty results separately. Report parse errors, skipped entries and retries.
4. CSV records pass the existing validator, match the run/date/horizon and have
   unique run/route/horizon/category identities. Report fare counts and prices.
5. At most six provider requests, with request reservations and private raw
   response captures. Preserve actual collection timestamps; do not backdate.
6. Production checkout stays clean and no external push occurs.

A passing CLI exit alone is insufficient. This small sample cannot establish
year-long reliability or prove that an intermittent access problem is permanent.

## Next stages after sample review

1. Record actual results, latency, errors and row counts here and in the report.
2. Validate the other two accounts when supplied, and confirm remaining quotas
   through permitted API access or dashboard evidence. Keys stay outside Git.
3. Add an opt-in fetch integration to the real adapter, with durable account/month
   accounting, conservative credit reserves, explicit exhaustion errors and a
   hard stop before free limits. Count uncertain/timeout requests conservatively.
   The user confirms Bright Data permits the three-account arrangement.
4. Run regression tests, an isolated complete slice and a local Git publication
   rehearsal. Prepare the exact deployment diff, dependency handling and rollback.
5. Review the concrete result with the user before replacing production content.
   Observe subsequent actual cron runs and intended GitHub publication.
6. Recover historical fare data only where provenance supports it. SerpAPI is
   backfill-only. Current fares must not be assigned past observation dates.

## Capacity and risks

The scheduled 31-day baseline is 13,020 queries plus at least 248 canary calls.
Three 5,000-credit pools leave 1,732 credits for retries and other use. Free
credits are shared across products. Do not depend on automatic provider cutoff:
official billing docs say excess can be charged or lead to a negative balance.

The structured dataset endpoint supplied by the user is a separate product path.
Its output and per-record billing require separate verification. This proof uses
SERP raw HTML and the patched fast-flights models. No dataset request is made.

Including Top flights corrects earlier incomplete counts and can change Best
and Median selections; document the transition for model training. Existing
automatic library upgrades and below-gate rc0 behavior need explicit rollout
handling. Comprehensive prior audit evidence is in `PML plan.nd` and
`donotdelete/docs/DEBUG_FINDINGS_2026_12_30.md`.

## Self-review

The proof uses the unchanged application flow with a process-local fetch hook.
It changes no deployed module, schedule, production lock or stored observations.
The harness restricts query type, validates itinerary identity, sanitizes network
errors, bounds response size and stores credentials outside the repository.
It is a debug harness; its per-run cap does not replace the durable multi-account
quota manager required before unattended operation.

## Status

- [x] Isolated branch, diagnosis and parser regression fixes.
- [x] First-account authentication and one successful 57-itinerary fetch.
- [x] Bounded sample runner and offline safety tests.
- [x] Small live CLI sample: 4/4 searches, 12 validated rows, six requests including a canary retry.
- [x] All three accounts authenticated and each retrieved 57 matching fares. Durable quotas, monthly verification and fallback implemented; regression checks pass.
- [x] Reviewed production rollout and GitHub code publication.
- [ ] Observe the next real scheduled cron slice through data publication.
- [x] Available historical recovery published separately; original itinerary gaps documented.

## Deployment decisions and self-review update

- User explicitly authorized replacing deployed code/cron wrappers, pushing to the original repository and monitoring the next scheduled run before closing the task. Preserve the eight current cron times and unrelated jobs.
- All three dashboard balances were confirmed as 5,000. Account 1 is conservatively seeded with eight earlier requests; accounts 2/3 have each used one native-adapter validation request recorded in the persistent ledger.
- Monthly balance confirmation is manual, as explicitly selected by the user. Unverified new months disable Bright Data requests; the original direct fetch remains eligible as fallback. This is not guaranteed year-long unattended operation.
- Fallback applies per route/date search, after Bright Data retries or immediately on quota exhaustion. It makes one direct attempt, validates itinerary identity and rejects unverified empty results. Neither source invents NoFlights for errors.
- Native integration replay reproduced the four-search sample without live calls. Final CSV audit found missing midnight times: Google represents zero hour as null. Verified against visible 00:45/00:10 departures; parser decoding corrected and regression added. The strict normalizer still rejects genuinely unknown external times.
- Regression suite reached 144 passing tests; shell syntax and installed dependency checks passed. Dependencies are now fixed to the exact validated versions; review before upgrades.
- Credentials are stored outside Git with mode 0600. Quota reservations are atomic, persistent and conservative; corruption or missing initialized ledger fails closed. Account keys can rotate without resetting usage.
- Backfill audit: 4,897 missing queries across full UTC days December 17–29. Fourteen historical provider price points were extracted to /root/pml-flight-recovery/20261230/provider-price-history.csv, separately from original itinerary data. Archive listing with the existing SerpAPI key returned 403; original itinerary recovery remains unavailable. No historical itinerary rows were fabricated or appended.
- Deployment will wait for the active production cron wrapper to finish. Back up code, Git state, crontab, credentials and quota ledger; apply reviewed commits; test on VPS; push and compare remote SHA; monitor the 15:17 UTC slice through completion and publication.
- Rollback uses git revert of the deployment commits, retaining data commits and all quota state. Never reset --hard or restore an old monthly CSV. Keep dependencies at a tested version and preserve the quota ledger/marker on rollback.

## Final pre-deployment evidence

- Small live CLI sample completed: 4/4 fare searches, 12 CSV rows, no drops or query mismatches, six Bright Data requests. Run ID 20261230T123748Z; capture/report directory /tmp/pml-brightdata-proof-zuubyeh6. One canary verification-page failure was retried successfully.
- Both additional accounts independently returned 57 matching BOM–DEL fares through the native adapter, cheapest INR 6,093.
- Offline replay after midnight repair: /tmp/pml-final-parser-replay-6lksbegt/audit.json. Twelve rows, zero missing departure/arrival times, zero duplicates/date mismatches; no additional live requests. The earlier live sample remains an unchanged record of the pre-midnight-fix behavior.
- Shell syntax checks and pip check passed. Tests now include concurrent reservations, persistent exhaustion, missing/corrupt ledger handling, no retry of exhausted quota, per-search direct fallback, wrong/empty fallback rejection and monthly-confirmation safety.
- Budget-API permission failures mean monthly confirmation remains manual, selected by the user. The fourth account is optional extra capacity; none is configured yet.
- Original production cron is still running and generating some intermittent direct fares. Therefore no permanent blanket IP ban is claimed. Deployment and Git publication are pending the old wrapper’s clean exit.

## Historical recovery decision

The user confirmed that no historical fare archives or backups exist outside the collector CSVs and logs. Complete historical itinerary backfill is unavailable. Keep the 4,897-query gap manifest and the 14 separately identified historical provider price points; do not relabel current fares or aggregates as old collector observations. This is a documented data limitation, not a pending promise to reconstruct those snapshots.

## Release validation

146 tests pass. The finalized parser replay has all twelve departure and arrival times present, with no duplicate identities or date/horizon mismatches. Credential scans found none of the three API keys in repository files. Dependency consistency and shell syntax checks passed. Local commit/push rehearsal verifies twelve plain-CSV data rows against a temporary filesystem remote.

## Deployment completed — December 30, 13:04 UTC

- Applied reviewed commits after the old slice wrapper finished cleanly. Pre-deployment data commit: b991d2a93be468c43160f1346e12c95bdf0bb42a.
- Deployed/published head: b7f0e6088b85779e77c2385d1e537f277c7383f9. Production tests: 146 passed. Local and GitHub heads matched; checkout clean.
- Backup: /root/pml-flight-deploy-backups/20261230T130431Z, including repository bundle, exact pre-deployment CSV, crontab, credentials and quota state. Deployment verified CSV bytes and cron schedule unchanged.
- Production canary at 13:05 UTC succeeded on the first attempt using account 1: 57 fares, cheapest INR 6,093. This is a health check, not the scheduled-run acceptance result.
- Next real cron slice: December 30 at 15:17 UTC (slice 6/8). Continue monitoring through scraper completion, CSV validation, commit and GitHub push; fix any confirmed issue before closing.
- User authorized bounded partial historical recovery through SerpAPI and accepts explicit unrecoverable gaps. The recovery job is in progress with a maximum of 60 search requests and verified account headroom. Preserve historical aggregate provenance in a separate recovery table.

## Partial historical recovery completed

Published supplement: donotdelete/recovery/2026_12/provider_price_history.csv, containing 672 unique historical provider price points for December 17–30. Its publication manifest records the CSV hash, source search IDs and limits. Sixty targeted SerpAPI searches plus the earlier control response supplied the history. No canonical itinerary rows were fabricated. The 4,897 original missing-search identities remain in missing-searches.json. All 386 historical priced log entries were checked; none supplied a price missing from the snapshot. Other API options and access limitations are recorded in alternative-source-review.json.

## Recovery scope extended to the onset day

Re-extracted already saved responses to include December 16: 720 unique historical provider price points covering December 16–30, without additional API calls. The full-day gap audit now includes December 16–29 and records 5086 missing queries. December 30 remains partial and excluded. Earlier 672-point/4,897-gap figures applied to the narrower December 17 onward scope. Publication manifest and README reflect the expanded scope.

## Midnight-boundary self-review repair

Continued review confirmed that row construction recalculated time after the network call. A search crossing midnight in India could therefore query one date and record another. The pipeline now captures query-start time once and shares it across query, Best/Cheapest/Median and NoFlights row metadata. This matches the existing SCHEMA.md definition of Scrape_Timestamp (when the search was issued) and keeps horizon/date identities correct across New Year. Regression tests explicitly move the clock from 23:59:59 on December 31 to 00:00:02 on January 1 during both priced and empty fetches. All 148 tests passed in debug and deployed environments. Production data bytes were unchanged by the patch; backup is /root/pml-flight-deploy-backups/20261230T1429-midnight.
