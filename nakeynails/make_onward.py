"""Builds the monthly part of the page's data (November 2026 onward) from the
accounts files, then locks it. Usage:

  python3 make_onward.py DATA_DIR        # writes onward.enc.json next to this file

DATA_DIR must hold: nakeynails-pnl-monthly-2026-11-onward.csv,
nakeynails-balance-sheet-monthly-2026-11-onward.csv, ledger-2026-11-onward.csv,
amazon-transactions-monthly-usd.csv, ads-restatement-2026-02-to-2026-10.csv, the latest balances CSV (balances.csv) and
notes.json ({"asof": "...", "end": "30 Dec" (only when the last month is still running), "pens": <pens in stock>, "notes": [[title, text], ...]}).
Everything up to October 2026 is already locked in base.enc.json.
"""
import csv, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
KEY = {'Stock – inventory at cost': 'stock', 'Amazon balance shown in Seller Central': 'ar_rel', 'Sales Amazon is still holding back': 'ar_held',
       'Total assets': 'assets', 'Owner contributions – Raghhav MS': 'contrib', 'Amazon payouts taken out – Raghhav MS': 'payouts',
       'Current year earnings': 'cye', 'Retained earnings': 'ret', 'Total equity': 'equity', 'Ads used, not billed yet': 'adsdue'}
def build(d):
    rd = lambda n: list(csv.DictReader(open(os.path.join(d, n), encoding='utf-8')))
    pnl = [[float(r['order']), r['month'], float(r['amount'])] for r in rd('nakeynails-pnl-monthly-2026-11-onward.csv')]
    bs = {}
    for r in rd('nakeynails-balance-sheet-monthly-2026-11-onward.csv'):
        if r['line'] in KEY: bs.setdefault(r['month'], {'month': r['month']})[KEY[r['line']]] = float(r['amount'])
    # changes to months already locked in base.enc.json (ads counted in the month they ran)
    adj = {}
    f = os.path.join(d, 'ads-restatement-2026-02-to-2026-10.csv')
    if not os.path.exists(f): sys.exit('ads-restatement-2026-02-to-2026-10.csv is missing: without it the page goes back to counting ads when billed')
    for r in rd('ads-restatement-2026-02-to-2026-10.csv'):
        if r['kind'] == 'pnl': pnl.append([float(r['key']), r['month'], float(r['change'])])
        else: adj.setdefault(r['month'], {})[r['key']] = float(r['change'])
    led = [[r['id'], r['date'], r['account'], r['description'], float(r['amount']), r['category'], r['vendor'], r['note']]
           for r in rd('ledger-2026-11-onward.csv') if r['business'] == 'NakeyNails' and r['group'] == 'Business']
    amz = [r for r in rd('amazon-transactions-monthly-usd.csv') if r['month'] >= '2026-11']
    notes = json.load(open(os.path.join(d, 'notes.json'), encoding='utf-8'))
    for m, row in bs.items():
        a = row['stock'] + row['ar_rel'] + row['ar_held'] - row['adsdue']; e = row['contrib'] + row['payouts'] + row['cye'] + row['ret']
        assert abs(a - e) < 0.05, ('balance sheet does not balance', m, a, e)
    return dict(pnl=pnl, bsAdj=adj, bs=sorted(bs.values(), key=lambda r: r['month']), ledger=led, amazon=amz, balances=rd('balances.csv'), asof=notes['asof'], notes=notes['notes'], pens=notes.get('pens'), end=notes.get('end'))
if __name__ == '__main__':
    data = build(sys.argv[1])
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump(data, f); tmp = f.name
    subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), 'lock', tmp, os.path.join(HERE, 'onward.enc.json')], check=True)
    os.remove(tmp)
    print('locked', len(data['pnl']), 'P&L rows,', len(data['bs']), 'month ends,', len(data['ledger']), 'transactions')
