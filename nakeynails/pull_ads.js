// Exact daily ad spend from the Amazon Ads console, for every campaign (enabled, paused, archived).
// 1. Open https://advertising.amazon.com/campaign-manager/all-campaigns in a logged-in tab and,
//    while it is still loading, run this file so NN_ADS_HOOK() catches the page's own API headers
//    (they carry the sign-in and CSRF token). If window.__nnAdsCap is still empty after the page
//    loads, reload the tab and run this file again straight away.
// 2. Then: await window.NN_ADS_DAILY('YYYY-MM-DD', 'YYYY-MM-DD')  ->  { 'YYYY-MM-DD': spend, ... , _months: {...} }
//    Days the console has no row for are 0. Each month's days are checked against that month's total.
window.__nnAdsCap = window.__nnAdsCap || [];
(function NN_ADS_HOOK() {
  if (window.__nnAdsHooked) return; window.__nnAdsHooked = true;
  const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send, setH = XMLHttpRequest.prototype.setRequestHeader;
  XMLHttpRequest.prototype.open = function (m, u) { this.__u = u; return open.apply(this, arguments); };
  XMLHttpRequest.prototype.setRequestHeader = function (k, v) { (this.__h = this.__h || {})[k] = v; return setH.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function (b) {
    if (/campaign-manager\/retrieveReport/.test(this.__u || '') && /UnifiedCampaignReportSyncAPI/.test(String(b))) window.__nnAdsCap.push({ url: this.__u, body: b, headers: this.__h });
    return send.apply(this, arguments);
  };
})();
window.NN_ADS_DAILY = async (fromISO, toISO) => {
  const cap = window.__nnAdsCap[window.__nnAdsCap.length - 1];
  if (!cap) throw new Error('no Ads API call captured yet: reload the campaigns page and run pull_ads.js while it loads');
  const H = Object.assign({}, cap.headers); delete H['x-amzn-trace-id'];
  const base = JSON.parse(cap.body);
  const one = async (s, e) => {
    const b = JSON.parse(JSON.stringify(base)); const rc = b.reportConfig;
    rc.startDate = s; rc.endDate = e; rc.timeUnits = ['SUMMARY', 'DAILY'];
    rc.columnsByTimeUnit = { SUMMARY: ['spendCoV', 'spend'], DAILY: ['spendCoV', 'spend'] };
    rc.filter = { and: [{ field: 'state', values: ['ENABLED', 'PAUSED', 'ARCHIVED'], comparisonOperator: 'IN', not: false }].concat(rc.filter.and.filter((f) => f.field !== 'state')) };
    rc.tokenPagination = { size: 300 };
    for (let a = 0; a < 4; a++) {
      const r = await fetch(cap.url, { method: 'POST', credentials: 'include', headers: H, body: JSON.stringify(b) });
      if (r.ok) { const R = (await r.json()).report; return { sum: Number((R.timeUnitsData.SUMMARY && R.timeUnitsData.SUMMARY.spend || [0])[0]) || 0, D: R.timeUnitsData.DAILY || { startDates: [], spend: [] } }; }
      await new Promise((q) => setTimeout(q, 1500 * (a + 1)));
    }
    throw new Error('Ads report failed for ' + s);
  };
  const out = { _months: {} };
  let d = new Date(fromISO + 'T00:00:00Z');
  const end = new Date(toISO + 'T00:00:00Z');
  while (d <= end) {
    const mEnd = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0));
    const e = mEnd < end ? mEnd : end;
    const s = d.toISOString().slice(0, 10), eISO = e.toISOString().slice(0, 10);
    const r = await one(s, eISO);
    for (let x = new Date(d); x <= e; x = new Date(x.getTime() + 864e5)) out[x.toISOString().slice(0, 10)] = 0;
    let daySum = 0;
    (r.D.startDates || []).forEach((sd, i) => { const k = String(sd).slice(0, 10); const v = Number(r.D.spend[i]) || 0; if (k >= s && k <= eISO) { out[k] = Math.round(v * 100) / 100; daySum += v; } });
    out._months[s] = { total: Math.round(r.sum * 100) / 100, days: Math.round(daySum * 100) / 100 };
    d = new Date(e.getTime() + 864e5);
    await new Promise((q) => setTimeout(q, 600));
  }
  return out;
};
