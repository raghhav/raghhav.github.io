"""Builds the profit dashboard's database (profit.enc.json) from three daily files.

  python3 make_profit.py DATA_DIR

DATA_DIR holds (none of these are committed; they stay in the Claude project):
  amazon_daily.csv     one row per Pacific-time day from Seller Central transactions
                       (sales by order date; refunds, fees and reimbursements by posting date)
  ads_daily.csv        date,spend,estimated,sales  from the Ads console (spend before tax; sales = sales the console credits to ads)
  traffic_daily.csv    date,sessions  from Business Reports
  config.json          {"today": "YYYY-MM-DD", "asof": "...", "adTax": 0.18,
                        "batches": [{"name":..., "units": N, "usd": cost}, ...], "notes": [...]}

Pen cost is first-in, first-out by batch. Pens leave stock when they are sold (Amazon
counts free replacements as units too), when they go out in a multi-channel order
(mcfUnits), or when Amazon loses or damages them from stock or on the way in (lostUnits,
from the Lost:Warehouse, Damaged:Warehouse and Lost:Inbound reimbursements, less any
reversal). Pens that customers return in sellable condition (retUnits, from the FBA
customer returns report) go back to the front of the stock at the cost they left at.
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
ads_sales = {r['date']: float(r.get('sales') or 0) for r in csv.DictReader(open(os.path.join(src, 'ads_daily.csv')))}
traffic = {r['date']: int(r['sessions']) for r in csv.DictReader(open(os.path.join(src, 'traffic_daily.csv')))}

first = min(list(amz) + list(ads))
today = cfg['today']
F = ['units', 'orders', 'sales', 'ship', 'promo', 'refund', 'refFees', 'refUnits', 'referral', 'fba', 'storage', 'sub', 'inbound',
     'otherFee', 'reimb', 'liq', 'lostUnits', 'pendUnits', 'pendSales', 'pendFees', 'retUnits', 'mcfUnits']

# first-in, first-out pen cost: a queue of [pens, usd each]
lots = [[b['units'], b['usd']] for b in cfg['batches']]
last = lots[0][1]
def take(n):
    """cost of the next n pens leaving stock; a negative n puts pens back"""
    global last
    if n < 0:
        return -put(-n)
    cost = 0.0
    while n > 0:
        while lots and lots[0][0] <= 0:
            lots.pop(0)
        if not lots:              # more pens out than bought: keep the last cost
            cost += n * last; break
        k = min(n, lots[0][0])
        last = lots[0][1]
        cost += k * last; lots[0][0] -= k; n -= k
    return cost
def put(n):
    """pens back in stock at the cost they last left at; returns their value"""
    lots.insert(0, [n, last])
    return n * last

cols = ['d'] + F + ['ads', 'adsEst', 'cogs', 'cogsLost', 'sessions', 'cost', 'cogsMcf', 'cogsRet', 'adSales']
rows = []
d = date.fromisoformat(first)
while d.isoformat() <= today:
    k = d.isoformat()
    a = amz.get(k, {})
    v = {f: float(a.get(f, 0) or 0) for f in F}
    cogs = take(round(v['units'] + v['pendUnits']))
    mcf = take(round(v['mcfUnits']))
    lost = take(round(v['lostUnits']))
    unit_cost = last
    back = put(round(v['retUnits'])) if v['retUnits'] else 0.0
    spend = ads.get(k, 0.0)
    rows.append([k] + [round(v[f], 2) for f in F] + [round(spend, 2), round(spend, 2) if k in ads_est else 0, round(cogs, 2), round(lost, 2),
                traffic.get(k, 0), unit_cost, round(mcf, 2), round(back, 2), round(ads_sales.get(k, 0.0), 2)])
    d += timedelta(days=1)

# date ranges for each batch's cost, for the page's "pen cost" line
cogs_ranges, cur = [], None
for r in rows:
    c = r[cols.index('cost')]
    if cur is None or cur['usd'] != c:
        cur = {'from': r[0], 'to': r[0], 'usd': c}; cogs_ranges.append(cur)
    else:
        cur['to'] = r[0]

left = sum(n for n, _ in lots)
out = {'v': 2, 'stockLeft': left, 'asof': cfg['asof'], 'today': today, 'first': first, 'last': today, 'adTax': cfg['adTax'],
       'cols': cols, 'days': rows, 'cogs': cogs_ranges, 'notes': cfg['notes']}
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as t:
    json.dump(out, t, separators=(',', ':'))
subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), 'lock', t.name, os.path.join(HERE, 'profit.enc.json')], check=True)
if os.environ.get('KEEP_PLAIN'):
    os.replace(t.name, os.environ['KEEP_PLAIN'])
else:
    os.unlink(t.name)
print('days', len(rows), 'from', first, 'to', today, 'pens left by this count', left)
