"""Quota persistence/concurrency and fail-closed transport checks, offline."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from scraper import adapter
from scraper.brightdata import QuotaUnavailable, read_accounts, reserve_account, search


def accounts(limit=2, initial=0):
    month = datetime.now(timezone.utc).strftime('%Y-%m')
    return [dict(name=f'account_{i}', api_key=f'dummy-{i}', zone='test', verified_month=month,
                 monthly_limit=limit, initial_requests=initial) for i in (1,2)]


def test_round_robin_survives_connections_and_exhausts(tmp_path):
    db = tmp_path/'usage.sqlite'
    config = accounts()
    assert [reserve_account(config,db)['name'] for _ in range(4)] == ['account_1','account_2'] * 2
    with pytest.raises(QuotaUnavailable, match='exhausted'):
        reserve_account(config,db)
    assert db.stat().st_mode & 0o777 == 0o600


def test_concurrent_reservations_do_not_overspend(tmp_path):
    db = tmp_path/'usage.sqlite'
    def reserve(_):
        try:
            return reserve_account(accounts(limit=5),db)['name']
        except QuotaUnavailable:
            return None
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(reserve,range(20)))
    assert results.count('account_1') == results.count('account_2') == 5
    assert results.count(None) == 10


def test_initial_usage_is_not_reset_on_reopen_or_key_rotation(tmp_path):
    db = tmp_path/'usage.sqlite'
    config = accounts(limit=2,initial=1)
    reserve_account(config,db)
    config[0]['api_key']='rotated-key'
    reserve_account(config,db)
    with pytest.raises(QuotaUnavailable):
        reserve_account(config,db)


def test_month_rollover_requires_new_verification(tmp_path):
    with pytest.raises(QuotaUnavailable, match='verified'):
        reserve_account(accounts(),tmp_path/'usage.sqlite',month='2099-01')


def test_authorized_recurring_allowance_rolls_over_without_changing_previous_usage(tmp_path):
    config = accounts(limit=10, initial=8)[:1]
    config[0].update(verified_month='2026-12', renewal_policy='operator_assumed_monthly_free', monthly_credit_assumption=5000)
    db = tmp_path/'usage.sqlite'
    reserve_account(config, db, month='2026-12')
    reserve_account(config, db, month='2027-01')
    reserve_account(config, db, month='2027-01')
    with sqlite3.connect(db) as conn:
        assert dict(conn.execute('SELECT month,used FROM usage')) == {'2026-12':9, '2027-01':2}
    with pytest.raises(QuotaUnavailable):
        reserve_account(config, db, month='2026-11')


def test_recurring_month_cannot_reset_usage_by_reopening_or_changing_key(tmp_path):
    config = accounts(limit=2)[:1]
    config[0].update(verified_month='2026-12', renewal_policy='operator_assumed_monthly_free', monthly_credit_assumption=5000)
    db = tmp_path/'usage.sqlite'
    reserve_account(config, db, month='2027-01')
    config[0]['api_key'] = 'replacement-key'
    reserve_account(config, db, month='2027-01')
    with pytest.raises(QuotaUnavailable, match='exhausted'):
        reserve_account(config, db, month='2027-01')


@pytest.mark.parametrize('changes', [
    {'renewal_policy':'unknown'},
    {'renewal_policy':'operator_assumed_monthly_free'},
    {'renewal_policy':'operator_assumed_monthly_free','monthly_credit_assumption':4000},
])
def test_implicit_or_invalid_recurring_authorization_is_rejected(tmp_path, changes):
    config=accounts();config[0].update(changes)
    p=tmp_path/'private.json';p.write_text(json.dumps({'accounts':config}));p.chmod(0o600)
    with pytest.raises(adapter.AdapterError):
        read_accounts(p)


def test_corrupt_ledger_does_not_reset_usage(tmp_path):
    db = tmp_path/'usage.sqlite';db.write_bytes(b'corrupted')
    with pytest.raises(QuotaUnavailable, match='ledger'):
        reserve_account(accounts(),db)
    assert db.read_bytes() == b'corrupted'


def test_lost_ledger_fails_closed(tmp_path):
    db=tmp_path/'usage.sqlite'
    reserve_account(accounts(),db)
    db.unlink()
    with pytest.raises(QuotaUnavailable,match='missing'):
        reserve_account(accounts(),db)


def test_credentials_permissions_and_duplicate_keys(tmp_path):
    p=tmp_path/'secret.json';config=accounts()
    p.write_text(json.dumps({'accounts':config}));p.chmod(0o644)
    with pytest.raises(adapter.AdapterError,match='private'):
        read_accounts(p)
    p.chmod(0o600)
    assert len(read_accounts(p))==2
    config[1]['api_key']=config[0]['api_key']
    p.write_text(json.dumps({'accounts':config}))
    with pytest.raises(adapter.AdapterError,match='Invalid'):
        read_accounts(p)


def test_quota_unavailable_is_not_retried(tmp_path, monkeypatch):
    # search_flights installs a runtime patch; restore parser state so the
    # upstream-source guard test remains independent of collection order.
    from fast_flights import parser
    monkeypatch.setattr(parser, 'parse_js', parser.parse_js)
    monkeypatch.setattr(adapter, '_PARSER_PATCHED', False)
    with patch('scraper.brightdata.search',side_effect=QuotaUnavailable('empty')) as fetch:
        with pytest.raises(QuotaUnavailable):
            adapter.search_flights(origin='BOM',destination='DEL',date_str='2027-01-06',
                                   fetch_provider='brightdata',brightdata_credentials=tmp_path/'creds',
                                   brightdata_quota_db=tmp_path/'ledger',sleep_fn=lambda _:None)
    assert fetch.call_count==1


def test_verification_page_reserves_budget_but_never_returns_fares(tmp_path):
    config=tmp_path/'secret.json';config.write_text(json.dumps({'accounts':accounts()}));config.chmod(0o600)
    from fast_flights import create_filter,FlightQuery,Passengers
    q=create_filter(flights=[FlightQuery(date='2027-01-06',from_airport='BOM',to_airport='DEL')],
                    trip='one-way',seat='economy',passengers=Passengers(adults=1),currency='INR')
    class Response:
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def read(self,*a):return b'<title>Verifying...</title>'
    db=tmp_path/'usage.sqlite'
    with patch('scraper.brightdata.urlopen',return_value=Response()):
        with pytest.raises(adapter.InvalidFlightResponse):search(q,config,db,30)
    with sqlite3.connect(db) as conn:
        assert conn.execute('SELECT SUM(used) FROM usage').fetchone()[0]==1


@pytest.mark.parametrize('failure', [adapter.AdapterError('provider unavailable'), QuotaUnavailable('quota exhausted')])
def test_fallback_is_per_search_and_never_reenters_provider(tmp_path, monkeypatch, failure):
    from tests.test_adapter import _make_fake_flight
    monkeypatch.setattr(adapter,'_install_parser_patch',lambda:None)
    with patch('scraper.brightdata.search',side_effect=failure) as primary, patch(
        'fast_flights.get_flights',return_value=[_make_fake_flight()]) as direct:
        result=adapter.search_flights(origin='BOM',destination='DEL',date_str='2026-06-25',
            fetch_provider='brightdata',brightdata_direct_fallback=True,
            brightdata_credentials=tmp_path/'secret',brightdata_quota_db=tmp_path/'usage',
            max_attempts=2,sleep_fn=lambda _:None)
    assert result[0].price==7876
    assert direct.call_count==1
    assert primary.call_count==(1 if isinstance(failure,QuotaUnavailable) else 2)


@pytest.mark.parametrize('bad_result', ['wrong_route', 'empty'])
def test_fallback_does_not_accept_wrong_or_empty_result(tmp_path,monkeypatch,bad_result):
    from tests.test_adapter import _make_fake_flight
    monkeypatch.setattr(adapter,'_install_parser_patch',lambda:None)
    flights=[] if bad_result=='empty' else [_make_fake_flight(origin='DEL',destination='BOM')]
    with patch('scraper.brightdata.search',side_effect=QuotaUnavailable('empty')),patch(
        'fast_flights.get_flights',return_value=flights):
        with pytest.raises(adapter.AdapterError) as error:
            adapter.search_flights(origin='BOM',destination='DEL',date_str='2026-06-25',
                fetch_provider='brightdata',brightdata_direct_fallback=True,
                brightdata_credentials=tmp_path/'secret',brightdata_quota_db=tmp_path/'usage',
                max_attempts=2,sleep_fn=lambda _:None)
        assert not isinstance(error.value,adapter.FlightsNotFound)


@pytest.mark.parametrize('provider,verify', [('brightdata',False), ('direct',True)])
def test_upstream_not_found_service_error_cannot_become_no_flights(tmp_path,monkeypatch,provider,verify):
    from fast_flights import FlightsNotFound as UpstreamNotFound
    monkeypatch.setattr(adapter,'_install_parser_patch',lambda:None)
    failure=UpstreamNotFound('no flights found; received error')
    with patch('scraper.brightdata.search',side_effect=failure),patch('fast_flights.get_flights',side_effect=failure):
        with pytest.raises(adapter.InvalidFlightResponse):
            adapter.search_flights(origin='BOM',destination='DEL',date_str='2027-01-06',
                fetch_provider=provider,verify_identity=verify,max_attempts=1,
                brightdata_credentials=tmp_path/'secret',brightdata_quota_db=tmp_path/'ledger',
                sleep_fn=lambda _:None)


def test_month_confirmation_never_erases_existing_usage(tmp_path,monkeypatch):
    import importlib.util
    import sys
    script=Path(__file__).parents[1]/'scripts/confirm_brightdata_month.py'
    spec=importlib.util.spec_from_file_location('confirm_month',script)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    secret=tmp_path/'secret.json';secret.write_text(json.dumps({'accounts':accounts(limit=20)}));secret.chmod(0o600)
    db=tmp_path/'usage.sqlite';reserve_account(accounts(limit=20),db)
    month=datetime.now(timezone.utc).strftime('%Y-%m')
    for remaining in (4990,5000):
        monkeypatch.setattr(sys,'argv',[str(script),'--credentials',str(secret),'--database',str(db),
            '--month',month,'--remaining',f'account_1={remaining}'])
        module.main()
        with sqlite3.connect(db) as conn:
            assert conn.execute("SELECT used FROM usage WHERE account='account_1'").fetchone()[0]==10


def test_month_confirmation_rejects_future_month(tmp_path,monkeypatch):
    import runpy,sys
    script=Path(__file__).parents[1]/'scripts/confirm_brightdata_month.py'
    monkeypatch.setattr(sys,'argv',[str(script),'--month','2099-01','--remaining','account_1=5000'])
    with pytest.raises(SystemExit) as error:runpy.run_path(str(script),run_name='__main__')
    assert error.value.code==2


@pytest.mark.parametrize('policy', ['manual', 'operator_assumed_monthly_free'])
def test_operator_can_select_monthly_renewal_policy(tmp_path,monkeypatch,policy):
    import runpy,sys
    script=Path(__file__).parents[1]/'scripts/confirm_brightdata_month.py'
    secret=tmp_path/'secret.json'
    secret.write_text(json.dumps({'accounts':accounts()}));secret.chmod(0o600)
    month=datetime.now(timezone.utc).strftime('%Y-%m')
    monkeypatch.setattr(sys,'argv',[str(script),'--credentials',str(secret),
        '--database',str(tmp_path/'usage.sqlite'),'--month',month,
        '--remaining','account_1=5000','--renewal-policy',policy])
    runpy.run_path(str(script),run_name='__main__')
    selected=[a for a in read_accounts(secret) if a['name']=='account_1']
    assert selected[0]['renewal_policy']==policy
    if policy=='operator_assumed_monthly_free':
        assert selected[0]['monthly_credit_assumption']==5000
        reserve_account(selected,tmp_path/'usage.sqlite',month='2099-01')
    else:
        with pytest.raises(QuotaUnavailable):
            reserve_account(selected,tmp_path/'usage.sqlite',month='2099-01')
