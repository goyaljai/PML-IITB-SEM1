#!/usr/bin/env python3
"""Generate labelled fictional bootstrap rows offline; never modify originals."""
import csv
import argparse
import hashlib
import io
import json
import math
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

SCRAPER_ROOT = Path(__file__).resolve().parents[2]
PUB = SCRAPER_ROOT/'recovery/2026_12'
OUT = Path(__file__).resolve().parent
DATA = SCRAPER_ROOT/'data'
SEED = 'synthetic-bootstrap-20261230-v1'
INPUTS = {}


def load(path, kind='csv'):
    raw = path.read_bytes()
    INPUTS[str(path)] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    return list(csv.DictReader(io.StringIO(raw.decode()))) if kind == 'csv' else json.loads(raw)


def digest(s):
    return hashlib.sha256((SEED+s).encode()).hexdigest()


def quantile(values, fraction):
    values = sorted(values)
    return values[min(len(values)-1, math.ceil((len(values)+1)*fraction)-1)]


def number(v, default=0):
    try:
        n = float(v)
        return n if math.isfinite(n) else default
    except (ValueError, TypeError):
        return default


def write(path, rows, fields):
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def main():
    global DATA, PUB, OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=DATA)
    parser.add_argument('--recovery-dir', type=Path, default=PUB)
    parser.add_argument('--output-dir', type=Path, default=OUT)
    args = parser.parse_args()
    DATA, PUB, OUT = args.data_dir.resolve(), args.recovery_dir.resolve(), args.output_dir.resolve()
    if OUT == DATA or OUT == PUB:
        parser.error('Use a separate output directory to preserve source data')
    OUT.mkdir(parents=True, exist_ok=True)
    sources, originals, past = [], [], []
    for path in sorted(DATA.glob('flights_2026_*.csv')):
        rows = load(path)
        for line, r in enumerate(rows, 2):
            sources.append((str(path), line))
            originals.append(r)
            if r['Scrape_Timestamp'][:10] < '2026-12-16' and r['Flight_Category'] in {'Best','Cheapest','Median'}:
                past.append((str(path),line,r))
    fields = list(originals[0])
    assert len(fields) == 33 and all(list(r) == fields for r in originals)
    missing = load(PUB/'missing-searches.json','json')
    failed = {(r['utc_run_date'],r['origin'],r['destination'],int(r['days_out'])):r['requested_dates'][0]
              for r in load(PUB/'original_failed_query_dates.json','json')}
    mapped = load(PUB/'daily_prices_for_logged_failed_queries.csv')
    provider = {(r['utc_run_date'],r['source_city'],r['destination_city'],int(r['days_out'])):r for r in mapped}
    # Only exact logged identities receive provider anchors. Unknown dates never
    # gain provider provenance through an inferred identity.
    by_route_day, by_day = defaultdict(list), defaultdict(list)
    for (run,o,d,h), dep in failed.items():
        offset = (date.fromisoformat(dep)-timedelta(days=h)-date.fromisoformat(run)).days
        by_route_day[(run,o,d)].append(offset)
        by_day[run].append(offset)
    original_queries = set()
    for r in originals:
        if not r['Run_Id'] or not r['Run_Id'][:8].isdigit():
            continue
        run = datetime.strptime(r['Run_Id'][:8],'%Y%m%d').date().isoformat()
        if not '2026-12-16' <= run <= '2026-12-29':
            continue
        k = run,r['Source_City'],r['Destination_City'],int(r['Days_to_Departure'])
        if k in original_queries:
            continue
        original_queries.add(k)
        off = (date.fromisoformat(r['Scrape_Timestamp'][:10])-date.fromisoformat(run)).days
        by_route_day[k[:3]].append(off)
        by_day[run].append(off)
    assert not original_queries.intersection((r['utc_run_date'],r['origin'],r['destination'],int(r['days_out'])) for r in missing)

    # Daily aggregation prevents multiple observed runs overweighting a date.
    daily = defaultdict(list)
    for r in originals:
        if r['Flight_Category']=='Cheapest' and r['Scrape_Timestamp'][:10] < '2026-12-30' and number(r['Price_INR']) > 0:
            daily[(r['Source_City'],r['Destination_City'],int(r['Days_to_Departure']),r['Scrape_Timestamp'][:10])].append(float(r['Price_INR']))
    routeh, route, originh, alldays = defaultdict(list),defaultdict(list),defaultdict(list),[]
    for (o,d,h,b),values in daily.items():
        v = date.fromisoformat(b),statistics.median(values)
        routeh[o,d,h].append(v); route[o,d].append(v); originh[o,h].append(v); alldays.append(v)
    for index in [routeh,route,originh]:
        for vals in index.values(): vals.sort()
    alldays.sort()

    def predict(o,d,h,b):
        day = date.fromisoformat(b)
        pools = [(routeh.get((o,d,h),[]),21,3,'route_horizon_21d_median_min3'),
                 (routeh.get((o,d,h),[]),21,1,'route_horizon_21d_median_sparse'),
                 (routeh.get((o,d,h),[]),180,3,'route_horizon_180d_median'),
                 (route.get((o,d),[]),21,3,'route_21d_median'),
                 (originh.get((o,h),[]),21,3,'origin_horizon_21d_median'),
                 (alldays,21,1,'global_21d_median')]
        for pool,lookback,minimum,method in pools:
            points = [(x,p) for x,p in pool if day-timedelta(days=lookback) <= x < day]
            if len(points)>=minimum:
                return statistics.median(p for _,p in points),method,len(points),max(x for x,_ in points).isoformat()
        raise ValueError('No prior-only support')

    # All category templates predate the gap. Select historical query groups,
    # never future provider responses or post-gap flight metadata.
    grouped = defaultdict(dict)
    for path,line,r in past:
        if r['Scrape_Timestamp'][:7] > '2026-11':
            continue  # June-November are the requested six-month template pool.
        k = r['Run_Id'],r['Source_City'],r['Destination_City'],r['Days_to_Departure'],r['Departure_Date']
        grouped[k][r['Flight_Category']] = path,line,r
    pools = [defaultdict(list) for _ in range(4)]
    for k,g in grouped.items():
        if not {'Best','Cheapest','Median'} <= g.keys(): continue
        valid = True
        for _,_,r in g.values():
            try:
                dep=datetime.fromisoformat(r['Departure_ISO']); arr=datetime.fromisoformat(r['Arrival_ISO'])
                elapsed=(arr-dep).total_seconds()/60
                duration=number(r['Total_Duration_Mins'])
                if not (0 < duration <= elapsed <= 2880): valid=False
            except (ValueError,TypeError): valid=False
        if not valid: continue
        r=g['Cheapest'][2]; o,d,h=r['Source_City'],r['Destination_City'],int(r['Days_to_Departure'])
        weekday=date.fromisoformat(r['Departure_Date']).weekday()
        for idx,pk in enumerate([(o,d,h,weekday),(o,d,h),(o,d),(o,)]): pools[idx][pk].append(g)
    global_templates=[g for groups in pools[2].values() for g in groups]
    assert global_templates

    # Chronological calibration and subsequent evaluation of the precise fare
    # hierarchy used below, without provider prices or same-day original inputs.
    calibration, evaluated, holdout = [], [], []
    for (o,d,h,b),values in daily.items():
        if not '2026-12-08' <= b <= '2026-12-29': continue
        actual=statistics.median(values); pred,method,n,last=predict(o,d,h,b)
        assert last < b
        if b <= '2026-12-15': calibration.append(abs(math.log(actual/pred)))
        else: evaluated.append((o,d,h,b,actual,pred,method,n,last))
    q=quantile(calibration,.8)
    for o,d,h,b,a,p,m,n,last in evaluated:
        holdout.append(dict(origin=o,destination=d,days_out=h,booking_date_india=b,
            actual_cheapest_inr=a,estimate_inr=p,method=m,past_observations=n,latest_input_booking_date=last,
            interval_lower_inr=p*math.exp(-q),interval_upper_inr=p*math.exp(q)))
    write(OUT/'synthetic_fare_chronological_holdout.csv',holdout,list(holdout[0]))

    synthetic, sidecar = [], []
    for target in sorted(missing,key=lambda r:(r['utc_run_date'],r['origin'],r['destination'],int(r['days_out']))):
        run,o,d,h=target['utc_run_date'],target['origin'],target['destination'],int(target['days_out'])
        k=run,o,d,h; ident='|'.join(map(str,k)); uid=digest(ident)[:16]
        if k in failed:
            depday=date.fromisoformat(failed[k]); booking=depday-timedelta(days=h)
            date_method='exact_logged_requested_departure'; date_support=1; date_agreement=1.0
        else:
            offsets=by_route_day.get((run,o,d)) or by_day.get(run) or [0]
            counts=Counter(offsets); off=sorted(counts,key=lambda x:(-counts[x],x))[0]
            booking=date.fromisoformat(run)+timedelta(days=off); depday=booking+timedelta(days=h)
            date_method='inferred_same_run_route_majority' if (run,o,d) in by_route_day else 'inferred_same_run_day_majority'
            date_support=len(offsets); date_agreement=counts[off]/len(offsets)
        choices=[]; template_method=''
        for idx,pk in enumerate([(o,d,h,depday.weekday()),(o,d,h),(o,d),(o,)]):
            if pools[idx].get(pk): choices=pools[idx][pk]; template_method=['route_horizon_departure_weekday','route_horizon','route','origin_only'][idx]; break
        if not choices: choices=global_templates; template_method='global_route_transfer'
        group=choices[int(digest(ident+'template'),16)%len(choices)]
        if k in provider:
            anchor=float(provider[k]['historical_price_inr']); fare_method='retrospective_provider_daily_proxy'
            n=1; last=''; provider_id=provider[k]['search_id']
        else:
            anchor,fare_method,n,last=predict(o,d,h,booking.isoformat()); provider_id=''
        cheapest=number(group['Cheapest'][2]['Price_INR'],1)
        ratios={cat:max(1.0,number(group[cat][2]['Price_INR'],cheapest)/cheapest) for cat in ['Best','Cheapest','Median']}
        ratios['Cheapest']=1.0
        for cat in ['Best','Cheapest','Median']:
            path,line,template=group[cat]
            r=dict(template)
            olddep=datetime.fromisoformat(template['Departure_ISO']); oldarr=datetime.fromisoformat(template['Arrival_ISO'])
            dep=datetime.combine(depday,olddep.time())
            elapsed=int(round((oldarr-olddep).total_seconds()/60))
            duration=int(number(template['Total_Duration_Mins']))
            arr=dep+timedelta(minutes=elapsed)
            # Both airports in the supported source data use India local time.
            # Elapsed duration includes layovers; schema total duration sums legs.
            total_connection=elapsed-duration
            stops=int(number(template['Number_of_Stops']))
            if stops == 0:
                duration=elapsed; total_connection=0
                first_layover=''; first_layover_method='inapplicable_nonstop'
            elif stops == 1:
                first_layover=str(total_connection)
                first_layover_method='single_connection_from_elapsed_minus_leg_sum'
            elif template['Layover_Duration_Mins']:
                first_layover=str(max(0,min(total_connection,int(number(template['Layover_Duration_Mins'])))))
                first_layover_method='template_first_connection_bounded_by_total_connection'
            else:
                first_layover=str(round(total_connection/stops))
                first_layover_method='synthetic_equal_share_of_total_connection_unknown_first_layover'
            raw_price=max(1,round(anchor*ratios[cat]))
            generated_price=max(1000,min(200000,raw_price))
            carbon=max(1,int(number(template['CO2_Emissions_Kg'],100)))
            typical=max(1,int(number(template['Carbon_Typical_g'],carbon*1000)))
            r.update(Schema_Version='4',Scrape_Timestamp=f'{booking.isoformat()} 12:00:00',
                Days_to_Departure=str(h),Departure_Date=depday.isoformat(),Day_of_Week=depday.strftime('%A'),
                Booking_Day_Of_Week=booking.strftime('%A'),Departure_Time=dep.strftime('%I:%M %p').lstrip('0'),
                Departure_ISO=dep.isoformat(),Departure_Hour=str(dep.hour),
                Arrival_Time=arr.strftime('%I:%M %p').lstrip('0'),Arrival_ISO=arr.isoformat(),
                Is_Weekend_Departure=str(int(depday.weekday()>=5)),Is_Overnight=str(int(arr.date()>dep.date())),
                Source_City=o,Destination_City=d,Airline=template['Airline'] or 'SYNTHETIC AIRLINE',
                Flight_Number='SYN-'+uid[:10]+'-'+cat[0],Aircraft=template['Aircraft'] or 'SYNTHETIC AIRCRAFT',
                Total_Duration_Mins=str(duration),Number_of_Stops=str(stops),
                Layover_City=template['Layover_City'] if stops else '',Layover_Duration_Mins=first_layover,
                Self_Transfer=str(int(number(template['Self_Transfer']))),CO2_Emissions_Kg=str(carbon),
                CO2_Delta_Pct=str(round((carbon*1000/typical-1)*100)),Num_Results=str(max(2,int(number(group['Cheapest'][2]['Num_Results'],2)))),
                Data_Source='synthetic-bootstrap',Flight_Category=cat,Price_INR=str(generated_price),
                Carbon_Typical_g=str(typical),Currency='INR',Cabin_Class=template['Cabin_Class'] or 'economy',
                Run_Id='SYNTHETIC_'+run.replace('-','')+'_'+uid)
            synthetic.append(r)
            sidecar.append(dict(synthetic_row_1based=len(synthetic),synthetic_run_id=r['Run_Id'],category_proxy=cat,
                utc_run_date=run,origin=o,destination=d,days_out=h,booking_date_india=booking.isoformat(),
                departure_date=depday.isoformat(),date_method=date_method,date_evidence_n=date_support,
                date_evidence_agreement=date_agreement,scrape_time_method='fictional_12_noon_india_not_actual_run_time',
                template_method=template_method,template_source_csv=path,template_source_line=line,
                template_original_run_id=template['Run_Id'],template_original_route=template['Source_City']+'-'+template['Destination_City'],
                template_original_departure=template['Departure_Date'],
                itinerary_method='resampled_and_retimed_historical_template_not_actual_flight',
                total_connection_minutes_all_stops=total_connection,
                first_layover_method=first_layover_method,
                original_template_leg_duration=template['Total_Duration_Mins'],
                fare_method=fare_method,provider_search_id=provider_id,fare_support_n=n,latest_fare_input_booking_date=last,
                cheapest_anchor_inr=anchor,category_template_price_ratio=ratios[cat],
                unclipped_generated_price_inr=raw_price,generated_price_clipped_to_schema_band=generated_price!=raw_price,
                num_results_method='synthetic_underlying_priced_result_count_from_cheapest_template_min2_not_category_row_count',
                indicative_80pct_lower_inr=round(anchor*ratios[cat]*math.exp(-q),2),
                indicative_80pct_upper_inr=round(anchor*ratios[cat]*math.exp(q),2),
                interval_scope='empirical_original_only_fare_model_not_validated_for_provider_category_or_date_uncertainty',
                carbon_aircraft_results_metadata='synthetic_template_values_not_measurements',
                synthetic_fields='ALL_COLUMNS_are_generated_or_transferred_in_this_row',
                original_observation=False))

    assert len(synthetic)==len(missing)*3
    for r, provenance in zip(synthetic, sidecar):
        dep=datetime.fromisoformat(r['Departure_ISO']);arr=datetime.fromisoformat(r['Arrival_ISO'])
        assert r['Data_Source']=='synthetic-bootstrap' and r['Run_Id'].startswith('SYNTHETIC_')
        assert dep < arr and dep.date().isoformat()==r['Departure_Date']
        assert (dep.date()-date.fromisoformat(r['Scrape_Timestamp'][:10])).days==int(r['Days_to_Departure'])
        connection=int((arr-dep).total_seconds()/60)-int(r['Total_Duration_Mins'])
        assert connection==provenance['total_connection_minutes_all_stops']
        if int(r['Number_of_Stops'])==0:
            assert r['Layover_Duration_Mins']=='' and connection==0
        elif int(r['Number_of_Stops'])==1:
            assert connection==int(r['Layover_Duration_Mins'])
        else:
            assert 0 <= int(r['Layover_Duration_Mins']) <= connection
        assert 1000<=int(r['Price_INR'])<=200000
    for i in range(0,len(synthetic),3):
        best,cheap,median=synthetic[i:i+3]
        assert int(cheap['Price_INR'])<=int(best['Price_INR']) and int(cheap['Price_INR'])<int(median['Price_INR'])
        assert len({r['Num_Results']for r in [best,cheap,median]})==1 and int(cheap['Num_Results'])>=2
    write(OUT/'SYNTHETIC_ONLY_gap_bootstrap_33_columns.csv',synthetic,fields)
    write(OUT/'SYNTHETIC_ONLY_gap_row_provenance.csv',sidecar,list(sidecar[0]))
    write(OUT/'COMBINED_REAL_AND_SYNTHETIC_training_copy.csv',originals+synthetic,fields)
    noflights=[dict(source_csv=path,source_line=line,original_run_id=r['Run_Id'],scrape_timestamp=r['Scrape_Timestamp'],
                   origin=r['Source_City'],destination=r['Destination_City'],days_out=r['Days_to_Departure'],
                   status='unverified_original_NoFlights_preserved_not_zero_fare_not_replaced')
               for (path,line),r in zip(sources,originals)
               if r['Flight_Category']=='NoFlights' and '20261216' <= r['Run_Id'][:8] <= '20261229']
    write(OUT/'UNVERIFIED_ORIGINAL_NoFlights_gap_flags.csv',noflights,list(noflights[0]))
    # Ensure combined source observations retain every field unchanged and exact
    # order after CSV round-trip; no canonical originals are rewritten.
    with (OUT/'COMBINED_REAL_AND_SYNTHETIC_training_copy.csv').open() as f:
        check=csv.DictReader(f)
        for expected in originals: assert next(check)==expected
        assert sum(1 for _ in check)==len(synthetic)
    metrics=dict(calibration_booking_dates=['2026-12-08','2026-12-15'],holdout_booking_dates=['2026-12-16','2026-12-29'],
                 calibration_n=len(calibration),holdout_n=len(evaluated),
                 mae_inr=statistics.mean(abs(a-p) for _,_,_,_,a,p,_,_,_ in evaluated),
                 mape=statistics.mean(abs(a-p)/a for _,_,_,_,a,p,_,_,_ in evaluated),
                 nominal_interval=.8,empirical_interval_coverage=statistics.mean(p*math.exp(-q)<=a<=p*math.exp(q) for _,_,_,_,a,p,_,_,_ in evaluated),
                 calibration_absolute_log_error_quantile=q,
                 warning='Surviving-observation holdout only; synthetic itinerary/category/date quality is not validated.')
    outputs={p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in OUT.glob('*.csv') if p.name.startswith(('SYNTHETIC_','COMBINED_','UNVERIFIED_','synthetic_fare_'))}
    manifest=dict(created_at_utc=datetime.now(timezone.utc).isoformat(),seed=SEED,inputs=INPUTS,outputs=outputs,
        real_original_rows=len(originals),synthetic_rows=len(synthetic),synthetic_queries=len(missing),
        categories_per_synthetic_query=['Best','Cheapest','Median'],
        category_semantics='Three fictional category proxies per missing query; no actual provider ranking or count was recovered.',
        noflights_preserved_and_flagged=len(noflights),
        date_method_counts_queries=dict(Counter(r['date_method'] for r in sidecar if r['category_proxy']=='Cheapest')),
        fare_method_counts_queries=dict(Counter(r['fare_method'] for r in sidecar if r['category_proxy']=='Cheapest')),
        template_method_counts_queries=dict(Counter(r['template_method'] for r in sidecar if r['category_proxy']=='Cheapest')),
        first_layover_method_counts_rows=dict(Counter(r['first_layover_method'] for r in sidecar)),
        price_band_clipped_rows=sum(r['generated_price_clipped_to_schema_band'] for r in sidecar),
        full_schema_columns=fields,production_files_modified=False,network_calls=0,
        validation=metrics,
        limitations=[
          'All generated rows are fictional bootstrap examples, including airline, times, aircraft, emissions, results, and category labels.',
          'Data_Source and Run_Id identify every synthetic row; provenance sidecar is required when sharing the copy.',
          'The combined CSV retains all June-December original rows, including original blanks and unverified NoFlights. Only generated rows are filled.',
          'Nonstop layover city and duration remain empty because they are inapplicable.',
          'Layover_Duration_Mins is the FIRST connection only; all-stop connection minutes are separately recorded in provenance. Unknown multi-stop first connections use a flagged equal-share fiction.',
          'Generated fares are clipped to the schema1000–200000INR band; unclipped values and clipping flags remain in provenance.',
          'Timestamps at noon are fictional date carriers, not reconstructions of actual collection time; UTC run date is stored only in sidecar.',
          'Provider anchors are retrospective daily fare proxies, not original cheapest itinerary quotes and not contemporaneous forecast features.',
          'Exact failed-query dates cover2856targets; remaining2230date identities are inferred with recorded empirical agreement, not calibrated probabilities.',
          'All templates are June-November; sparse routes can transfer origin-only or global itinerary templates and are unsuitable for real route-duration inference.',
          'Best and Median prices use historical category ratios above the cheapest anchor; provider ranking, real availability and Num_Results are invented.',
          'Synthetic rows are unsuitable as validation/test ground truth. Evaluate forecasts only on original observations with time splits.',
          'Fare holdout does not validate provider target interchangeability, flight-level fields, generated category distributions, or inferred dates.',
          'Canonical data, cron, production code, secrets, and API endpoints are untouched by this script.'
        ])
    (OUT/'SYNTHETIC_BOOTSTRAP_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k not in ['inputs','outputs','limitations','full_schema_columns']},indent=2))


if __name__=='__main__': main()
