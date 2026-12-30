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

Quotas reserve one credit before every attempt, including failures/timeouts.
Reservations persist across cron runs and key changes. Accounts rotate by last
use. Each verified account stops at 4,900 locally counted requests, retaining a
100-credit reserve below its 5,000 free allowance. This assumes the accounts are
dedicated to this collector; other consumption must be included when confirming
the balances. Direct fallback consumes no Bright Data credits.

## Monthly confirmation

The user selected manual dashboard confirmation because all three current keys
return 403 for the free-balance API. A new month is **not enabled automatically**.
Until confirmed, only the direct fallback is available. Check all dashboards
after the monthly credit renewal, then run with the actual remaining balances:

```bash
cd /opt/PML-IITB-SEM1/donotdelete
PYTHONDONTWRITEBYTECODE=1 ../.scraper-venv/bin/python -B \
  scripts/confirm_brightdata_month.py --month 2027-01 \
  --remaining account_1=5000 --remaining account_2=5000 \
  --remaining account_3=5000
```

Use the current month and real dashboard values, not the example blindly. The
command accepts only the current UTC month, preserves existing reservations
and never lowers counted usage. Do not assume funds/requests automatically stop
at a provider free limit. The local reservation limit is the cutoff.

The published monthly baseline is 13,020 main searches and at least 248 canary
calls in a 31-day month. Three local caps total 14,700, leaving 1,432 requests
above that baseline. A fourth approved account can add retry capacity after
credential, allowance and fare validation; it does not eliminate provider outages.

## Dependencies and verification

Cron wrappers and the installer use `requirements-collector.txt`, the exact
versions validated for this parser. Test dependency updates in the debug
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
