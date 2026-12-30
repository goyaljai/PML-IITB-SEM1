# Bright Data collection and direct fallback

The production configuration uses Bright Data SERP raw HTML as its primary
fetch path. Google Flights remains the fare source; fast-flights parses the
response, and the existing schema/validator/writer produce the dataset.

For each route and departure date, the adapter makes up to the configured
three Bright Data attempts. If those fail, it tries the original direct fetch
once. Quota exhaustion skips Bright Data retries and tries direct immediately.
Fallback retains the parser integrity, route/date and midnight decoding checks.
Unexpected or empty unverified pages are errors, not NoFlights records.

All categories for one search come from one accepted response. Account/source
selection is logged. CSV schema stays at version 4. The parser now includes Top
flights before Other flights, so counts and Best/Median can differ from older
incomplete-parser records. Record this transition in downstream model analyses.

## Private state

- Credentials: `/root/.config/pml-flight-debug/brightdata.json`, mode 0600.
- Quotas: `/root/.config/pml-flight-debug/brightdata-usage.sqlite` plus its
  `.initialized` marker. Back up and restore them together; do not delete or
  replace the ledger to resolve an error.
- No keys, account passwords or API authentication headers belong in Git/logs.

The private state directory retains its legacy debug name; it contains active
production credentials and quota accounting, not scheduled debug code.

Quotas reserve one credit before every attempt, including failures/timeouts.
Reservations persist across cron runs and key changes. Accounts rotate by last
use. Each verified account stops at 4,900 locally counted requests, retaining a
100-credit reserve below its 5,000 free allowance. This assumes the accounts are
dedicated to this collector; other consumption must be included when confirming
the balances. Direct fallback consumes no Bright Data credits.

## Automatic monthly allowance

The user explicitly authorized assuming that each of four accounts receives
5,000 free credits every month. Each private account now has
`renewal_policy: operator_assumed_monthly_free` and
`monthly_credit_assumption: 5000`. Manual verification remains the default for
accounts without this explicit policy, but it is not the active policy here.

On the first request in a new UTC month, the quota ledger creates a new month
counter. Previous-month usage remains intact. Initial confirmed consumption is
seeded only into its own month; reopening the process or rotating a key never
resets an existing month's usage. Each account still stops at 4,900 requests.
Four local caps total **19,600**, against the assumed **20,000** renewed credits.
The 31-day minimum is 13,020 main queries plus 248 canaries, leaving 6,332 locally
available requests above the minimum for retries. This is capacity, not a fare
coverage guarantee. Direct fallback is tried when provider budgets run out.

No monthly operator step is required under this configured assumption. All four
keys currently return 403 on the balance endpoint, so automatic rollover is
based on the user's declared recurring allowance, not measured future balances.
Accounts must remain dedicated to the collector. Provider terms, eligibility,
renewal, and other account usage must remain consistent with that assumption.

If an actual balance needs correction, this optional operator command preserves
existing usage and can also switch selected accounts back to manual renewal:

```bash
cd /opt/PML-IITB-SEM1/donotdelete
PYTHONDONTWRITEBYTECODE=1 ../.scraper-venv/bin/python -B \
  scripts/confirm_brightdata_month.py --month YYYY-MM \
  --remaining account_1=ACTUAL_BALANCE --renewal-policy manual
```

Use the current UTC month and actual integer balance. To explicitly select the
recurring assumption again, use `--renewal-policy operator_assumed_monthly_free`.
Do not delete the ledger or reduce recorded usage. The provider does not
necessarily stop at a free-tier boundary; local limits are the collector's cutoff.
See [Bright Data's free-tier documentation](https://docs.brightdata.com/general/account/billing-and-pricing/free-tier).

## Dependencies and verification

Cron wrappers and the installer use `requirements-collector.txt`, the exact
versions validated for this parser. Test dependency updates in an isolated
checkout before changing the file. Cron times and route/date rotation remain
unchanged. Degraded CSV retention remains append-only.

Watch both coverage and exit status: the pre-existing `commit_below_gate` setting
can return rc0 for degraded runs. Logs distinguish Bright Data reservations,
accepted itinerary counts, parser failures, direct fallback and per-search errors.
Confirm new row counts, route/date identities and the pushed GitHub commit.

Rollback by reverting the deployment commits while retaining later data commits.
Use the deployment backup's exact commit list. Keep private quota state intact.
Do not use reset --hard or restore an old monthly CSV. To use direct fetching
temporarily, set `fetch_provider: direct` in the deployed configuration through
a reviewed config commit; preserve the repaired parser.

## Historical recovery

Current queries cannot recreate fares observed on missed historical collection
dates. SerpAPI is authorized for backfill only. The recovery audit and separate
provider price-history export live under `/root/pml-flight-recovery/20261230`.
The export contains aggregate history, not reconstructed Best/Cheapest/Median
itineraries. Gaps remain explicit until original observations are available.

## Validated deployment and dataset invariants

The real December 30 15:17 UTC slice used the main collector, wrote 91 validated
rows from 33 of 48 queries and pushed automatically. It used the three accounts
available then. The fourth account subsequently passed a one-request production
adapter validation with 57 matching fares. The final quota/renewal regression suite
has 160 passing tests, including New Year rollover without resetting old usage.

All 33 CSV columns remain in their original order. August's Git blob is unchanged.
Existing collected rows are preserved. Recovered provider histories and labelled
synthetic training copies are separate from `donotdelete/data/`; production
collection never fabricates a missing fare. The separate context/weather
collector continues its existing SerpAPI snapshots; flight runtime does not use
SerpAPI and the bounded fare-backfill jobs have ended.
