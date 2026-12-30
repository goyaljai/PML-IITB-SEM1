# Isolated synthetic training bootstrap

This directory is an offline experiment. It contains fictional flight rows for
the **5,086 searches with no original CSV row** in UTC runs December 16–29, 2026.
It does not recover their original itineraries. No canonical CSV, production
code, cron, credentials, or API was changed or accessed for generation.

## Files to keep together

- `SYNTHETIC_ONLY_gap_bootstrap_33_columns.csv`: 15,258 generated rows, exactly
  three category proxies (Best, Cheapest, Median) per missing search. All use
  `Data_Source=synthetic-bootstrap` and a `SYNTHETIC_` run ID. Flight numbers
  start with `SYN-`.
- `SYNTHETIC_ONLY_gap_row_provenance.csv`: one record per generated row. Includes
  original template file/line, date evidence, fare method, provider identifier
  when applicable, and indicative fare intervals.
- `COMBINED_REAL_AND_SYNTHETIC_training_copy.csv`: 214,300 rows: 199,042 original
  June–December rows followed by 15,258 generated rows. Original fields,
  blanks, and order were preserved exactly by CSV dictionary round-trip.
- `UNVERIFIED_ORIGINAL_NoFlights_gap_flags.csv`: the 202 unverified original
  NoFlights rows are preserved and flagged separately. They are not zero fares
  and are not silently replaced.
- `SYNTHETIC_BOOTSTRAP_MANIFEST.json`: input/output hashes, seed, methods,
  counts, checks, validation results, and limitations.
- `synthetic_fare_chronological_holdout.csv`: original-only fare predictions
  on India booking days December 16–29.
- `build_synthetic_copy.py`: reproducible offline generator. Its inputs are
  recorded by hash; rerunning after the active canonical CSV appends will
  preserve the newer originals and produce a different combined-file hash.

## How generated fields were chosen

Historical itinerary templates come only from June–November originals. The
generator prefers the same route, horizon, and departure weekday. Of 5,086
queries, 4,697 match all three, 146 match route/horizon, 170 match route, and
73 transfer an origin-only template. All itinerary, airline, aircraft,
emission, result-count, and category fields in generated rows remain fictional
proxies even when copied from a historical template.

The 2,856 exact logged requested departure dates are preserved. The other 2,230
identities use a same-run route/day majority India-date offset and are explicitly
marked inferred. UTC run date and India booking date are distinct: 87 of the
592 surviving gap Cheapest rows booked on the next India calendar day. A
synthetic noon scrape timestamp is only a date carrier, not the actual run time.

Departure and arrival times preserve template elapsed chronology on the new
departure day. `Total_Duration_Mins` retains the sum-of-flight-legs meaning;
elapsed time equals leg duration plus total connection time. The CSV's
`Layover_Duration_Mins` means the **first** connection only. For multiple stops
it uses the template's first connection when known; otherwise it uses a
flagged fictional equal share of total connection time. Total connection
time and the first-connection method are stored separately in provenance. Arrival date,
overnight flag, departure weekday, and booking weekday are recalculated.
Nonstop layover cities and layover durations stay empty because the fields do
not apply. All other generated fields are filled, using explicit synthetic placeholders where a
historical flight identifier or aircraft was unavailable.

Fares use 910 provider historical daily anchors with **exact logged identities**;
these are retrospective daily price proxies, not original Cheapest quotes.
The remaining 4,176 use prior-day original fare medians through a documented
route/horizon hierarchy. The same-day/future original quote is never a model
input. Historical category price ratios produce the fictional Best and Median
proxies above the cheapest anchor. Prices are clipped to the schema's
INR 1,000–200,000 band, with raw values and clipping flags in provenance.
`Num_Results` is a shared synthetic underlying priced-result count from the
historical query template (at least two), not the count of category rows.
No actual ranking or result set is recovered.

## Validation and appropriate use

The implemented fare hierarchy was calibrated on India booking days December
8–15, then evaluated chronologically on 649 original daily route/horizon
observations from December 16–29. Mean absolute error was **INR 3,374.71**;
mean absolute percentage error **24.54%**. The nominal 80% empirical fare
interval covered **79.51%** of the original holdout observations. Its bounds
do not include additional provider-target, itinerary, category-ratio, or
date-inference uncertainty. Provider/actual exact identity overlap is only
seven gap quotes, so equivalence of those targets remains unproven.

Generation verifies all 33 columns, 5,086 unique missing searches, three
categories per generated search, positive prices, cheapest price order,
departure/booking horizon consistency, arrival chronology, summed-leg versus
first-layover duration consistency, and unchanged original fields in the combined
copy. Only inapplicable nonstop layover-city and layover-duration fields are blank in generated
rows.

Use synthetic rows only as a separately identifiable training experiment.
Split original observations chronologically first; never score against these
generated rows, and never treat retrospective provider history as a feature
that was available at the historical prediction time. A synthetic row's
template or model inputs must precede the training fold's cutoff if the
bootstrap is regenerated for an earlier fold. Forecast quality, availability,
flight identity, and itinerary realism are not established by schema checks.

## Rebuild offline

Run `python3 build_synthetic_copy.py --output-dir /tmp/pml-synthetic-rebuild`.
Inputs default to this repository. Originals are read-only. The output directory
is separate. No API key or network call is used. New collector observations
change the combined copy and its recorded hash on a later regeneration.
