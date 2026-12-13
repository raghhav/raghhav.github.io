"""Builds the profit dashboard's database (profit.enc.json) from three daily files.

  python3 make_profit.py DATA_DIR

DATA_DIR holds (none of these are committed; they stay in the Claude project):
  amazon_daily.csv     one row per Pacific-time day from Seller Central transactions
                       (sales by order date; refunds, fees and reimbursements by posting date)
  ads_daily.csv        date,spend  from the Ads console (spend before tax)
  traffic_daily.csv    date,sessions  from Business Reports
  config.json          {"today": "YYYY-MM-DD", "asof": "...", "adTax": 0.18,
                        "batches": [{"name":..., "units": N, "usd": cost}, ...], "notes": [...]}

Pen cost is first-in, first-out by batch: the first batch's pens are used up by the
units sold and the pens Amazon lost or damaged, in date order, then the next batch.
The output is locked with build.py's public key, so only the page with the password opens it.
"""
import csv, json, os, sys, subprocess, tempfile
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1]
cfg = json.load(open(os.path.join(src, 'config.json')))

amz = {r['d']: r for r in csv.DictReader(open(os.path.join(src, 'amazon_daily.csv')))}
ads = {r['date']: float(r['spend']) for r in csv.DictReader(open(os.path.join(src, 'ads_daily.csv')))}
ads_est = {r['date'] for r in csv.DictReader(open(os.path.join(src, 'ads_daily.csv'))) if r.get('estimated') == '1'}
traffic = {r['date']: int(r['sessions']) for r in csv.DictReader(open(os.path.join(src, 'traffic_daily.csv')))}

first = min(list(amz) + list(ads))
today = cfg['today']
F = ['units', 'orders', 'sales', 'ship', 'promo', 'refund', 'refFees', 'refUnits', 'referral', 'fba', 'storage', 'sub', 'inbound',
     'otherFee', 'reimb', 'liq', 'lostUnits', 'pendUnits', 'pendSales', 'pendFees']

# first-in, first-out pen cost
batches = [dict(b) for b in cfg['batches']]
bi, left = 0, batches[0]['units']
def take(n):
    """cost of the next n pens, first in first out (n may be negative: pens coming back)"""
    global bi, left
    if n <= 0:
        return n * batches[bi]['usd']
    cost = 0.0
    while n > 0:
        if left <= 0 and bi < len(batches) - 1:
            bi += 1; left = batches[bi]['units']
        k = n if bi == len(batches) - 1 else min(n, left)
        cost += k * batches[bi]['usd']; left -= k; n -= k
    return cost

cols = ['d'] + F + ['ads', 'adsEst', 'cogs', 'cogsLost', 'sessions', 'cost']
rows = []
d = date.fromisoformat(first)
while d.isoformat() <= today:
    k = d.isoformat()
    a = amz.get(k, {})
    v = {f: float(a.get(f, 0) or 0) for f in F}
    sold = v['units'] + v['pendUnits']
    cogs = take(round(sold))
    lost = take(round(v['lostUnits']))
    spend = ads.get(k, 0.0)
    unit_cost = batches[bi]['usd']
    rows.append([k] + [round(v[f], 2) for f in F] + [round(spend, 2), round(spend, 2) if k in ads_est else 0, round(cogs, 2), round(lost, 2), traffic.get(k, 0), unit_cost])
    d += timedelta(days=1)

# date ranges for each batch's cost, for the page's "pen cost" line
cogs_ranges, cur = [], None
for r in rows:
    c = r[-1]
    if cur is None or cur['usd'] != c:
        cur = {'from': r[0], 'to': r[0], 'usd': c}; cogs_ranges.append(cur)
    else:
        cur['to'] = r[0]

out = {'v': 1, 'asof': cfg['asof'], 'today': today, 'first': first, 'last': today, 'adTax': cfg['adTax'],
       'cols': cols, 'days': rows, 'cogs': cogs_ranges, 'notes': cfg['notes']}
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as t:
    json.dump(out, t, separators=(',', ':'))
subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), 'lock', t.name, os.path.join(HERE, 'profit.enc.json')], check=True)
if os.environ.get('KEEP_PLAIN'):
    os.replace(t.name, os.environ['KEEP_PLAIN'])
else:
    os.unlink(t.name)
print('days', len(rows), 'from', first, 'to', today)
