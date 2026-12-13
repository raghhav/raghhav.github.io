// Pulls what the profit dashboard needs from Seller Central. Run it in a logged-in
// Seller Central tab that is on a /payments/ page (for example
// https://sellercentral.amazon.com/payments/event/view?resultsPerPage=50&pageNumber=1),
// then call:  await window.NN_PULL('YYYY-MM-DD')
// The date is the first Pacific day to fetch transactions for (fetch about 30 days back).
// It returns plain JSON: transactions with every money line, orders, and FBA customer returns.
// Nothing is changed in Seller Central; it only reads.
window.NN_PULL = async (fromISO) => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const la = (ms) => new Date(ms).toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' });
  const getJSON = async (url) => {
    for (let a = 0; a < 5; a++) {
      try { const r = await fetch(url, { credentials: 'include' }); if (r.ok) return await r.json(); } catch (e) {}
      await sleep(800 * (a + 1));
    }
    throw new Error('failed ' + url);
  };
  const cellVal = (v) => v.dateEpochMillis || v.textContent || (v.currency && v.currency.amount) ||
    (v.linkBody && v.linkBody.currency && v.linkBody.currency.amount) || null;
  // 1. transaction list, newest first, until older than fromISO
  const list = [];
  for (let p = 1; p < 200; p++) {
    const j = await getJSON(`/payments/api/events-view?limit=50&offset=${p}&fiqlFiltersString=&sortType=DESC`);
    const rows = j.tableRows.map((row) => { const o = { id: row.rowIdentifier }; for (const c of row.tableCells) o[c.columnIdentifier] = cellVal(c.value); return o; });
    list.push(...rows);
    if (!rows.length || la(rows[rows.length - 1].POSTED_DATE) < fromISO) break;
    await sleep(250);
  }
  const want = list.filter((e) => la(e.POSTED_DATE) >= fromISO);
  // 2. every money line of each transaction
  const money = (vals) => { for (const v of vals || []) { const c = (v.currency) || (v.linkBody && v.linkBody.currency) || (v.anchorContent && v.anchorContent.currency); if (c) return c.amount; } return null; };
  const qty = (vals) => { for (const v of vals || []) if (v.substitutions && v.substitutions.number) return Number(v.substitutions.number.textContent); return null; };
  const text = (n) => !n ? '' : n.textContent != null ? n.textContent : n.emphasizedContent ? text(n.emphasizedContent) : '';
  const walk = (secs, path, out) => {
    for (const s of secs || []) {
      const name = text(s.sectionName).trim();
      const amt = money(s.sectionValues);
      if (amt != null) out.push([path.join(' > '), name, amt, qty(s.sectionValues), s.feeType || null]);
      if (s.childrenSections) walk(s.childrenSections, name ? path.concat(name) : path, out);
    }
    return out;
  };
  const reason = (d) => { const s = JSON.stringify(d); const m = s.match(/FBA Inventory Reimbursement - ([A-Za-z: ]+)/); return m ? m[1].trim() : null; };
  const events = [];
  for (let i = 0; i < want.length; i += 3) {
    const part = await Promise.all(want.slice(i, i + 3).map(async (e) => {
      const d = await getJSON('/payments/api/event-details?financialEventId=' + encodeURIComponent(e.id));
      return { id: e.id, posted: la(e.POSTED_DATE), postedMs: e.POSTED_DATE, type: e.TRANSACTION_TYPE, status: e.TRANSACTION_STATUS,
        order: e.ORDER_ID, desc: e.DESCRIPTION, total: e.TOTAL, reason: reason(d), lines: walk(d.eventSections, [], []) };
    }));
    events.push(...part);
    await sleep(300);
  }
  // 3. orders (FBA and multi-channel), all statuses
  const orders = [];
  for (let off = 0; off < 5000; off += 100) {
    const j = await getJSON(`/orders-api/search?limit=100&offset=${off}&sort=order_date_desc&date-range=last-365&fulfillmentType=fba&orderStatus=all`);
    for (const o of j.orders) orders.push({ id: o.amazonOrderId, date: la(o.orderDate * 1000), status: o.orderFulfillmentStatus, channel: o.salesChannel,
      qty: o.orderItems.reduce((s, i) => s + (Number(i.quantityOrdered) || 0), 0),
      price: o.orderItems.reduce((s, i) => s + (i.unitPrice ? Number(i.unitPrice.Amount) * (Number(i.quantityOrdered) || 0) : 0), 0),
      zeroPrice: o.orderItems.some((i) => i.unitPrice && Number(i.unitPrice.Amount) === 0) });
    if (j.orders.length < 100 || la(j.orders[j.orders.length - 1].orderDate * 1000) < fromISO) break;
    await sleep(250);
  }
  return { fromISO, pulledAt: new Date().toISOString(), listCount: list.length, events, orders: orders.filter((o) => o.date >= fromISO) };
};
// FBA customer returns (date the return reached Amazon, quantity, disposition, status), from
// Reports > Fulfillment > FBA customer returns. Open this URL in the tab first:
// https://sellercentral.amazon.com/reportcentral/CUSTOMER_RETURNS/0/{"filters":["","","","",""],"pageOffset":1,"searchDays":60}
// then call window.NN_RETURNS() on that page.
window.NN_RETURNS = () => {
  const t = document.body.innerText; const i = t.indexOf('Customer Return Reason');
  return t.slice(i).split('\n').filter((l) => /^\w+ \d+, 20\d\d\t/.test(l)).map((l) => {
    const c = l.split('\t'); const d = new Date(c[0] + ' UTC');
    return { date: d.toISOString().slice(0, 10), qty: Number(c[6]), disposition: c[8], status: c[10] };
  });
};
