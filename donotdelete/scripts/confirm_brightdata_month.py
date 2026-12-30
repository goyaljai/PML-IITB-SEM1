"""Confirm dashboard free balances for this UTC month (no API requests).

Example: python scripts/confirm_brightdata_month.py --month 2027-01 \
    --remaining account_1=5000 --remaining account_2=5000 --remaining account_3=5000

Run only after checking each account's actual dashboard balance. Other account
usage must be included. Keep the quota DB and its .initialized marker backed up.
"""
import argparse
import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scraper.brightdata import read_accounts


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--month', required=True)
    args.add_argument('--remaining', action='append', required=True, metavar='ACCOUNT=CREDITS')
    args.add_argument('--renewal-policy', choices=('manual', 'operator_assumed_monthly_free'),
                      help='Explicitly select manual confirmation or the operator-assumed recurring 5,000-credit allowance')
    args.add_argument('--credentials', type=Path, default=Path('/root/.config/pml-flight-debug/brightdata.json'))
    args.add_argument('--database', type=Path, default=Path('/root/.config/pml-flight-debug/brightdata-usage.sqlite'))
    opt = args.parse_args()
    if opt.month != datetime.now(timezone.utc).strftime('%Y-%m'):
        args.error('Only the current UTC month may be confirmed')
    read_accounts(opt.credentials)  # validates private file and duplicate keys
    document = json.loads(opt.credentials.read_text())
    balances = {}
    for item in opt.remaining:
        try:
            name, value = item.split('=', 1)
            value = int(value)
            if not 0 <= value <= 5000 or name in balances:
                raise ValueError
            balances[name] = value
        except ValueError:
            args.error('Use unique ACCOUNT=CREDITS entries; credits must be 0..5000')
    known = {a['name'] for a in document['accounts'] if a.get('api_key')}
    if balances.keys() - known:
        args.error('Unknown or unconfigured account')
    # Adjust an existing month's usage only upward. Never erase reservations.
    if opt.database.exists():
        with sqlite3.connect(opt.database, timeout=5) as db:
            db.execute('BEGIN IMMEDIATE')
            for name, remaining in balances.items():
                db.execute('UPDATE usage SET used=MAX(used,?) WHERE month=? AND account=?',
                           (5000-remaining,opt.month,name))
    for account in document['accounts']:
        if account['name'] in balances:
            account.update(verified_month=opt.month,monthly_limit=4900,
                           initial_requests=5000-balances[account['name']],
                           quota_evidence='Operator-confirmed dashboard balance at '+datetime.now(timezone.utc).isoformat())
            # A remaining balance under the 100-credit reserve disables use.
            account['initial_requests'] = min(4900, account['initial_requests'])
            if opt.renewal_policy:
                account['renewal_policy'] = opt.renewal_policy
                if opt.renewal_policy == 'operator_assumed_monthly_free':
                    account['monthly_credit_assumption'] = 5000
    fd, temp = tempfile.mkstemp(dir=opt.credentials.parent, prefix='.quota-confirmation-')
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,'w') as stream:
            json.dump(document,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
        os.replace(temp,opt.credentials)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    print(json.dumps({'verified_month':opt.month,'accounts':list(balances),'reserve_per_account':100}))


if __name__ == '__main__':
    main()
