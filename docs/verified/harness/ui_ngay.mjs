// Kiểm màn #/ngay (Kinh doanh › Theo ngày — cùng số và cùng khối với tab "Theo ngày" của app kd, giữ lịch tháng và thẻ
// "Chi tiết đơn hàng" của bc) thật: import map + view thật + bc.api.kd.get_daily_report / get_orders thật trên MariaDB (seed_ui_ngay.py).
// Hai server cùng DB: vai người xem (BC Viewer) và vai quản trị.
// node ui_ngay.mjs <viewerBase> <adminBase>
//   Mỗi vai × desktop 1366px + điện thoại 390px: mọi số trên màn = payload API (định dạng bằng lib/format.js thật) — dòng
//   ngữ cảnh, 4 ô số, dòng 🏆, LỊCH THÁNG (mọi ô: ngày dương + âm, bán ra của ngày, ô đậm; bấm ô / bàn phím = chọn ngày;
//   nút ◀ ● ▶ đổi tháng theo tháng của máy chủ), bảng kênh, bảng ngày MỌI trang, bảng khách cả tháng + theo ngày, đơn hàng của ngày; dữ liệu
//   hai biểu đồ = API; đổi tháng / kênh gửi đúng tham số + đồng bộ URL; bấm ngày → khách + đơn hàng, bấm lại / "× Xem cả
//   tháng"; tìm không dấu; lọc kênh → ẩn cột "Theo kênh", đơn hàng chỉ còn kênh đó; đổi tháng bỏ chọn ngày; ↻ gửi refresh=1
//   cho cả báo cáo lẫn đơn hàng; tháng trống; tên khách có HTML hiện thành chữ; không còn các khối khác của màn cũ; dấu build; không
//   lỗi JS / HTTP; không cuộn ngang; ô chú thích (tooltip) thật của hai biểu đồ, trục Y luỹ kế không lặp nhãn; tên rất dài
//   trên hoá đơn xuống dòng trong thẻ đơn hàng; ô tìm và bảng khách cùng một bộ lọc sau khi đổi kênh; đổi kênh không tải lại
//   đơn hàng; chọn / bỏ chọn ngày bằng bàn phím.
//   Rồi (vai người xem): mở bằng URL có m / k / d (đúng, sai, ngoài 18 tháng, tháng chưa tới); API lỗi 500 cho báo cáo và
//   cho đơn hàng; phản hồi chậm về sau không đè; điện thoại hẹp 360 / 375 px (bảng kênh đủ cột); bảng ngày / bảng đơn hàng
//   còn phân trang + sắp xếp sau hơn 100 lượt màn vẽ lại bảng khác, ba bảng dựng xong mới gắn vào trang lúc sổ bảng đã đầy
//   vẫn đủ phân trang + sắp xếp; quản trị ẩn mảng `ngay` → người xem mất menu + route + API 403.
import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const viewer = process.argv[2] || 'http://127.0.0.1:8164';
const admin = process.argv[3] || 'http://127.0.0.1:8165';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = process.env.BC_APP_ROOT || path.resolve(HERE, '..', '..', '..');
const SHELL_BUILD = (fs.readFileSync(path.join(ROOT, 'bc', 'www', 'bc.py'), 'utf8').match(/SHELL_BUILD = "([^"]+)"/) || [])[1];
const REPORT = 'bc.api.kd.get_daily_report', ORDERS = 'bc.api.kd.get_orders';
const REPORT_GLOB = `**/api/method/${REPORT}*`, ORDERS_GLOB = `**/api/method/${ORDERS}*`;
// Trùng seed_ui_ngay.py
const XSS = 'Đại lý <img src=x onerror=window.__xss=1> Bắc Ninh';
const TEN_MOI = 'Siêu thị Đông Anh (tên mới)', TEN_CU = 'Siêu thị ĐA tên cũ';
const TEN_DAI = 'CÔNG TY TNHH MỘT THÀNH VIÊN THƯƠNG MẠI DỊCH VỤ VÀ PHÂN PHỐI HÀNG TIÊU DÙNG BIGC THĂNG LONG — CHI NHÁNH HÀ NỘI';
const KENH = [['', 'Tất cả'], ['npp', 'NPP'], ['mt', 'MT'], ['dulich', 'Du lịch'], ['showroom', 'Showroom'], ['khac', 'Khác']];
const ON_BG = 'rgb(237, 233, 254)', RED = 'rgb(220, 38, 38)';

let bad = 0, total = 0;
function check(label, ok, detail = '') {
    total++;
    if (ok) console.log(`  ✓ ${label}`); else { bad++; console.log(`  ✗ ${label} ${String(detail).slice(0, 600)}`); }
}
const squash = (s) => (s || '').replace(/\s+/g, ' ').trim();
const txt = (page, sel) => page.evaluate((x) => document.querySelector(x)?.textContent || '', sel).then(squash);
const fd = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const dm = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}`;
const J = (x) => JSON.stringify(x);
const hashOf = (page) => page.evaluate(() => location.hash);
/** Chỗ lệch đầu tiên giữa hai mảng dòng ('' = khớp hết). */
function diff(got, want) {
    if (got.length !== want.length) return `${got.length} dòng ≠ ${want.length} dòng chờ`;
    for (let i = 0; i < want.length; i++) if (J(got[i]) !== J(want[i])) return `dòng ${i + 1}: ${J(got[i])} ≠ ${J(want[i])}`;
    return '';
}

// Lượt gọi API của CHÍNH bộ thử đi ngoài trang (page.request) → không lẫn vào các lượt của màn, không dính page.route.
async function post(page, base, method, args = {}) {
    const r = await page.request.post(`${base}/api/method/${method}`, { form: args });
    return { status: r.status(), j: await r.json().catch(() => ({})) };
}
async function rep(page, base, ym, k) {
    const a = {};
    if (ym) { a.year = Number(ym.slice(0, 4)); a.month = Number(ym.slice(5)); }
    if (k) a.channel = k;
    return (await post(page, base, REPORT, a)).j.message;
}
async function ord(page, base, date) { return (await post(page, base, ORDERS, { date })).j.message; }
/** Ngày sau hôm nay (27/10/2026) có hoá đơn trong tháng — đọc bằng get_daily, nơi còn liệt kê chúng; báo cáo thì chưa tính. */
async function chuaToi(page, base, month) {
    return (await post(page, base, 'bc.api.kd.get_daily', { year: 2026, month })).j.message.rows.map((r) => r.date).filter((x) => x > '2026-10-27');
}

/** Ghi các lượt màn gọi bc.api.* (tên method + tham số). */
function record(page) {
    const log = [];
    page.on('request', (r) => {
        const m = /\/api\/method\/(bc\.api\.[\w.]+)/.exec(r.url());
        if (m) log.push({ method: m[1], body: Object.fromEntries(new URLSearchParams(r.postData() || '')) });
    });
    return { log, of: (name) => log.filter((x) => x.method === name).map((x) => x.body), clear: () => { log.length = 0; } };
}

/** Chạy trong trang (addInitScript): số CHỜ của mọi khối dựng lại từ payload API, độc lập với view, định dạng bằng
 *  lib/format.js thật. __ngx(d, day, q) → báo cáo + bảng khách (cả tháng / theo ngày / theo ô tìm); __ngo(rows, label) →
 *  bảng đơn hàng (lọc theo nhãn kênh, giờ giảm dần). */
function installExpect() {
    const lib = () => import('/assets/bc/bc/lib/format.js');
    const THU = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
    const nul = (v) => v === null || v === undefined;
    window.__ngx = async (d, day, q) => {
        const f = await lib();
        const M = (v) => f.fmtMoney(v), N = (v) => f.fmtNum(v);
        const P2 = new Intl.NumberFormat('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        const m = d.meta, t = d.totals;
        const lab = Object.fromEntries(m.channels.map((c) => [c.key, c.label]));
        const dm = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}`;
        const x = {};
        x.ctx = `Tháng ${m.month}/${m.year} · ${m.is_current ? `đã qua ${m.days_passed}/${m.days_total} ngày` : `đủ ${m.days_total} ngày`}`
            + `${m.channel ? ` · kênh ${lab[m.channel]}` : ''} · doanh số chưa VAT, toàn bộ hoá đơn (trừ opening) · trả về = hoá đơn trả hàng`
            + ' · so cùng kỳ tháng trước cùng số ngày';
        const cmp = `vs ${m.prev_label} (cùng ${m.cmp_days} ngày đầu)`;
        x.kpi = [
            { label: '💰Bán ra tháng', value: M(t.sales), title: f.fmtMoneyFull(t.sales), rows: [[cmp, f.growthText(t.sales_growth_pct)]] },
            { label: '↩️Trả về', value: M(t.returns), title: f.fmtMoneyFull(t.returns),
                rows: [['Tỷ lệ trả', nul(t.return_rate_pct) ? '—' : `${P2.format(t.return_rate_pct)}%`], ['HĐ trả', N(t.return_orders)]] },
            { label: '✅Thực bán', value: M(t.net), title: f.fmtMoneyFull(t.net), rows: [[cmp, f.growthText(t.net_growth_pct)]] },
            { label: '📈Bán ra TB / ngày', value: nul(t.avg_per_day) ? '—' : M(t.avg_per_day), title: nul(t.avg_per_day) ? '' : f.fmtMoneyFull(t.avg_per_day),
                rows: [nul(t.run_rate) ? ['Ngày có bán', N(t.selling_days)] : ['Ước cả tháng', M(t.run_rate)]] },
        ];
        const gc = (v) => (nul(v) ? 'bc-muted' : (v >= 0 ? 'bc-up' : 'bc-down'));
        x.gcls = [gc(t.sales_growth_pct), gc(t.net_growth_pct)];
        const b = t.best_day;
        x.best = `${b ? `🏆 Ngày bán cao nhất: ${dm(b.date)} (${THU[b.weekday]}) — ${M(b.sales)} · ` : ''}${N(t.orders)} hoá đơn bán · ${N(t.buyers)} khách mua`
            + ` · ${N(t.selling_days)} ngày có bán`;
        x.kenh = d.channel_totals.map((c) => [c.label, M(c.sales), c.returns ? M(c.returns) : '—', M(c.net), f.fmtPct(c.share_pct)]);
        x.dayHead = ['Ngày', 'Bán ra', 'Trả về', 'Thực bán', 'HĐ', 'Khách', ...(m.channel ? [] : ['Theo kênh'])];
        x.days = d.days.filter((r) => !r.future).reverse().map((r) => ({ date: r.date, sun: r.weekday === 6, cells: [
            `${dm(r.date)} · ${THU[r.weekday]}`, r.sales ? M(r.sales) : '—', r.returns ? M(r.returns) : '—', r.sales || r.returns ? M(r.net) : '—',
            `${N(r.orders)}${r.return_orders ? ` · ${N(r.return_orders)} trả` : ''}`, N(r.buyers),
            ...(m.channel ? [] : [Object.entries(r.channels || {}).sort((p, q2) => q2[1] - p[1]).map(([k, v]) => `${lab[k]} ${M(v)}`).join(' | ') || '—']),
        ] }));
        // Khách: gộp theo mã (cả tháng hoặc một ngày), tìm KHÔNG dấu theo tên + mã, thực bán giảm dần
        const strip = (s) => String(s ?? '').normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
        const agg = new Map();
        for (const r of d.customers) {
            if (day && r.date !== day) continue;
            let a = agg.get(r.customer);
            if (!a) { a = { code: r.customer, name: r.customer_name, ch: r.channel, s: 0, r: 0, o: 0, ro: 0, days: new Set() }; agg.set(r.customer, a); }
            a.s += r.sales || 0; a.r += r.returns || 0; a.o += r.orders || 0; a.ro += r.return_orders || 0; a.ch = r.channel;
            if (r.orders) a.days.add(r.date);
        }
        let rows = [...agg.values()].map((a) => ({ ...a, net: a.s - a.r }));
        const qq = strip(q).trim();
        if (qq) rows = rows.filter((a) => strip(a.name).includes(qq) || strip(a.code).includes(qq));
        rows.sort((p, q2) => q2.net - p.net);
        x.custHead = ['Khách', 'Kênh', 'Bán ra', 'Trả về', 'Thực bán', 'HĐ', ...(day ? [] : ['Số ngày mua'])];
        x.cust = rows.map((a) => [a.name || a.code || '—', lab[a.ch] ?? a.ch, a.s ? M(a.s) : '—', a.r ? M(a.r) : '—', M(a.net),
            `${N(a.o)}${a.ro ? ` · ${N(a.ro)} trả` : ''}`, ...(day ? [] : [N(a.days.size)])]);
        x.custCodes = rows.map((a) => a.code);
        x.custSum = `${N(rows.length)} khách · bán ra ${M(rows.reduce((s, a) => s + a.s, 0))} · thực bán ${M(rows.reduce((s, a) => s + a.net, 0))}`
            + `${qq ? ' · đang lọc theo tìm kiếm' : ''}`;
        x.custTitle = day ? `Khách hàng ngày ${dm(day)} × Xem cả tháng` : 'Khách hàng — cả tháng';
        // Biểu đồ
        const cd = d.channel_days;
        x.labels = d.days.map((r) => String(r.day));
        x.stack = cd.keys.filter((k) => (cd.sales[k] || []).some((v) => v)).map((k) => ({ label: lab[k],
            data: cd.sales[k].map((v, i) => (d.days[i].future ? null : v)) }));
        x.cum = [{ label: `Tháng ${m.month}/${m.year}`, data: d.cum.cur },
            { label: `${m.prev_label} (cùng ngày)`, data: d.days.map((_, i) => (i < d.cum.prev.length ? d.cum.prev[i] : null)) }];
        x.sundays = d.days.map((r, i) => (r.weekday === 6 ? i : -1)).filter((i) => i >= 0);
        // Ô chú thích: ngày đã qua có bán gần nhất, ngày đã qua KHÔNG bán gần nhất (nếu có), điểm luỹ kế cuối còn so được
        const tot = (i) => x.stack.reduce((sum, k) => sum + (k.data[i] || 0), 0);
        const past = d.days.map((_, i) => i).filter((i) => !d.days[i].future);
        const iSale = past.filter((i) => tot(i) > 0).pop() ?? -1;
        x.tipStack = { iSale, iZero: past.filter((i) => !tot(i)).pop() ?? -1, sale: iSale < 0 ? null : {
            title: [`${dm(d.days[iSale].date)} (${THU[d.days[iSale].weekday]})`],
            body: x.stack.filter((k) => k.data[iSale]).map((k) => `${k.label}: ${M(k.data[iSale])}`), footer: [`Tổng bán ra: ${M(tot(iSale))}`] } };
        const iCum = Math.min(m.days_passed, d.cum.prev.length) - 1;
        x.tipCum = { i: iCum, title: [`Ngày ${d.days[iCum].day}`], body: [`${x.cum[0].label}: ${M(d.cum.cur[iCum])}`, `${x.cum[1].label}: ${M(d.cum.prev[iCum])}`], footer: [] };
        x.cumMin = Math.min(0, ...d.cum.cur.filter((v) => !nul(v)), ...d.cum.prev);
        // Lịch tháng: ô có số = ngày đã qua có bán / có trả, số = BÁN RA, ô đậm = ≥ 70% ngày cao nhất; âm lịch theo lib/lunar.js thật
        const lun = await import('/assets/bc/bc/lib/lunar.js');
        const qua = d.days.filter((r) => !r.future);
        const mx = Math.max(0, ...qua.map((r) => r.sales || 0));
        x.cal = { title: `Lịch doanh số${m.channel ? ` — kênh ${lab[m.channel]}` : ''}`, head: `Tháng ${m.month}/${m.year}`, lead: d.days[0].weekday,
            all: d.days.map((r) => ({ day: String(r.day), lunar: lun.lunarLabel(r.day, m.month, m.year, r.day === 1) })),
            cells: qua.filter((r) => r.sales || r.returns || r.orders || r.return_orders).map((r) => ({ date: r.date, val: M(r.sales), hot: mx > 0 && r.sales >= 0.7 * mx,
                title: `Bán ra ${f.fmtMoneyFull(r.sales)} · Trả về ${f.fmtMoneyFull(r.returns)} · Thực bán ${f.fmtMoneyFull(r.net)} · ${N(r.orders)} HĐ bán`
                    + `${r.return_orders ? ` · ${N(r.return_orders)} HĐ trả` : ''}` })),
            dates: d.days.map((r) => r.date), today: d.days.filter((r) => r.date === String(m.today).slice(0, 10)).map((r) => r.date) };
        x.cal.labels = x.cal.cells.map((c) => `Ngày ${dm(c.date)} (âm ${x.cal.all[Number(c.date.slice(8)) - 1].lunar}) — bán ra ${c.val}`);
        return x;
    };
    window.__ngo = async (rows, label) => {
        const f = await lib();
        const hm = (s) => { const m = /^(\d{1,2}):(\d{2})/.exec(String(s || '')); return m ? `${m[1].padStart(2, '0')}:${m[2]}` : ''; };
        const list = rows.filter((r) => !label || r.channel === label).map((r) => ({ ...r, hm: hm(r.posting_time) }));
        list.sort((a, b) => (a.hm < b.hm ? 1 : (a.hm > b.hm ? -1 : 0)));
        return list.map((r) => ({ href: `/app/sales-invoice/${encodeURIComponent(r.name)}`, red: !!r.is_return,
            cells: [r.name, r.customer_name || '', r.channel || '', `${r.is_return ? '−' : ''}${f.fmtNum(r.amount)}`, r.is_return ? 'Trả' : 'Bán', r.hm || '—'] }));
    };
}
const exp = (page, d, day = null, q = '') => page.evaluate(([a, b, c]) => window.__ngx(a, b, c), [d, day, q]);
const expOrders = (page, rows, label) => page.evaluate(([a, b]) => window.__ngo(a, b), [rows, label]);

// ─── Đọc màn ─────────────────────────────────────────────────────────────────
async function settle(page) {
    await page.waitForSelector('#ng-thang', { timeout: 20000 });
    await page.waitForFunction(() => !document.querySelector('.bc-main .bc-skeleton')
        && (document.querySelector('#ng-ctx') || document.querySelector('#ng-body .bc-empty')), null, { timeout: 20000 });
}
async function waitCharts(page) {
    await page.waitForFunction(() => window.Chart && window.Chart.getChart(document.getElementById('ng-cum')), null, { timeout: 20000 });
}
/** Chờ thân màn là báo cáo của đúng tháng (m/yyyy trong dòng ngữ cảnh) rồi chờ biểu đồ. */
async function waitMonth(page, ym) {
    const want = `Tháng ${Number(ym.slice(5))}/${ym.slice(0, 4)} ·`;
    await page.waitForFunction((w) => !document.querySelector('.bc-main .bc-skeleton')
        && (document.getElementById('ng-ctx')?.textContent || '').replace(/\s+/g, ' ').includes(w), want, { timeout: 20000 });
    await waitCharts(page);
}
const heads = (page, root) => page.$$eval(`${root} thead th`, (ths) => ths.map((th) =>
    [...th.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim()));
const pager = (page, root) => txt(page, `${root} .bc-pager-info`);
async function firstPage(page, root) {
    for (let i = 0; i < 20; i++) {
        const prev = await page.$(`${root} .bc-pager-btn[data-dir="-1"]:not([disabled])`);
        if (!prev) break;
        await prev.click();
    }
}
/** Mọi dòng của một bảng data-table qua MỌI trang (rồi trả bảng về trang đầu). */
async function allRows(page, root, fn) {
    await firstPage(page, root);
    const out = [];
    for (let i = 0; i < 40; i++) {
        out.push(...await page.$$eval(`${root} tbody tr`, fn));
        const next = await page.$(`${root} .bc-pager-btn[data-dir="1"]:not([disabled])`);
        if (!next) break;
        await next.click();
    }
    await firstPage(page, root);
    return out;
}
const cellsFn = (trs) => trs.map((tr) => [...tr.children].map((td) => td.textContent.replace(/\s+/g, ' ').trim()));
const dayFn = (trs) => trs.map((tr) => {
    const b = tr.querySelector('[data-ng-day]');
    return { date: b?.getAttribute('data-ng-day'), sun: !!b?.classList.contains('ng-sun'), cells: [...tr.children].map((td) => (td.querySelector('.ng-chips')
        ? [...td.querySelectorAll('.ng-chip')].map((c) => c.textContent.replace(/\s+/g, ' ').trim()).join(' | ')
        : td.textContent.replace(/\s+/g, ' ').trim())) };
});
const orderFn = (trs) => trs.map((tr) => ({ href: tr.querySelector('td a')?.getAttribute('href') || '', red: !!tr.children[3]?.querySelector('.bc-txt-danger'),
    cells: [...tr.children].map((td) => td.textContent.replace(/\s+/g, ' ').trim()) }));
const readKpi = (page) => page.$$eval('#ng-kpi .bc-stat', (els) => els.map((e) => ({
    label: e.querySelector('.bc-stat-label').textContent.replace(/\s+/g, ' ').trim(),
    value: e.querySelector('.bc-stat-value').textContent.replace(/\s+/g, ' ').trim(),
    title: e.querySelector('.bc-stat-value span[title]')?.getAttribute('title') || '',
    rows: [...e.querySelectorAll('.bc-stat-row')].map((r) => [r.querySelector('span').textContent.replace(/\s+/g, ' ').trim(),
        r.querySelector('b').textContent.replace(/\s+/g, ' ').trim()]) })));
const onDays = (page) => page.$$eval('#ng-days-table [data-ng-day].ng-on', (bs) => bs.map((b) => `${b.getAttribute('data-ng-day')}:${b.getAttribute('aria-pressed')}`));
const readCharts = (page) => page.evaluate(() => {
    const g = (id) => {
        const el = document.getElementById(id);
        const c = el && window.Chart ? window.Chart.getChart(el) : null;
        if (!c) return null;
        const o = c.config.options;
        return { type: c.config.type, labels: c.data.labels, w: el.clientWidth, h: el.clientHeight,
            sets: c.data.datasets.map((s) => ({ label: s.label, data: s.data })),
            stack: c.data.datasets.map((s) => s.stack || ''), dash: c.data.datasets.map((s) => (s.borderDash || []).length > 0), fill: c.data.datasets.map((s) => !!s.fill),
            stacked: !!(o.scales?.x?.stacked && o.scales?.y?.stacked),
            tick: typeof o.scales?.x?.ticks?.color === 'function' ? c.data.labels.map((_, i) => o.scales.x.ticks.color({ index: i, tick: { value: i } })) : [],
            footer: o.plugins?.tooltip?.callbacks?.footer ? o.plugins.tooltip.callbacks.footer([{ parsed: { y: 1000000 } }, { parsed: { y: 2500000 } }]) : '',
            yt: (c.scales?.y?.ticks || []).map((t) => t.label) };
    };
    return { stack: g('ng-stack'), cum: g('ng-cum'), n: window.Chart ? Object.keys(window.Chart.instances).length : -1 };
});
/** Ô chú thích THẬT của biểu đồ khi rê tới cột / điểm thứ idx: kích hoạt qua API của Chart.js rồi đọc đúng các dòng nó sẽ vẽ
 *  (bộ lọc dòng + mọi callback của view đều chạy); đọc xong tắt ô chú thích. */
const readTip = (page, id, idx) => page.evaluate(([cid, i]) => {
    const c = window.Chart ? window.Chart.getChart(document.getElementById(cid)) : null;
    if (!c) return null;
    c.tooltip.setActiveElements(c.data.datasets.map((_, k) => ({ datasetIndex: k, index: i })), { x: 0, y: 0 });
    const t = c.tooltip;
    const out = { title: [...(t.title || [])], body: (t.body || []).flatMap((b) => b.lines), footer: [...(t.footer || [])] };
    c.tooltip.setActiveElements([], { x: 0, y: 0 });
    c.update();
    return out;
}, [id, idx]);

/** Lật bảng ngày tới trang có nút của ngày đó. */
/** Lịch tháng trên màn: tiêu đề thẻ, tháng, thứ, số ô trống đầu tháng, mọi ô ngày (dương + âm), ô có số (bấm được), ô
 *  đang chọn, nút ◀ ● ▶. Chưa có lịch → null. */
const readCal = (page) => page.evaluate(() => {
    const root = document.getElementById('ng-cal');
    if (!root || !root.querySelector('.bc-cal-grid')) return null;
    const sq = (s) => (s || '').replace(/\s+/g, ' ').trim();
    const kids = [...root.querySelectorAll('.bc-cal-grid > *')];
    const cells = kids.filter((k) => k.classList.contains('bc-cal-cell'));
    const days = cells.filter((c) => !c.classList.contains('bc-empty-cell'));
    const has = days.filter((c) => c.hasAttribute('data-cal-date'));
    const inside = (c) => {   // số nằm trọn trong ô, không bị cắt "…"
        const v = c.querySelector('.bc-cal-val'), r = document.createRange();
        r.selectNodeContents(v);
        const a = r.getBoundingClientRect(), b = c.getBoundingClientRect();
        return a.width > 0 && a.left >= b.left && a.right <= b.right + 0.5 && a.bottom <= b.bottom + 0.5 && v.scrollWidth <= v.clientWidth + 1;
    };
    const on = days.filter((c) => c.classList.contains('bc-selected'));
    return {
        title: sq(document.querySelector('#ng-cal-card .bc-card-title')?.textContent), note: sq(document.querySelector('#ng-cal-card .ng-cal-note')?.textContent),
        head: sq(root.querySelector('.bc-cal-title')?.textContent), dows: kids.filter((k) => k.classList.contains('bc-cal-dow')).map((k) => sq(k.textContent)),
        lead: cells.findIndex((c) => !c.classList.contains('bc-empty-cell')),
        all: days.map((c) => ({ day: sq(c.querySelector('.bc-cal-day')?.textContent), lunar: sq(c.querySelector('.bc-cal-lunar')?.textContent) })),
        cells: has.map((c) => ({ date: c.getAttribute('data-cal-date'), val: sq(c.querySelector('.bc-cal-val')?.textContent), hot: c.classList.contains('bc-hot'),
            title: c.getAttribute('title') || '' })),
        tags: [...new Set(has.map((c) => `${c.tagName}:${c.getAttribute('type')}`))],
        plain: days.filter((c) => !c.hasAttribute('data-cal-date')).map((c) => c.tagName + (c.querySelector('.bc-cal-val') ? '+số' : '')),
        cut: has.filter((c) => !inside(c)).map((c) => c.getAttribute('data-cal-date')),
        hotBg: has.filter((c) => c.classList.contains('bc-hot')).every((c) => getComputedStyle(c).backgroundImage.includes('gradient')),
        sel: on.map((c) => `${c.getAttribute('data-ng-date')}:${c.getAttribute('aria-pressed')}`),
        dates: days.map((c) => c.getAttribute('data-ng-date')),
        today: days.filter((c) => c.classList.contains('bc-today')).map((c) => c.getAttribute('data-ng-date')),
        labels: has.map((c) => c.getAttribute('aria-label') || ''),
        selLine: on.map((c) => `${getComputedStyle(c).outlineStyle} ${getComputedStyle(c).outlineColor}`),
        pressed: has.filter((c) => c.getAttribute('aria-pressed') === 'true').map((c) => c.getAttribute('data-cal-date')),
        nav: [...root.querySelectorAll('[data-cal-nav]')].map((b) => `${b.getAttribute('data-cal-nav')}:${b.disabled}`),
        unit: [...new Set([...root.querySelectorAll('.ng-cal-u')].map((u) => getComputedStyle(u).display))],
    };
});
const onCal = async (page) => (await readCal(page))?.sel || [];
/** Lịch = API: khung lịch (tháng, thứ, ô trống, ngày dương + âm của mọi ô) và các ô có số. */
async function calChecks(page, d, x, tag) {
    const c = await readCal(page);
    const m = d.meta, w = x.cal;
    check(`${tag} lịch "${w.title}": ${w.head}, thứ Hai đầu tuần, ${w.lead} ô trống trước ngày 1, đủ ${m.days_total} ô ngày — ngày dương + ngày âm mọi ô đúng (ngày 1 ghi "${w.all[0].lunar}")`,
        !!c && c.title === w.title && c.head === w.head && J(c.dows) === J(['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']) && c.lead === w.lead
        && c.all.length === m.days_total && !diff(c.all, w.all), c ? `${c.title} | ${c.head} | ${J(c.dows)} | ${c.lead} | ${diff(c.all, w.all)}` : 'không có lịch');
    if (!c) return null;
    check(`${tag} lịch: ${w.cells.length} ô có số = API (số trong ô = BÁN RA của ngày; ${w.cells.filter((r) => r.hot).length} ô tím đậm = ngày ≥ 70% ngày cao nhất; chú thích khi rê chuột)`,
        !diff(c.cells, w.cells) && c.hotBg, diff(c.cells, w.cells));
    check(`${tag} lịch: chỉ ô có số là nút bấm; ${c.plain.length} ô còn lại (ngày chưa tới / không hoá đơn) là ô trơn không số; số không ô nào bị cắt`,
        (w.cells.length ? J(c.tags) === J(['BUTTON:button']) : !c.tags.length) && c.plain.every((t) => t === 'DIV') && c.plain.length === m.days_total - w.cells.length
        && !c.cut.length, `${J(c.tags)} ${J([...new Set(c.plain)])} bị cắt: ${J(c.cut)}`);
    check(`${tag} lịch: mọi ô ngày mang đúng ngày của nó; vòng "hôm nay" theo ngày của MÁY CHỦ (${w.today.length ? dm(w.today[0]) : 'không có trong tháng này'}); `
        + 'tên đọc của ô bấm được tách ngày dương / âm / số ("Ngày 20/10 (âm 11) — bán ra 151 tr")',
        J(c.dates) === J(w.dates) && J(c.today) === J(w.today) && J(c.labels) === J(w.labels), `${J(c.today)} ${diff(c.labels, w.labels)}`);
    return c;
}
async function showDay(page, date) {
    if (await page.$(`#ng-days-table [data-ng-day="${date}"]`)) return true;
    await firstPage(page, '#ng-days-table');
    for (let i = 0; i < 6; i++) {
        if (await page.$(`#ng-days-table [data-ng-day="${date}"]`)) return true;
        const next = await page.$('#ng-days-table .bc-pager-btn[data-dir="1"]:not([disabled])');
        if (!next) return false;
        await next.click();
    }
    return false;
}
/** Báo cáo thật nhưng không kênh nào có số bán ra. */
const saoTrong = () => async (route) => {
    const r = await route.fetch(), j = await r.json();
    j.message.channel_days.sales = Object.fromEntries(Object.entries(j.message.channel_days.sales).map(([k, ds]) => [k, ds.map(() => 0)]));
    await route.fulfill({ response: r, json: j });
};
const ordersIdle = (page) => page.waitForFunction(() => !document.querySelector('#ng-orders .bc-skeleton'), null, { timeout: 15000 });
async function pick(page, date) {
    await showDay(page, date);
    await page.click(`#ng-days-table [data-ng-day="${date}"]`);
    await ordersIdle(page);
}

// ─── Các khối = API ──────────────────────────────────────────────────────────
async function reportChecks(page, d, tag) {
    const x = await exp(page, d);
    const m = d.meta;
    const ctx = await txt(page, '#ng-ctx');
    check(`${tag} dòng ngữ cảnh: ${x.ctx.slice(0, 60)}…`, ctx === x.ctx, ctx);
    const kpi = await readKpi(page);
    check(`${tag} 4 ô số = API: Bán ra ${x.kpi[0].value} (${x.kpi[0].rows[0][1]}) · Trả về ${x.kpi[1].value} (${x.kpi[1].rows[0][1]}, ${x.kpi[1].rows[1][1]} HĐ) · Thực bán ${x.kpi[2].value}`
        + ` (${x.kpi[2].rows[0][1]}) · TB / ngày ${x.kpi[3].value} (${x.kpi[3].rows[0].join(' ')})`, J(kpi) === J(x.kpi), `${J(kpi)} ≠ ${J(x.kpi)}`);
    const gcls = await page.$$eval('#ng-g-sales, #ng-g-net', (e) => e.map((n) => n.className));
    check(`${tag} màu tăng / giảm theo dấu (${x.gcls.join(', ')})`, J(gcls) === J(x.gcls), J(gcls));
    const best = await txt(page, '#ng-best');
    check(`${tag} dòng ${x.best}`, best === x.best, best);
    const kh = await heads(page, '#ng-kenh-table');
    const kenh = await page.$$eval('#ng-kenh-table tbody tr', cellsFn);
    check(`${tag} bảng kênh ${x.kenh.length} dòng = API (Kênh · Bán ra · Trả về · Thực bán · Tỷ trọng)`, J(kh) === J(['Kênh', 'Bán ra', 'Trả về', 'Thực bán', 'Tỷ trọng'])
        && !diff(kenh, x.kenh) && x.kenh.length === 5, `${J(kh)} ${diff(kenh, x.kenh)}`);
    const dh = await heads(page, '#ng-days-table');
    const days = await allRows(page, '#ng-days-table', dayFn);
    const pg = await pager(page, '#ng-days-table');
    const pages = Math.ceil(x.days.length / 10);
    check(`${tag} bảng ngày: ${x.days.length} ngày đã qua, mới nhất trước, ${pages} trang — mọi dòng = API${m.channel ? ' (không có cột Theo kênh)' : ''}`,
        J(dh) === J(x.dayHead) && !diff(days, x.days) && x.days.length === m.days_passed && (pages > 1 ? pg === `Trang 1/${pages} · ${x.days.length} dòng` : pg === ''),
        `${J(dh)} ${diff(days, x.days)} [${pg}]`);
    check(`${tag} bảng ngày không có ngày chưa tới (${d.days.filter((r) => r.future).length} ngày future trong payload)`,
        !days.some((r) => d.days.find((y) => y.date === r.date)?.future) && days.length === d.days.filter((r) => !r.future).length);
    // Biểu đồ
    const ch = await readCharts(page);
    if (x.stack.length) {
        check(`${tag} biểu đồ cột chồng = API: ${x.stack.map((s) => s.label).join(', ')} × ${x.labels.length} ngày, ngày chưa tới = null`,
            !!ch.stack && ch.stack.type === 'bar' && ch.stack.stacked && J(ch.stack.labels) === J(x.labels) && J(ch.stack.sets) === J(x.stack)
            && ch.stack.stack.every((s) => s === 'ban') && ch.stack.w > 100 && ch.stack.h > 100, J(ch.stack).slice(0, 400));
        check(`${tag} cột chồng: nhãn Chủ nhật đỏ, tooltip có "Tổng bán ra"`, !!ch.stack && x.sundays.length > 0
            && ch.stack.tick.every((c, i) => (c === '#dc2626') === x.sundays.includes(i)) && ch.stack.footer === 'Tổng bán ra: 3,5 tr', `${ch.stack?.footer} ${J(ch.stack?.tick)}`);
    } else {
        const e = await txt(page, '#ng-stack-wrap');
        check(`${tag} không kênh nào có số → khung cột chồng báo "Tháng này chưa có doanh số bán ra", không vẽ biểu đồ`, !ch.stack && e.includes('Tháng này chưa có doanh số bán ra'), e);
    }
    check(`${tag} biểu đồ luỹ kế = API: "${x.cum[0].label}" (vùng tô) và "${x.cum[1].label}" (nét đứt)`, !!ch.cum && ch.cum.type === 'line'
        && J(ch.cum.labels) === J(x.labels) && J(ch.cum.sets) === J(x.cum) && J(ch.cum.fill) === '[true,false]' && J(ch.cum.dash) === '[false,true]'
        && ch.cum.w > 100 && ch.cum.h > 100, J(ch.cum).slice(0, 400));
    check(`${tag} chỉ còn ${x.stack.length ? 2 : 1} biểu đồ sống (biểu đồ cũ đã huỷ)`, ch.n === (x.stack.length ? 2 : 1), ch.n);
    if (x.tipStack.sale) {
        const tip = await readTip(page, 'ng-stack', x.tipStack.iSale);
        check(`${tag} ô chú thích cột chồng: "${x.tipStack.sale.title[0]}" · ${x.tipStack.sale.body.length} kênh có số · "${x.tipStack.sale.footer[0]}"`, J(tip) === J(x.tipStack.sale), J(tip));
    }
    if (x.stack.length && x.tipStack.iZero >= 0) {
        const tip = await readTip(page, 'ng-stack', x.tipStack.iZero);
        check(`${tag} cột chồng, ngày ${x.labels[x.tipStack.iZero]} không bán: KHÔNG vẽ ô chú thích (không còn chân "Tổng bán ra: 0" trơ trọi không có ngày)`,
            J(tip) === J({ title: [], body: [], footer: [] }), J(tip));
    }
    const tipCum = await readTip(page, 'ng-cum', x.tipCum.i);
    check(`${tag} ô chú thích luỹ kế: "${x.tipCum.title[0]}" · ${x.tipCum.body.join(' · ')}`, J(tipCum) === J({ title: x.tipCum.title, body: x.tipCum.body, footer: x.tipCum.footer }), J(tipCum));
    const yt = ch.cum?.yt || [];
    check(`${tag} trục Y luỹ kế: nhãn không lặp, bắt đầu từ 0, không nhãn âm khi luỹ kế không âm (${yt[0]} … ${yt[yt.length - 1]})`, yt.length >= 2
        && new Set(yt).size === yt.length && (x.cumMin < 0 || (yt[0] === '0' && !yt.some((l) => /^[-−]/.test(l)))), J(yt));
    const titles = await page.$$eval('#ng-body .bc-card-title', (e) => e.map((n) => n.textContent.replace(/\s+/g, ' ').trim()));
    check(`${tag} thứ tự khối: lịch của bc, rồi các khối như tab Theo ngày của kd, cuối là thẻ đơn hàng của bc`, titles.length === 6 && titles[0] === x.cal.title
        && titles[1] === 'Bán ra theo ngày — phân tách kênh' && titles[2] === `Luỹ kế thực bán — tháng này vs ${m.prev_label}` && titles[3] === 'Chi tiết theo ngày'
        && titles[4].startsWith('Khách hàng') && titles[5].startsWith('Chi tiết đơn hàng'), J(titles));
    await calChecks(page, d, x, tag);
    return x;
}

async function custChecks(page, d, tag, day = null, q = '') {
    const x = await exp(page, d, day, q);
    const title = await txt(page, '#ng-cust-title');
    const sum = await txt(page, '#ng-cust-sum');
    const rows = await allRows(page, '#ng-cust-table', cellsFn);
    const what = `${day ? `ngày ${dm(day)}` : 'cả tháng'}${q ? `, tìm "${q}"` : ''}`;
    if (!x.cust.length) {
        const e = await txt(page, '#ng-cust-table');
        const want = q ? 'Không có khách khớp tìm kiếm' : (day ? 'Ngày này không có hoá đơn' : 'Chưa có khách mua trong tháng');
        check(`${tag} bảng khách ${what}: trống → "${want}", dòng tổng "${x.custSum}"`, title === x.custTitle && sum === x.custSum && e.includes(want), `${title} | ${sum} | ${e}`);
        return x;
    }
    const h = await heads(page, '#ng-cust-table');
    check(`${tag} bảng khách ${what}: ${x.cust.length} khách = API (gộp theo khách, thực bán giảm dần), tiêu đề + dòng tổng "${x.custSum}"`,
        title === x.custTitle && sum === x.custSum && J(h) === J(x.custHead) && !diff(rows, x.cust), `${title} | ${sum} | ${J(h)} | ${diff(rows, x.cust)}`);
    return x;
}

async function orderChecks(page, base, d, date, k, tag) {
    const o = await ord(page, base, date);
    const label = k ? d.meta.channels.find((c) => c.key === k).label : '';
    const want = await expOrders(page, o.rows, label);
    const title = await txt(page, '#ng-orders-title');
    const sub = await txt(page, '#ng-orders-sub');
    const rows = await allRows(page, '#ng-orders-body', orderFn);
    const wantSub = label ? `Chỉ hoá đơn kênh ${label} · ${want.length}/${o.rows.length} hoá đơn của ngày` : '';
    if (!want.length) {
        const e = await txt(page, '#ng-orders-body');
        const msg = label && o.rows.length ? `Ngày này không có hoá đơn của kênh ${label}` : 'Không có hoá đơn trong ngày';
        check(`${tag} đơn hàng ${fd(date)}${label ? ` kênh ${label}` : ''}: trống → "${msg}"`, title === `Chi tiết đơn hàng — ngày ${fd(date)}` && sub === wantSub
            && e.includes(msg) && !rows.length, `${title} | ${sub} | ${e}`);
        return { o, want };
    }
    const h = await heads(page, '#ng-orders-body');
    check(`${tag} đơn hàng ${fd(date)}${label ? ` kênh ${label} (${want.length}/${o.rows.length})` : ''}: ${want.length} hoá đơn = get_orders, giờ giảm dần, link /app/sales-invoice, đơn trả đỏ có dấu −`,
        title === `Chi tiết đơn hàng — ngày ${fd(date)}` && sub === wantSub && J(h) === J(['Hoá đơn', 'Khách hàng', 'Kênh', 'Giá trị', 'Loại', 'Giờ']) && !diff(rows, want),
        `${title} | ${sub} | ${J(h)} | ${diff(rows, want)}`);
    if (label) check(`${tag} đang lọc kênh ${label}: thẻ đơn hàng chỉ còn hoá đơn kênh đó (${want.length}/${o.rows.length})`,
        rows.every((r) => r.cells[2] === label) && rows.length === o.rows.filter((r) => r.channel === label).length && rows.length < o.rows.length,
        J(rows.map((r) => r.cells[2])));
    return { o, want, rows };
}

async function ordersEmpty(page) {
    return (await txt(page, '#ng-orders-title')) === 'Chi tiết đơn hàng' && (await txt(page, '#ng-orders-body')).includes('Bấm một ngày trên lịch hoặc ở bảng Chi tiết theo ngày để xem đơn hàng')
        && !(await page.$('#ng-orders-body table'));
}
const noXss = (page) => page.evaluate(() => window.__xss === undefined && !document.querySelector('.bc-main img[src="x"]'));
async function overflow(page) { return page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth); }
function watch(page, errors) {
    page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
    page.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('favicon.ico')) errors.push(`${r.status()} ${r.url()}`); });
}
const setHidden = (page, keys, hidden) => page.request.post(`${admin}/api/method/bc.api.sections.set_hidden`,
    { form: { sections: JSON.stringify(keys), hidden: hidden ? 1 : 0 } });
const slow = (re, ms) => async (route) => {
    if (re.test(route.request().postData() || '')) await new Promise((r) => setTimeout(r, ms));
    await route.continue().catch(() => {});
};
const CAU_500 = 'Máy chủ gặp lỗi. Thử lại sau ít phút.';
const fail500 = (route) => route.fulfill({ status: 500, contentType: 'application/json',
    body: JSON.stringify({ exc_type: 'Exception', exception: 'Exception: hỏng thử' }) });

// ─── Kịch bản chính: mỗi vai × mỗi khổ màn ───────────────────────────────────
async function scenario(page, base, mobile, role) {
    const tag = `[${role}${mobile ? ' 390' : ''}]`;
    const rec = record(page);
    await page.goto(`${base}/bc#/ngay`);
    await settle(page);
    await waitCharts(page);

    // ── Khung màn ──
    const banner = await txt(page, '.bc-view-banner');
    check(`${tag} banner "Doanh số theo ngày" + dòng phụ, tiêu đề trang, menu Kinh doanh › Theo ngày`,
        banner === 'Doanh số theo ngày Bán ra · trả về · thực bán từng ngày — theo kênh & khách hàng' && (await page.title()).startsWith('Theo ngày')
        && squash(await page.$eval('#bc-sidebar a[data-route="/ngay"]', (e) => e.textContent).catch(() => '')) === 'Theo ngày', banner);
    const build = await page.evaluate(() => window.BC?.build);
    check(`${tag} dấu build shell = www/bc.py = bc-p12-r7`, SHELL_BUILD === 'bc-p12-r7' && build === SHELL_BUILD, `${build} / ${SHELL_BUILD}`);
    const first = rec.of(REPORT);
    check(`${tag} mở #/ngay: MỘT lượt get_daily_report không tham số (máy chủ chọn tháng hiện tại), chưa gọi get_orders, không gọi get_daily của màn cũ`,
        first.length === 1 && !Object.keys(first[0]).length && !rec.of(ORDERS).length && !rec.of('bc.api.kd.get_daily').length, J(rec.log));
    const opts = await page.$$eval('#ng-thang option', (o) => o.map((x) => [x.value, x.textContent.trim(), x.selected]));
    check(`${tag} ô Tháng: 18 tháng gần nhất tính từ tháng của MÁY CHỦ, đang chọn Tháng 10/2026; URL đồng bộ #/ngay?m=2026-10`, opts.length === 18
        && J(opts[0]) === J(['2026-10', 'Tháng 10/2026', true]) && opts[17][0] === '2025-05' && opts.every((o, i) => !i || o[0] < opts[i - 1][0])
        && opts.filter((o) => o[2]).length === 1 && (await hashOf(page)) === '#/ngay?m=2026-10', `${J(opts.slice(0, 2))} … ${J(opts.slice(-1))} ${await hashOf(page)}`);
    const kopts = await page.$$eval('#ng-kenh option', (o) => o.map((x) => [x.value, x.textContent.trim()]));
    check(`${tag} ô Kênh: Tất cả / NPP / MT / Du lịch / Showroom / Khác, đang chọn Tất cả`, J(kopts) === J(KENH) && await page.$eval('#ng-kenh', (e) => e.value) === '', J(kopts));

    // ── Tháng hiện tại, mọi kênh ──
    const d = await rep(page, base);
    const byCode = (c) => d.customers.find((r) => r.customer === c);
    const sau = await chuaToi(page, base, 10);
    check(`${tag} hoá đơn ghi ngày sau hôm nay (29, 30/10) có trong hệ thống mà chưa vào số nào: bảng ngày, khách, thực bán = điểm cuối luỹ kế`,
        J(sau) === J(['2026-10-29', '2026-10-30']) && d.days.every((r) => !r.future || !(r.sales || r.returns || r.orders || r.return_orders))
        && d.customers.every((r) => r.date <= '2026-10-27') && Math.abs(d.totals.net - d.cum.cur[26]) < 0.01, `${J(sau)} ${d.totals.net} ${d.cum.cur[26]}`);
    check(`${tag} seed phủ: tháng 10/2026 đang chạy 27/31 ngày, đủ 5 kênh có bán + có trả, Chủ nhật có bán / chỉ có trả / không hoá đơn, `
        + '> 10 khách, tên có HTML, tên hồ sơ khác tên hoá đơn, khách không còn hồ sơ, khách chỉ có hoá đơn trả',
        d.meta.month === 10 && d.meta.year === 2026 && d.meta.is_current && d.meta.days_passed === 27 && d.meta.days_total === 31 && d.meta.cmp_days === 27
        && d.channel_totals.length === 5 && d.channel_totals.every((c) => c.sales > 0 && c.returns > 0)
        && d.days.some((r) => r.weekday === 6 && r.sales > 0) && d.days.some((r) => r.weekday === 6 && !r.sales && r.returns > 0)
        && d.days.some((r) => r.weekday === 6 && !r.future && !r.orders && !r.return_orders)
        && new Set(d.customers.map((r) => r.customer)).size === 15 && byCode('KH-N05')?.customer_name === XSS && byCode('KH-M02')?.customer_name === TEN_MOI
        && (byCode('KH-L02')?.customer_name || 'KH-L02') === 'KH-L02' && d.customers.filter((r) => r.customer === 'KH-L03').every((r) => !r.orders && r.return_orders > 0)
        && d.totals.buyers === 14 && d.totals.sales_growth_pct > 0, J(d.totals));
    await reportChecks(page, d, tag);
    await custChecks(page, d, tag);
    check(`${tag} chưa chọn ngày nào: thẻ "Chi tiết đơn hàng" nhắc "Bấm một ngày trên lịch hoặc ở bảng Chi tiết theo ngày để xem đơn hàng"`, await ordersEmpty(page)
        && !(await onDays(page)).length, await txt(page, '#ng-orders'));
    const cal0 = await readCal(page);
    check(`${tag} lịch nằm ngay dưới dòng tổng, trên biểu đồ; 1/10/2026 = 21/8 âm, 9/10 = 29, 10/10 = mùng 1 tháng 9 âm ("1/9"); chưa ô nào được chọn; `
        + 'đang ở tháng hiện tại của máy chủ → nút ▶ khoá', !!cal0 && cal0.all[0].lunar === '21/8' && cal0.all[8].lunar === '29' && cal0.all[9].lunar === '1/9'
        && !cal0.sel.length && !cal0.pressed.length && J(cal0.nav) === J(['-1:false', '0:false', '1:true']) && cal0.note.startsWith('Số trong ô = bán ra của ngày')
        && await page.evaluate(() => { const c = document.getElementById('ng-cal-card'); return c?.previousElementSibling?.id === 'ng-best' && !!c.nextElementSibling?.querySelector('#ng-stack-wrap'); }),
        cal0 ? J([cal0.all[0], cal0.all[8], cal0.all[9], cal0.sel, cal0.nav, cal0.note]) : 'không có lịch');
    const vong = await page.$eval('#ng-cal [data-ng-date="2026-10-27"]', (c) => [c.classList.contains('bc-hot'), c.classList.contains('bc-today'), getComputedStyle(c).boxShadow]);
    check(`${tag} lịch: ô 27/10 vừa là "hôm nay" vừa tím đậm → có thêm viền trắng bên trong để phân biệt với ô đậm khác`, vong[0] && vong[1] && /inset/.test(vong[2])
        && /255, 255, 255/.test(vong[2]), J(vong));
    check(`${tag} lịch ${mobile ? 'trên điện thoại: đơn vị (tr / tỷ) xuống dòng dưới số' : 'trên desktop: số và đơn vị cùng một dòng'}`,
        J(cal0?.unit) === J([mobile ? 'block' : 'inline']), J(cal0?.unit));
    const main = await txt(page, '.bc-main');
    check(`${tag} KHÔNG còn các khối khác của màn cũ (#ng-month-kpi, #ng-day-kpi, #ng-line, thẻ "Tổng tháng", nhãn "Âm lịch")`,
        !(await page.$('#ng-month-kpi, #ng-day-kpi, #ng-line')) && !/âm lịch|tổng tháng/i.test(main), main.slice(0, 200));
    check(`${tag} ghi chú cách tính doanh số cuối trang`, main.includes('Doanh số = tiền hàng trước VAT (net_total)'), main.slice(-200));
    const styles = await page.evaluate(() => {
        const c = (sel) => { const e = document.querySelector(sel); return e ? getComputedStyle(e).color : ''; };
        return { sun: c('#ng-days-table .ng-daybtn.ng-sun:not(.ng-on)'), day: c('#ng-days-table .ng-daybtn:not(.ng-sun):not(.ng-on)'), ret: c('#ng-days-table .ng-ret') };
    });
    check(`${tag} bảng ngày: Chủ nhật đỏ, cột Trả về đỏ`, styles.sun === RED && styles.ret === RED && styles.day !== RED, J(styles));
    // Tên khách có HTML: hiện thành CHỮ ở bảng khách (cả tháng)
    const custText = (await allRows(page, '#ng-cust-table', cellsFn)).map((r) => r[0]);
    check(`${tag} tên khách có HTML hiện thành chữ ở bảng khách, không chạy onerror`, custText.includes(XSS) && await noXss(page), J(custText));
    check(`${tag} bảng khách: tên theo HỒ SƠ khách ("${TEN_MOI}"), khách không còn hồ sơ hiện mã (KH-L02), tên khách không phải link`,
        custText.includes(TEN_MOI) && !custText.includes(TEN_CU) && custText.includes('KH-L02') && !(await page.$('#ng-cust-table tbody a')), J(custText));

    // ── Bấm ngày 27/10 → tô dòng, khách của ngày, đơn hàng của ngày ──
    rec.clear();
    await pick(page, '2026-10-27');
    check(`${tag} bấm 27/10: MỘT lượt get_orders date=2026-10-27, không tải lại báo cáo; URL thêm d=2026-10-27`, J(rec.of(ORDERS)) === J([{ date: '2026-10-27' }])
        && !rec.of(REPORT).length && (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-27', `${J(rec.log)} ${await hashOf(page)}`);
    const bg = await page.evaluate(() => {
        const on = document.querySelector('#ng-days-table .ng-daybtn.ng-on')?.closest('tr');
        const off = document.querySelector('#ng-days-table .ng-daybtn:not(.ng-on)')?.closest('tr');
        return [on ? getComputedStyle(on.children[1]).backgroundColor : '', off ? getComputedStyle(off.children[1]).backgroundColor : ''];
    });
    check(`${tag} ngày đang chọn: đúng một nút bật (aria-pressed), cả dòng tô nền`, J(await onDays(page)) === J(['2026-10-27:true']) && bg[0] === ON_BG && bg[1] !== ON_BG, `${J(await onDays(page))} ${J(bg)}`);
    const cal27 = await readCal(page);
    check(`${tag} … và ô 27 trên lịch được tô theo (viền cam, aria-pressed=true), lịch không vẽ lại số`, J(cal27.sel) === J(['2026-10-27:true']) && J(cal27.pressed) === J(['2026-10-27'])
        && J(cal27.selLine) === J(['solid rgb(245, 158, 11)']) && J(cal27.cells) === J(cal0.cells), `${J(cal27.sel)} ${J(cal27.selLine)}`);
    await page.waitForFunction(() => { const r = document.getElementById('ng-cust')?.getBoundingClientRect(); return r && r.top >= 40 && r.top < 120; },
        null, { timeout: 5000 }).catch(() => {});
    const top = await page.evaluate(() => Math.round(document.getElementById('ng-cust').getBoundingClientRect().top));
    check(`${tag} bấm ngày → cuộn tới thẻ khách (mép trên thẻ cách đỉnh ${top}px, ngay dưới thanh đầu trang)`, top >= 40 && top < 120, top);
    await custChecks(page, d, tag, '2026-10-27');
    const o27 = await orderChecks(page, base, d, '2026-10-27', '', tag);
    const names = (o27.rows || []).map((r) => r.cells[1]);
    const ids = (o27.rows || []).map((r) => r.cells[0]);
    check(`${tag} đơn hàng 27/10: 16 hoá đơn / 2 trang, không có hoá đơn opening / nháp / đã huỷ; tên khách theo HOÁ ĐƠN ("${TEN_CU}"); tên có HTML là chữ`,
        ids.length === 16 && !ids.some((n) => /OPENING|NHAP|HUY/.test(n)) && names.includes(TEN_CU) && !names.includes(TEN_MOI) && names.includes(XSS)
        && await noXss(page), J(ids));
    const raw = o27.o.rows.find((r) => /^0?8:05/.test(r.posting_time || ''));
    check(`${tag} hoá đơn 08:05 (máy chủ trả "${raw?.posting_time}") hiện "08:05" và nằm CUỐI khi sắp giờ giảm dần`, !!raw
        && o27.rows[o27.rows.length - 1].cells[5] === '08:05' && o27.rows[0].cells[5] === '15:20' && o27.rows[0].cells[3].startsWith('−') && o27.rows[0].red,
        J((o27.rows || []).map((r) => r.cells[5])));

    // ── "× Xem cả tháng" → bỏ chọn ──
    await page.click('#ng-cust [data-ng-clear]');
    await ordersIdle(page);
    check(`${tag} "× Xem cả tháng": bỏ chọn ngày (bảng ngày lẫn lịch), bảng khách về cả tháng, thẻ đơn hàng về lời nhắc, URL bỏ d`, !(await onDays(page)).length
        && !(await onCal(page)).length && (await txt(page, '#ng-cust-title')) === 'Khách hàng — cả tháng' && await ordersEmpty(page)
        && (await hashOf(page)) === '#/ngay?m=2026-10', await hashOf(page));
    await custChecks(page, d, tag);

    // ── LỊCH: bấm ô = chọn ngày như bấm ở bảng ngày; bấm ô khác thay ngày; ô trơn không làm gì; bấm lại = bỏ chọn ──
    rec.clear();
    await page.click('#ng-cal [data-cal-date="2026-10-27"]');
    await ordersIdle(page);
    check(`${tag} lịch: bấm ô 27/10 (ô tím đậm) → MỘT lượt get_orders date=2026-10-27, không tải lại báo cáo, URL thêm d=2026-10-27, chỉ ô 27 được tô`,
        J(rec.of(ORDERS)) === J([{ date: '2026-10-27' }]) && !rec.of(REPORT).length && (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-27'
        && J(await onCal(page)) === J(['2026-10-27:true']), `${J(rec.log)} ${await hashOf(page)} ${J(await onCal(page))}`);
    await page.waitForFunction(() => { const r = document.getElementById('ng-cust')?.getBoundingClientRect(); return r && r.top >= 40 && r.top < 120; },
        null, { timeout: 5000 }).catch(() => {});
    const topCal = await page.evaluate(() => Math.round(document.getElementById('ng-cust').getBoundingClientRect().top));
    check(`${tag} lịch: bấm ô → cuộn tới thẻ khách (mép trên cách đỉnh ${topCal}px); dòng 27/10 ở bảng ngày cũng bật, thẻ đơn hàng là của ngày 27/10`, topCal >= 40 && topCal < 120
        && J(await onDays(page)) === J(['2026-10-27:true']) && (await txt(page, '#ng-orders-title')) === 'Chi tiết đơn hàng — ngày 27/10/2026', `${topCal} ${J(await onDays(page))}`);
    await page.click('#ng-cal [data-cal-date="2026-10-20"]');
    await ordersIdle(page);
    check(`${tag} lịch: bấm ô 20/10 khi đang chọn 27/10 → chỉ còn ô 20 được tô (lịch lẫn bảng ngày), URL d=2026-10-20`, J(await onCal(page)) === J(['2026-10-20:true'])
        && J(await onDays(page)) === J(['2026-10-20:true']) && (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-20', `${J(await onCal(page))} ${J(await onDays(page))} ${await hashOf(page)}`);
    await custChecks(page, d, tag, '2026-10-20');
    await orderChecks(page, base, d, '2026-10-20', '', tag);
    const trong = d.days.find((r) => !r.future && !r.sales && !r.returns);
    rec.clear();
    for (const n of [30, trong.day]) await page.locator('#ng-cal .bc-cal-cell').filter({ has: page.locator(`.bc-cal-day:text-is("${n}")`) }).click();
    await page.waitForTimeout(250);
    check(`${tag} lịch: bấm ô trơn (30/10 chưa tới, ${dm(trong.date)} không hoá đơn) không làm gì — không gọi API, vẫn đang chọn 20/10`, !rec.of(ORDERS).length
        && !rec.of(REPORT).length && J(await onCal(page)) === J(['2026-10-20:true']) && (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-20', `${J(rec.log)} ${await hashOf(page)}`);
    await page.click('#ng-cal [data-cal-date="2026-10-20"]');
    await ordersIdle(page);
    check(`${tag} lịch: bấm lại ô 20/10 → bỏ chọn (không ô nào tô, khách cả tháng, đơn hàng về lời nhắc, URL bỏ d)`, !(await onCal(page)).length && !(await onDays(page)).length
        && await ordersEmpty(page) && (await txt(page, '#ng-cust-title')) === 'Khách hàng — cả tháng' && (await hashOf(page)) === '#/ngay?m=2026-10', await hashOf(page));

    // ── LỊCH: ngày đang chọn là ô TRƠN (ngày không hoá đơn / kênh khác không có số) — tô đúng một ô, gỡ khi đổi / bỏ chọn ──
    await pick(page, '2026-10-06');
    check(`${tag} lịch: chọn 06/10 (không hoá đơn) ở bảng ngày → ô trơn 06 được tô, chỉ một ô`, J(await onCal(page)) === J(['2026-10-06:null']), J(await onCal(page)));
    const tro = await page.$eval('#ng-cal [data-ng-date="2026-10-06"]', (c) => getComputedStyle(c).cursor);
    await page.click('#ng-cal [data-ng-date="2026-10-06"]');
    await ordersIdle(page);
    check(`${tag} lịch: bấm vào chính ô trơn 06 đang tô (con trỏ "${tro}") → bỏ chọn, đúng chú thích "bấm lại để bỏ chọn" (không ô nào tô, URL bỏ d, đơn hàng về lời nhắc)`,
        tro === 'pointer' && !(await onCal(page)).length && !(await onDays(page)).length && (await hashOf(page)) === '#/ngay?m=2026-10' && await ordersEmpty(page),
        `${tro} ${J(await onCal(page))} ${await hashOf(page)}`);
    await pick(page, '2026-10-06');
    await page.click('#ng-cal [data-cal-date="2026-10-20"]');
    await ordersIdle(page);
    check(`${tag} lịch: rồi bấm ô 20/10 → ô 06 gỡ tô, chỉ còn ô 20; bảng ngày (đang ở trang 3) tự về trang 1 có 20/10 đang bật`, J(await onCal(page)) === J(['2026-10-20:true'])
        && J(await onDays(page)) === J(['2026-10-20:true']) && (await pager(page, '#ng-days-table')) === 'Trang 1/3 · 27 dòng', `${J(await onCal(page))} ${J(await onDays(page))} ${await pager(page, '#ng-days-table')}`);
    await page.click('#ng-cal [data-cal-date="2026-10-25"]');
    await ordersIdle(page);
    await page.selectOption('#ng-kenh', 'npp');
    await waitMonth(page, '2026-10');
    await ordersIdle(page);
    const c25 = await page.$eval('#ng-cal [data-ng-date="2026-10-25"]', (c) => [c.hasAttribute('data-cal-date'), c.classList.contains('bc-selected')]);
    check(`${tag} lịch: chọn ô 25/10 (chỉ có trả, kênh Khác) rồi lọc NPP → 25 thành ô trơn nhưng vẫn là ngày đang chọn (một ô tô, URL d=2026-10-25)`,
        J(c25) === J([false, true]) && J(await onCal(page)) === J(['2026-10-25:null']) && (await hashOf(page)) === '#/ngay?m=2026-10&k=npp&d=2026-10-25', `${J(c25)} ${J(await onCal(page))}`);
    await page.click('#ng-cal [data-cal-date="2026-10-20"]');
    await ordersIdle(page);
    check(`${tag} lịch: … bấm ô 20/10 → ô 25 gỡ tô, KHÔNG còn hai ô cùng tô`, J(await onCal(page)) === J(['2026-10-20:true']), J(await onCal(page)));
    await page.click('#ng-cust [data-ng-clear]');
    await ordersIdle(page);
    check(`${tag} lịch: … "× Xem cả tháng" → không ô nào còn tô`, !(await onCal(page)).length && (await hashOf(page)) === '#/ngay?m=2026-10&k=npp', J(await onCal(page)));
    await page.selectOption('#ng-kenh', '');
    await waitMonth(page, '2026-10');
    // Bảng tự lật trang (trang 3 ngắn hơn trang 1): lịch vẫn nằm nguyên dưới ngón tay, con trỏ bàn phím vẫn ở ô ngày vừa bấm
    const yen = await page.evaluate(() => { const o = document.querySelector('#ng-cal [data-cal-date="2026-10-03"]');
        o.scrollIntoView({ block: 'center' });
        o.focus({ preventScroll: true });
        const y = window.scrollY, top = o.getBoundingClientRect().top;
        o.click();
        return [Math.round(window.scrollY - y), Math.round(o.getBoundingClientRect().top - top), document.activeElement === o]; });
    await ordersIdle(page);
    check(`${tag} lịch: bấm ô 03/10 mà bảng ngày phải lật trang: trang không giật, con trỏ vẫn ở ô vừa bấm`, J(yen) === J([0, 0, true]), J(yen));
    check(`${tag} lịch: bấm ô 03/10 khi bảng ngày đang ở trang 1 → bảng ngày lật tới trang 3/3 có 03/10 đang bật`, (await pager(page, '#ng-days-table')) === 'Trang 3/3 · 27 dòng'
        && J(await onDays(page)) === J(['2026-10-03:true']) && J(await onCal(page)) === J(['2026-10-03:true']), `${await pager(page, '#ng-days-table')} ${J(await onDays(page))}`);
    await page.click('#ng-cust [data-ng-clear]');
    await ordersIdle(page);
    // Bảng ngày đang sắp theo "Bán ra": chọn trên lịch một ngày ở trang khác → lật tới trang có ngày đó nhưng GIỮ cách sắp
    // (không quay về ngày giảm dần) và chỗ cuộn ngang của bảng
    await page.click('#ng-days-table th[data-key="sales"]');
    const bySales = d.days.filter((r) => !r.future).reverse().sort((a, b) => b.sales - a.sales);   // như data-table: sắp ổn định từ ngày giảm dần
    const iLow = bySales.map((r, i) => ((r.sales || r.returns || r.orders || r.return_orders) && i >= 10 ? i : -1)).filter((i) => i >= 0).pop();
    const low = bySales[iLow], pg = Math.floor(iLow / 10);
    const l0 = await page.evaluate(() => { const sc = document.querySelector('#ng-days-table .bc-table-scroll'); sc.scrollLeft = 60; return sc.scrollLeft; });
    await page.click(`#ng-cal [data-cal-date="${low.date}"]`);
    await ordersIdle(page);
    const sapXep = await page.evaluate(() => { const th = document.querySelector('#ng-days-table th.bc-sorted');
        return { key: th?.dataset.key, ico: th?.querySelector('.bc-sort-ico')?.textContent, left: document.querySelector('#ng-days-table .bc-table-scroll').scrollLeft,
            dates: [...document.querySelectorAll('#ng-days-table [data-ng-day]')].map((b) => b.getAttribute('data-ng-day')) }; });
    check(`${tag} lịch: bảng ngày đang sắp theo "Bán ra" ▼, bấm ô ${dm(low.date)} (bán ít, trang ${pg + 1}) → bảng lật tới trang ${pg + 1}/3, VẪN sắp theo "Bán ra" ▼ (đúng thứ tự API), dòng ${dm(low.date)} bật, giữ chỗ cuộn ngang (${l0}px)`,
        !!low && (await pager(page, '#ng-days-table')) === `Trang ${pg + 1}/3 · 27 dòng` && sapXep.key === 'sales' && sapXep.ico === '▼'
        && J(sapXep.dates) === J(bySales.slice(pg * 10, pg * 10 + 10).map((r) => r.date)) && J(await onDays(page)) === J([`${low.date}:true`])
        && Math.abs(sapXep.left - l0) <= 1, `${low?.date} ${await pager(page, '#ng-days-table')} ${J(sapXep)}`);
    await page.click('#ng-cust [data-ng-clear]');
    await ordersIdle(page);
    await page.click('#ng-days-table th[data-key="date"]');
    check(`${tag} … bấm tiêu đề "Ngày" → bảng về ngày giảm dần, trang 1/3, dòng đầu 27/10`, (await pager(page, '#ng-days-table')) === 'Trang 1/3 · 27 dòng'
        && (await page.$eval('#ng-days-table [data-ng-day]', (b) => b.getAttribute('data-ng-day'))) === '2026-10-27', await pager(page, '#ng-days-table'));
    // Sắp "Bán ra" rồi "Trả về" (đa số ngày trả về 0 → các dòng bằng nhau giữ thứ tự "Bán ra" như data-table sắp tại chỗ): chọn
    // trên lịch một ngày ở trang khác → trang đích hiện đúng thứ tự người xem đang thấy, không xếp lại các dòng bằng nhau theo ngày
    await page.click('#ng-days-table th[data-key="sales"]');
    await page.click('#ng-days-table th[data-key="returns"]');
    const ngayGiam = d.days.filter((r) => !r.future).reverse();
    const chuoi = ngayGiam.slice().sort((a, b) => b.sales - a.sales).sort((a, b) => b.returns - a.returns);   // thứ tự người xem đang thấy
    const xepLai = ngayGiam.slice().sort((a, b) => b.returns - a.returns);                                    // nếu dựng lại bảng từ ngày giảm dần
    const iT = chuoi.map((r, i) => ((r.sales || r.returns || r.orders || r.return_orders) && i >= 10 ? i : -1)).filter((i) => i >= 0).pop();
    const dich = chuoi[iT], pT = Math.floor(iT / 10);
    const trang1 = await page.$$eval('#ng-days-table [data-ng-day]', (bs) => bs.map((b) => b.getAttribute('data-ng-day')));
    await page.click(`#ng-cal [data-cal-date="${dich.date}"]`);
    await ordersIdle(page);
    const trangT = await page.$$eval('#ng-days-table [data-ng-day]', (bs) => bs.map((b) => b.getAttribute('data-ng-day')));
    const muon = chuoi.slice(pT * 10, pT * 10 + 10).map((r) => r.date);
    check(`${tag} lịch: bảng sắp "Bán ra" rồi "Trả về", bấm ô ${dm(dich.date)} (trang ${pT + 1}) → trang ${pT + 1} giữ đúng thứ tự đang thấy (các ngày trả về 0 vẫn theo "Bán ra", không bị xếp lại theo ngày)`,
        J(trang1) === J(chuoi.slice(0, 10).map((r) => r.date)) && J(trangT) === J(muon) && J(muon) !== J(xepLai.slice(pT * 10, pT * 10 + 10).map((r) => r.date))
        && (await pager(page, '#ng-days-table')) === `Trang ${pT + 1}/3 · 27 dòng` && J(await onDays(page)) === J([`${dich.date}:true`]),
        `${dich.date} ${J(trang1)} ${J(trangT)} ${J(muon)} ${await pager(page, '#ng-days-table')}`);
    await page.click('#ng-cust [data-ng-clear]');
    await ordersIdle(page);
    await page.click('#ng-days-table th[data-key="date"]');

    // ── Tìm khách không dấu (tên + mã) ──
    for (const [q, want] of [['pho', ['NPP Phố Hiến', 'Du lịch Phố Cổ', 'NPP Hải Phòng']], ['DONG', ['NPP Đông Đô', TEN_MOI, 'Co.op Mart Hà Đông']],
        ['Đông', ['NPP Đông Đô', TEN_MOI, 'Co.op Mart Hà Đông']], ['kh-l02', ['KH-L02']], ['kh-n05', [XSS]], ['onerror', [XSS]], ['  quầy ', ['Khách lẻ quầy']]]) {
        await page.fill('#ng-q', q);
        const x = await custChecks(page, d, tag, null, q);
        const got = (await allRows(page, '#ng-cust-table', cellsFn)).map((r) => r[0]).sort();
        check(`${tag} tìm "${q}" → ${want.join(' · ')}`, J(got) === J(want.slice().sort()) && x.cust.length === want.length, J(got));
    }
    await page.fill('#ng-q', 'zzz');
    await custChecks(page, d, tag, null, 'zzz');
    await page.fill('#ng-q', 'pho');
    await pick(page, '2026-10-27');
    const xq = await custChecks(page, d, tag, '2026-10-27', 'pho');
    check(`${tag} ô tìm giữ nguyên khi bấm ngày (27/10 + "pho": ${xq.cust.length} khách)`, await page.$eval('#ng-q', (e) => e.value) === 'pho' && xq.cust.length > 0 && xq.cust.length < 14);
    await page.fill('#ng-q', '');
    await custChecks(page, d, tag, '2026-10-27');

    // ── Bấm lại = bỏ chọn; bấm ngày ở trang 2 không làm bảng nhảy trang; chọn ngày khác thay ngày cũ ──
    await page.click('#ng-days-table [data-ng-day="2026-10-27"]');
    await ordersIdle(page);
    check(`${tag} bấm lại 27/10 → bỏ chọn (khách cả tháng, đơn hàng về lời nhắc, URL bỏ d)`, !(await onDays(page)).length && await ordersEmpty(page)
        && (await txt(page, '#ng-cust-title')) === 'Khách hàng — cả tháng' && (await hashOf(page)) === '#/ngay?m=2026-10', await hashOf(page));
    await showDay(page, '2026-10-11');
    const p2 = await pager(page, '#ng-days-table');
    await page.click('#ng-days-table [data-ng-day="2026-10-11"]');
    await ordersIdle(page);
    check(`${tag} bấm 11/10 (Chủ nhật, trang 2): bảng ngày GIỮ trang 2, nút bật, URL d=2026-10-11`, p2 === 'Trang 2/3 · 27 dòng' && (await pager(page, '#ng-days-table')) === p2
        && J(await onDays(page)) === J(['2026-10-11:true']) && (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-11', `${p2} → ${await pager(page, '#ng-days-table')} ${J(await onDays(page))}`);
    await page.click('#ng-days-table [data-ng-day="2026-10-09"]');
    await ordersIdle(page);
    check(`${tag} bấm 09/10 khi đang chọn 11/10 → chỉ còn 09/10 bật, vẫn trang 2`, J(await onDays(page)) === J(['2026-10-09:true'])
        && (await pager(page, '#ng-days-table')) === p2 && (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-09', J(await onDays(page)));
    await custChecks(page, d, tag, '2026-10-09');
    await orderChecks(page, base, d, '2026-10-09', '', tag);
    await pick(page, '2026-10-25');
    const o25 = await orderChecks(page, base, d, '2026-10-25', '', tag);
    check(`${tag} 25/10 (Chủ nhật chỉ có hoá đơn trả): một dòng Trả đỏ có dấu −`, o25.rows?.length === 1 && o25.rows[0].cells[4] === 'Trả' && o25.rows[0].red
        && o25.rows[0].cells[3] === '−900.000', J(o25.rows));

    // ── 26/10: một hoá đơn ghi tên pháp nhân RẤT DÀI → tên xuống dòng trong ô, không đẩy Giá trị / Loại / Giờ ra ngoài thẻ ──
    await pick(page, '2026-10-26');
    const o26 = await orderChecks(page, base, d, '2026-10-26', '', tag);
    const box = await page.evaluate(() => {
        const sc = document.querySelector('#ng-orders-body .bc-table-scroll');
        const trs = [...document.querySelectorAll('#ng-orders-body tbody tr')];
        const dai = trs.find((r) => r.children[1].textContent.length > 90), ngan = trs.find((r) => r.children[1].textContent.trim().length < 15);
        const b = dai?.children[1].getBoundingClientRect(), gio = dai?.children[5].getBoundingClientRect(), s = sc.getBoundingClientRect();
        return { over: sc.scrollWidth - sc.clientWidth, w: b ? Math.round(b.width) : -1, h: b ? Math.round(b.height) : -1,
            h1: ngan ? Math.round(ngan.getBoundingClientRect().height) : -1, gioIn: !!gio && gio.right <= s.right + 1 && gio.left >= s.left };
    });
    check(mobile ? `${tag} đơn hàng 26/10, tên pháp nhân ${TEN_DAI.length} ký tự: tên xuống dòng, ô tên chỉ rộng ${box.w}px (không kéo bảng dài cả nghìn px)`
        : `${tag} đơn hàng 26/10, tên pháp nhân ${TEN_DAI.length} ký tự: tên xuống dòng, bảng không phải cuộn ngang (tràn ${box.over}px), cột Giờ nằm trong thẻ`,
        (o26.rows || []).some((r) => r.cells[1] === TEN_DAI) && box.h > box.h1 && box.h1 > 0 && (mobile ? box.w > 0 && box.w <= 220 : box.over <= 1 && box.gioIn), J(box));

    // ── Lọc kênh MT khi đang chọn ngày 27/10: giữ ngày, ẩn cột Theo kênh, đơn hàng chỉ còn MT ──
    await pick(page, '2026-10-27');
    rec.clear();
    await page.selectOption('#ng-kenh', 'mt');
    await waitMonth(page, '2026-10');
    await ordersIdle(page);
    check(`${tag} chọn kênh MT: get_daily_report year=2026 month=10 channel=mt; URL #/ngay?m=2026-10&k=mt&d=2026-10-27 (giữ ngày đang chọn)`,
        J(rec.of(REPORT)) === J([{ year: '2026', month: '10', channel: 'mt' }]) && (await hashOf(page)) === '#/ngay?m=2026-10&k=mt&d=2026-10-27'
        && J(await onDays(page)) === J(['2026-10-27:true']), `${J(rec.of(REPORT))} ${await hashOf(page)} ${J(await onDays(page))}`);
    check(`${tag} đổi kênh khi đang chọn ngày: KHÔNG gọi lại get_orders — đơn hàng đã tải của ngày được lọc tại chỗ (${rec.of(ORDERS).length} lượt gọi)`,
        !rec.of(ORDERS).length, J(rec.of(ORDERS)));
    const dmt = await rep(page, base, '2026-10', 'mt');
    check(`${tag} API lọc MT: tổng / ngày / khách theo MT, bảng kênh + phân tách kênh vẫn đủ mọi kênh`, dmt.meta.channel === 'mt' && dmt.totals.sales < d.totals.sales
        && J(dmt.channel_totals) === J(d.channel_totals) && J(dmt.channel_days) === J(d.channel_days) && dmt.customers.every((r) => r.channel === 'mt'), J(dmt.totals));
    await reportChecks(page, dmt, `${tag}[MT]`);
    check(`${tag}[MT] cột "Theo kênh" ẩn khi đang lọc kênh`, !(await heads(page, '#ng-days-table')).includes('Theo kênh') && !(await page.$('#ng-days-table .ng-chip')));
    await custChecks(page, dmt, `${tag}[MT]`, '2026-10-27');
    const omt = await orderChecks(page, base, dmt, '2026-10-27', 'mt', `${tag}[MT]`);
    check(`${tag}[MT] đơn hàng 27/10: 3/16 hoá đơn, đều kênh MT`, omt.rows?.length === 3 && omt.o.rows.length === 16, omt.rows?.length);
    // Kênh Khác + ngày 21/10 (ngày đó không có hoá đơn Khác)
    await page.selectOption('#ng-kenh', 'khac');
    await waitMonth(page, '2026-10');
    await ordersIdle(page);
    const dk = await rep(page, base, '2026-10', 'khac');
    check(`${tag} đổi sang kênh Khác: vẫn giữ ngày 27/10 (URL k=khac&d=2026-10-27)`, (await hashOf(page)) === '#/ngay?m=2026-10&k=khac&d=2026-10-27'
        && J(await onDays(page)) === J(['2026-10-27:true']), await hashOf(page));
    await orderChecks(page, base, dk, '2026-10-27', 'khac', `${tag}[Khác]`);
    await pick(page, '2026-10-21');
    await custChecks(page, dk, `${tag}[Khác]`, '2026-10-21');
    await orderChecks(page, base, dk, '2026-10-21', 'khac', `${tag}[Khác]`);

    // ── Đổi THÁNG khi đang chọn ngày → bỏ chọn NGAY (URL không còn d trong lúc chờ), tháng 9 = API ──
    await page.selectOption('#ng-kenh', '');
    await waitMonth(page, '2026-10');
    await ordersIdle(page);
    check(`${tag} về "Tất cả": URL bỏ k, giữ d=2026-10-21, cột Theo kênh hiện lại`, (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-21'
        && (await heads(page, '#ng-days-table')).includes('Theo kênh'), await hashOf(page));
    const hold = slow(/(^|&)month=9(&|$)/, 700);
    await page.route(REPORT_GLOB, hold);
    rec.clear();
    await page.selectOption('#ng-thang', '2026-09');
    const during = await hashOf(page);
    await waitMonth(page, '2026-09');
    await page.unroute(REPORT_GLOB, hold);
    check(`${tag} đổi sang tháng 9 khi đang chọn 21/10: bỏ chọn ngay khi đổi (URL lúc đang tải: ${during})`, during === '#/ngay?m=2026-09');
    check(`${tag} tháng 9: get_daily_report year=2026 month=9 (không channel), không ngày nào bật, khách cả tháng, đơn hàng về lời nhắc, không gọi get_orders`,
        J(rec.of(REPORT)) === J([{ year: '2026', month: '9' }]) && !rec.of(ORDERS).length && !(await onDays(page)).length && await ordersEmpty(page)
        && (await txt(page, '#ng-cust-title')) === 'Khách hàng — cả tháng' && (await hashOf(page)) === '#/ngay?m=2026-09', `${J(rec.log)} ${await hashOf(page)}`);
    const d9 = await rep(page, base, '2026-09');
    check(`${tag} API tháng 9: tháng đã qua đủ 30 ngày, không ước cả tháng, kỳ so là tháng 8`, !d9.meta.is_current && d9.meta.days_passed === 30
        && d9.totals.run_rate === null && d9.meta.prev_label === 'T8/2026' && d9.days.every((r) => !r.future), J(d9.meta));
    await reportChecks(page, d9, `${tag}[T9]`);
    await custChecks(page, d9, `${tag}[T9]`);

    // ── ↻ khi đang chọn ngày: cả báo cáo lẫn đơn hàng gửi refresh=1, giữ tháng + ngày (bảng mở đúng trang có ngày) ──
    await pick(page, '2026-09-05');
    rec.clear();
    const resp = page.waitForResponse((r) => r.url().includes(REPORT), { timeout: 20000 });
    await page.click('#bc-btn-refresh');
    await resp;
    await waitMonth(page, '2026-09');
    await ordersIdle(page);
    for (let i = 0; i < 40 && !rec.of(ORDERS).length; i++) await page.waitForTimeout(50);   // chờ tối đa 2 giây rồi ĐẾM (không chờ trơ)
    check(`${tag} nút ↻ tải lại BÁO CÁO: đúng một lượt get_daily_report year=2026 month=9 refresh=1`,
        J(rec.of(REPORT)) === J([{ year: '2026', month: '9', refresh: '1' }]), J(rec.of(REPORT)));
    check(`${tag} nút ↻ tải lại cả ĐƠN HÀNG của ngày đang chọn: đúng một lượt get_orders date=2026-09-05 refresh=1 (thấy ${rec.of(ORDERS).length} lượt)`,
        J(rec.of(ORDERS)) === J([{ date: '2026-09-05', refresh: '1' }]), J(rec.of(ORDERS)));
    check(`${tag} sau ↻: vẫn tháng 9 + ngày 05/09, bảng ngày mở trang 3/3 (trang có ngày đang chọn)`, (await hashOf(page)) === '#/ngay?m=2026-09&d=2026-09-05'
        && J(await onDays(page)) === J(['2026-09-05:true']) && (await pager(page, '#ng-days-table')) === 'Trang 3/3 · 30 dòng'
        && await page.$eval('#ng-thang', (e) => e.value) === '2026-09', `${await hashOf(page)} ${await pager(page, '#ng-days-table')}`);
    await custChecks(page, d9, `${tag}[T9]`, '2026-09-05');
    await orderChecks(page, base, d9, '2026-09-05', '', `${tag}[T9]`);

    // ── Tháng 9 + MT: kỳ trước (tháng 8 chỉ có NPP) = 0 → tăng trưởng "—" xám ──
    await page.selectOption('#ng-kenh', 'mt');
    await waitMonth(page, '2026-09');
    await ordersIdle(page);
    const d9mt = await rep(page, base, '2026-09', 'mt');
    check(`${tag} API tháng 9 kênh MT: kỳ trước 0 → tăng trưởng null`, d9mt.totals.sales > 0 && d9mt.totals.sales_growth_pct === null && d9mt.totals.net_growth_pct === null, J(d9mt.totals));
    const x9 = await reportChecks(page, d9mt, `${tag}[T9 MT]`);
    check(`${tag}[T9 MT] tăng trưởng hiện "—" màu xám`, x9.kpi[0].rows[0][1] === '—' && J(x9.gcls) === J(['bc-muted', 'bc-muted'])
        && (await txt(page, '#ng-g-sales')) === '—', J(x9.kpi[0]));

    // ── Tháng trống 7/2026 ──
    await page.selectOption('#ng-kenh', '');
    await waitMonth(page, '2026-09');
    await page.selectOption('#ng-thang', '2026-07');
    await waitMonth(page, '2026-07');
    const d7 = await rep(page, base, '2026-07');
    check(`${tag} API tháng 7: không hoá đơn nào`, d7.totals.sales === 0 && d7.totals.orders === 0 && d7.totals.best_day === null && !d7.customers.length
        && d7.totals.sales_growth_pct === null, J(d7.totals));
    const x7 = await reportChecks(page, d7, `${tag}[T7 trống]`);
    check(`${tag}[T7 trống] dòng tổng không có vế 🏆; 31 ngày đều "—"`, !x7.best.includes('🏆') && x7.best === '0 hoá đơn bán · 0 khách mua · 0 ngày có bán'
        && x7.days.length === 31 && x7.days.every((r) => r.cells[1] === '—' && r.cells[3] === '—'), x7.best);
    await custChecks(page, d7, `${tag}[T7 trống]`);
    check(`${tag}[T7 trống] thẻ đơn hàng: lời nhắc bấm ngày`, await ordersEmpty(page));
    // Về tháng hiện tại bằng ô chọn
    await page.selectOption('#ng-thang', '2026-10');
    await waitMonth(page, '2026-10');
    check(`${tag} về tháng 10: URL #/ngay?m=2026-10, 4 ô số lại = API`, (await hashOf(page)) === '#/ngay?m=2026-10' && J(await readKpi(page)) === J((await exp(page, d)).kpi));

    // ── LỊCH: nút ◀ ● ▶ đổi tháng (● = tháng hiện tại của MÁY CHỦ; ▶ khoá ở tháng hiện tại; giữ bộ lọc kênh) ──
    await pick(page, '2026-10-27');
    rec.clear();
    await page.click('#ng-cal [data-cal-nav="-1"]');
    const luc = [await hashOf(page), await page.$eval('#ng-thang', (e) => e.value)];
    await waitMonth(page, '2026-09');
    await ordersIdle(page);
    const c9 = await readCal(page);
    check(`${tag} lịch ◀ khi đang chọn 27/10: get_daily_report year=2026 month=9, bỏ chọn ngày và đổi ô Tháng NGAY (lúc đang tải: ${luc.join(' · ')}), lịch sang "Tháng 9/2026", nút ▶ mở`,
        J(rec.of(REPORT)) === J([{ year: '2026', month: '9' }]) && !rec.of(ORDERS).length && J(luc) === J(['#/ngay?m=2026-09', '2026-09'])
        && (await hashOf(page)) === '#/ngay?m=2026-09' && c9?.head === 'Tháng 9/2026' && J(c9.nav) === J(['-1:false', '0:false', '1:false']) && !c9.sel.length
        && await ordersEmpty(page), `${J(rec.log)} ${J(luc)} ${c9?.head} ${J(c9?.nav)}`);
    await calChecks(page, d9, await exp(page, d9), `${tag}[T9 qua ◀]`);
    await page.click('#ng-cal [data-cal-nav="-1"]');
    await waitMonth(page, '2026-08');
    const clientYm = await page.evaluate(() => { const n = new Date(); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}`; });
    rec.clear();
    await page.click('#ng-cal [data-cal-nav="0"]');
    await waitMonth(page, '2026-10');
    check(`${tag} lịch ●: từ tháng 8 về thẳng tháng hiện tại của MÁY CHỦ (10/2026) dù đồng hồ trình duyệt đang là ${clientYm} — get_daily_report KHÔNG gửi năm / tháng (máy chủ tự lấy tháng của nó)`,
        clientYm !== '2026-10' && J(rec.of(REPORT)) === J([{}]) && (await hashOf(page)) === '#/ngay?m=2026-10'
        && await page.$eval('#ng-thang', (e) => e.value) === '2026-10', `${clientYm} ${J(rec.of(REPORT))} ${await hashOf(page)}`);
    rec.clear();
    const khoa = await page.$eval('#ng-cal [data-cal-nav="1"]', (b) => b.disabled);
    await page.click('#ng-cal [data-cal-nav="1"]', { force: true, timeout: 2000 }).catch(() => {});
    await page.waitForTimeout(300);
    const sauToi = J(rec.of(REPORT));
    await page.click('#ng-cal [data-cal-nav="0"]');
    await waitMonth(page, '2026-10');
    check(`${tag} lịch ở tháng hiện tại: nút ▶ khoá (không sang tháng chưa tới), bấm ▶ không gửi gì; bấm ● vẫn hỏi lại máy chủ một lượt (không năm / tháng) và ở "Tháng 10/2026"`,
        khoa && sauToi === J([]) && J(rec.of(REPORT)) === J([{}]) && (await hashOf(page)) === '#/ngay?m=2026-10' && (await readCal(page))?.head === 'Tháng 10/2026',
        `${khoa} ${sauToi} ${J(rec.of(REPORT))} ${await hashOf(page)}`);
    rec.clear();
    await page.$eval('#ng-cal [data-cal-nav="1"]', (b) => { b.disabled = false; });
    await page.click('#ng-cal [data-cal-nav="1"]');
    await page.waitForTimeout(400);
    check(`${tag} lịch: gỡ khoá ▶ bằng JS rồi bấm → vẫn không sang tháng 11 (màn tự chặn, không chỉ dựa vào nút khoá)`, !rec.of(REPORT).length
        && (await hashOf(page)) === '#/ngay?m=2026-10' && (await readCal(page))?.head === 'Tháng 10/2026', `${J(rec.of(REPORT))} ${await hashOf(page)}`);
    await page.selectOption('#ng-kenh', 'mt');
    await waitMonth(page, '2026-10');
    rec.clear();
    await page.click('#ng-cal [data-cal-nav="-1"]');
    await waitMonth(page, '2026-09');
    await page.click('#ng-cal [data-cal-nav="1"]');
    await waitMonth(page, '2026-10');
    check(`${tag} lịch ◀ rồi ▶ khi đang lọc kênh MT: báo cáo tháng 9 rồi tháng 10 đều giữ channel=mt; URL #/ngay?m=2026-10&k=mt; ▶ khoá lại`,
        J(rec.of(REPORT)) === J([{ year: '2026', month: '9', channel: 'mt' }, { year: '2026', month: '10', channel: 'mt' }])
        && (await hashOf(page)) === '#/ngay?m=2026-10&k=mt' && (await readCal(page))?.nav[2] === '1:true', `${J(rec.of(REPORT))} ${await hashOf(page)}`);
    await page.selectOption('#ng-kenh', '');
    await waitMonth(page, '2026-10');
    // ◀ / ● khi đã cuộn tới lịch: thẻ lịch đứng yên trên màn hình (thân màn chờ không co lại kéo trang lên)
    const calTop = () => page.evaluate(() => Math.round(document.getElementById('ng-cal-card').getBoundingClientRect().top));
    await page.evaluate(() => window.scrollBy(0, document.getElementById('ng-cal-card').getBoundingClientRect().top - 70));
    const t0 = await calTop(), y0 = await page.evaluate(() => Math.round(window.scrollY));
    // Giữ phản hồi báo cáo ở trình duyệt để đo lúc thân màn đang là khung chờ (máy chủ thử trả lời nhanh hơn một khung hình)
    let mo;
    const cong = new Promise((r) => { mo = r; });
    const giu = async (route) => { await cong; await route.continue(); };
    await page.route(REPORT_GLOB, giu);
    await page.click('#ng-cal [data-cal-nav="-1"]');
    await page.waitForFunction(() => !document.getElementById('ng-cal'));
    await page.waitForTimeout(250);
    const yCho = await page.evaluate(() => Math.round(window.scrollY));
    mo();
    await waitMonth(page, '2026-09');
    await page.unroute(REPORT_GLOB, giu);
    const t1 = await calTop();
    await page.click('#ng-cal [data-cal-nav="0"]');
    await waitMonth(page, '2026-10');
    const t2 = await calTop();
    check(`${tag} lịch: đã cuộn tới lịch (mép trên thẻ cách đỉnh ${t0}px, trang cuộn ${y0}px), bấm ◀ (đang chờ: trang vẫn cuộn ${yCho}px) rồi ● → thẻ lịch đứng yên trên màn hình (${t1}px, ${t2}px)`,
        y0 > 0 && Math.abs(t0 - 70) <= 2 && Math.abs(yCho - y0) <= 2 && Math.abs(t1 - t0) <= 2 && Math.abs(t2 - t0) <= 2, `${t0} ${yCho} ${t1} ${t2} ${y0}`);
    // Khối phía trên lịch đổi chiều cao giữa hai tháng (tháng 7 không có hoá đơn → dòng "ngày bán cao nhất" mất phần 🏆, trên
    // điện thoại ngắn đi một dòng): thẻ lịch vẫn về đúng chỗ người xem đang nhìn
    await page.selectOption('#ng-thang', '2026-08');
    await waitMonth(page, '2026-08');
    const hBest8 = await page.$eval('#ng-best', (e) => e.offsetHeight);
    await page.evaluate(() => window.scrollBy(0, document.getElementById('ng-cal-card').getBoundingClientRect().top - 70));
    const t3 = await calTop();
    await page.click('#ng-cal [data-cal-nav="-1"]');
    await waitMonth(page, '2026-07');
    const hBest7 = await page.$eval('#ng-best', (e) => e.offsetHeight), t4 = await calTop();
    check(`${tag} lịch: từ tháng 8 bấm ◀ sang tháng 7 không hoá đơn (dòng ngày bán cao nhất cao ${hBest8}px → ${hBest7}px) → thẻ lịch vẫn đứng yên (${t3}px → ${t4}px)`,
        Math.abs(t3 - 70) <= 2 && Math.abs(t4 - t3) <= 2 && (!mobile || hBest7 < hBest8), `${hBest8} ${hBest7} ${t3} ${t4}`);
    await page.click('#ng-cal [data-cal-nav="0"]');
    await waitMonth(page, '2026-10');

    // ── Đổi kênh khi ô tìm đang có chữ: chữ trong ô và bảng khách phải cùng MỘT bộ lọc ──
    await page.fill('#ng-q', 'pho');
    await page.selectOption('#ng-kenh', 'npp');
    await waitMonth(page, '2026-10');
    const dnpp = await rep(page, base, '2026-10', 'npp');
    const qv = await page.$eval('#ng-q', (e) => e.value);
    const xq2 = await custChecks(page, dnpp, `${tag}[NPP, ô tìm "${qv}"]`, null, qv);   // bảng = lọc theo đúng chữ ĐANG hiện trong ô
    check(`${tag} đổi kênh khi đang tìm "pho": ô tìm còn nguyên chữ và bảng khách vẫn lọc theo chữ đó (${xq2.cust.length}/${new Set(dnpp.customers.map((r) => r.customer)).size} khách NPP)`,
        qv === 'pho' && xq2.cust.length > 0 && xq2.cust.length < new Set(dnpp.customers.map((r) => r.customer)).size, `ô tìm "${qv}"`);
    await page.fill('#ng-q', '');
    await page.selectOption('#ng-kenh', '');
    await waitMonth(page, '2026-10');

    // ── Bàn phím: ô ngày là NÚT thật — nhận tiêu điểm, Enter chọn, phím cách bỏ chọn ──
    const nut = '#ng-days-table [data-ng-day="2026-10-27"]';
    const kind = await page.$eval(nut, (e) => `${e.tagName}:${e.getAttribute('type')}`);
    rec.clear();
    await page.focus(nut);
    const foc = await page.evaluate(() => document.activeElement?.getAttribute('data-ng-day') || document.activeElement?.tagName);
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => document.querySelector('#ng-days-table .ng-on'), null, { timeout: 4000 }).catch(() => {});
    await ordersIdle(page);
    check(`${tag} bàn phím: ô ngày là <button type="button"> nhận được tiêu điểm; Enter chọn 27/10 (aria-pressed=true, URL có d) + đúng MỘT lượt get_orders`,
        kind === 'BUTTON:button' && foc === '2026-10-27' && J(await onDays(page)) === J(['2026-10-27:true']) && J(rec.of(ORDERS)) === J([{ date: '2026-10-27' }])
        && (await hashOf(page)) === '#/ngay?m=2026-10&d=2026-10-27', `${kind} | tiêu điểm ${foc} | ${J(await onDays(page))} | ${J(rec.of(ORDERS))}`);
    await page.keyboard.press(' ');
    await page.waitForFunction(() => !document.querySelector('#ng-days-table .ng-on'), null, { timeout: 4000 }).catch(() => {});
    await ordersIdle(page);
    check(`${tag} bàn phím: phím cách trên nút đang bật → bỏ chọn (đơn hàng về lời nhắc, URL bỏ d), không gọi thêm get_orders`, !(await onDays(page)).length
        && await ordersEmpty(page) && (await hashOf(page)) === '#/ngay?m=2026-10' && rec.of(ORDERS).length === 1, `${J(await onDays(page))} ${await hashOf(page)} ${J(rec.of(ORDERS))}`);
    // Bàn phím trên nút tháng: Enter trên ◀ → sang tháng 9, tiêu điểm vẫn ở ◀; Enter trên ▶ → về tháng 10, ▶ khoá → tiêu điểm sang ●
    const navFoc = () => page.evaluate(() => document.activeElement?.getAttribute('data-cal-nav') ?? document.activeElement?.tagName);
    await page.focus('#ng-cal [data-cal-nav="-1"]');
    await page.keyboard.press('Enter');
    await waitMonth(page, '2026-09');
    await page.waitForFunction(() => document.activeElement?.getAttribute('data-cal-nav') !== null && document.activeElement?.closest('#ng-cal'), null, { timeout: 5000 }).catch(() => {});
    const f1 = await navFoc();
    await page.focus('#ng-cal [data-cal-nav="1"]');
    await page.keyboard.press('Enter');
    await waitMonth(page, '2026-10');
    await page.waitForFunction(() => document.activeElement?.getAttribute('data-cal-nav') !== null && document.activeElement?.closest('#ng-cal'), null, { timeout: 5000 }).catch(() => {});
    const f2 = await navFoc();
    check(`${tag} bàn phím trên nút tháng: Enter trên ◀ sang tháng 9 và tiêu điểm vẫn ở ◀ (${f1}); Enter trên ▶ về tháng 10, ▶ khoá nên tiêu điểm sang ● (${f2})`,
        f1 === '-1' && f2 === '0' && (await hashOf(page)) === '#/ngay?m=2026-10', `${f1} ${f2} ${await hashOf(page)}`);
    // Bàn phím trên lịch: ô có số là nút thật — Enter chọn, phím cách bỏ chọn
    const o20 = '#ng-cal [data-cal-date="2026-10-20"]';
    rec.clear();
    await page.focus(o20);
    const focCal = await page.evaluate(() => document.activeElement?.getAttribute('data-cal-date') || document.activeElement?.tagName);
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => document.querySelector('#ng-cal .bc-selected'), null, { timeout: 4000 }).catch(() => {});
    await ordersIdle(page);
    const sauEnter = [J(await onCal(page)), await hashOf(page), J(rec.of(ORDERS))];
    await page.keyboard.press(' ');
    await page.waitForFunction(() => !document.querySelector('#ng-cal .bc-selected'), null, { timeout: 4000 }).catch(() => {});
    await ordersIdle(page);
    check(`${tag} bàn phím trên lịch: ô 20/10 nhận tiêu điểm, Enter chọn (URL có d, một lượt get_orders), phím cách bỏ chọn (URL bỏ d, không gọi thêm)`,
        focCal === '2026-10-20' && J(sauEnter) === J([J(['2026-10-20:true']), '#/ngay?m=2026-10&d=2026-10-20', J([{ date: '2026-10-20' }])])
        && !(await onCal(page)).length && (await hashOf(page)) === '#/ngay?m=2026-10' && rec.of(ORDERS).length === 1 && await ordersEmpty(page),
        `tiêu điểm ${focCal} | ${J(sauEnter)} | ${J(await onCal(page))} ${await hashOf(page)}`);
    // Bàn phím trên "× Xem cả tháng": nút nằm trong tiêu đề thẻ khách và bị vẽ lại → tiêu điểm sang tiêu đề thẻ (không rơi về
    // đầu trang, không sang ô tìm), Tab tiếp tới ô tìm khách
    await pick(page, '2026-10-27');
    await page.focus('#ng-cust [data-ng-clear]');
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => !document.querySelector('#ng-cust [data-ng-clear]'), null, { timeout: 4000 }).catch(() => {});
    await ordersIdle(page);
    const fx = await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName);
    await page.keyboard.press('Tab');
    const fx2 = await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName);
    check(`${tag} bàn phím: Enter trên "× Xem cả tháng" → bỏ chọn (URL bỏ d), tiêu điểm sang tiêu đề thẻ khách (${fx}), Tab tiếp tới ô tìm khách (${fx2})`,
        fx === 'ng-cust-title' && fx2 === 'ng-q' && (await hashOf(page)) === '#/ngay?m=2026-10' && !(await onDays(page)).length && await ordersEmpty(page),
        `${fx} ${fx2} ${await hashOf(page)}`);
}

// ─── Chạy ────────────────────────────────────────────────────────────────────
const browser = await chromium.launch();
async function ctxOf(mobile, width = 390) {
    const ctx = await browser.newContext(mobile ? { viewport: { width, height: 844 }, isMobile: true, hasTouch: true }
        : { viewport: { width: 1366, height: 900 } });
    await ctx.addInitScript(installExpect);
    return ctx;
}
/** Mở một URL của màn ở trang MỚI (tải cả trang, không phải đổi hash). */
async function open(mobile, url, { errors = null, before = null, waitUntil = 'load' } = {}) {
    const page = await (await ctxOf(mobile)).newPage();
    if (errors) watch(page, errors);
    const rec = record(page);
    if (before) await before(page);
    await page.goto(url, { waitUntil });
    return { page, rec };
}
const done = async (page, tag, errors) => {
    const o = await overflow(page);
    check(`${tag} không cuộn ngang trang (${o}px)`, o <= 1);
    if (errors) check(`${tag} không lỗi JS / HTTP`, errors.length === 0, errors.join(' | '));
    await page.context().close();
};

await setHidden(await (await ctxOf(false)).newPage(), ['ngay'], false).catch(() => {});
for (const [role, base] of [['người xem', viewer], ['quản trị', admin]]) {
    for (const mobile of [false, true]) {
        const page = await (await ctxOf(mobile)).newPage();
        const errors = [];
        watch(page, errors);
        const tag = `[${role}${mobile ? ' 390' : ''}]`;
        console.log(`\n— ${role} · ${mobile ? 'điện thoại 390px' : 'desktop 1366px'}`);
        try { await scenario(page, base, mobile, role); } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
        await done(page, tag, errors);
    }
}

// ── Mở bằng URL ──
console.log('\n— Mở bằng URL có m / k / d');
{
    const errors = [];
    const { page: P, rec } = await open(false, `${viewer}/bc#/ngay?m=2026-10&k=npp&d=2026-10-09`, { errors });
    try {
        await waitMonth(P, '2026-10');
        await ordersIdle(P);
        const dn = await rep(P, viewer, '2026-10', 'npp');
        check('[URL m+k+d] #/ngay?m=2026-10&k=npp&d=2026-10-09: báo cáo year=2026 month=10 channel=npp, đơn hàng date=2026-10-09, URL giữ nguyên',
            J(rec.of(REPORT)) === J([{ year: '2026', month: '10', channel: 'npp' }]) && J(rec.of(ORDERS)) === J([{ date: '2026-10-09' }])
            && (await hashOf(P)) === '#/ngay?m=2026-10&k=npp&d=2026-10-09', `${J(rec.log)} ${await hashOf(P)}`);
        check('[URL m+k+d] hai ô chọn đúng tháng + kênh; bảng ngày mở trang 2/3 có 09/10 đang bật', await P.$eval('#ng-thang', (e) => e.value) === '2026-10'
            && await P.$eval('#ng-kenh', (e) => e.value) === 'npp' && (await pager(P, '#ng-days-table')) === 'Trang 2/3 · 27 dòng'
            && J(await onDays(P)) === J(['2026-10-09:true']), `${await pager(P, '#ng-days-table')} ${J(await onDays(P))}`);
        check('[URL m+k+d] lịch mở sẵn ô 09/10 đang chọn, tiêu đề thẻ "Lịch doanh số — kênh NPP"', J(await onCal(P)) === J(['2026-10-09:true'])
            && (await readCal(P))?.title === 'Lịch doanh số — kênh NPP', J(await onCal(P)));
        await custChecks(P, dn, '[URL m+k+d]', '2026-10-09');
        await orderChecks(P, viewer, dn, '2026-10-09', 'npp', '[URL m+k+d]');
        await reportChecks(P, dn, '[URL m+k+d]');
    } catch (e) { check('[URL m+k+d] kịch bản chạy hết', false, e.message.split('\n')[0]); }
    await done(P, '[URL m+k+d]', errors);
}
for (const [name, hash, want, mobile, fn] of [
    ['k + d sai → bỏ qua', '#/ngay?m=2026-10&k=xyz&d=2026-13-45', '#/ngay?m=2026-10', true, async (P, rec) => await P.$eval('#ng-kenh', (e) => e.value) === ''
        && J(rec.of(REPORT)) === J([{ year: '2026', month: '10' }]) && !rec.of(ORDERS).length && !(await onDays(P)).length && await ordersEmpty(P)],
    ['chỉ có d → mở tháng của ngày đó', '#/ngay?d=2026-09-12', '#/ngay?m=2026-09&d=2026-09-12', false, async (P, rec) => J(rec.of(REPORT)) === J([{ year: '2026', month: '9' }])
        && J(rec.of(ORDERS)) === J([{ date: '2026-09-12' }]) && J(await onDays(P)) === J(['2026-09-12:true']) && J(await onCal(P)) === J(['2026-09-12:true'])
        && (await txt(P, '#ng-orders-title')) === 'Chi tiết đơn hàng — ngày 12/09/2026' && (await txt(P, '#ng-cust-title')).startsWith('Khách hàng ngày 12/09')],
    ['d khác tháng với m → bỏ d', '#/ngay?m=2026-10&d=2026-09-12', '#/ngay?m=2026-10', true, async (P, rec) => !rec.of(ORDERS).length && !(await onDays(P)).length && await ordersEmpty(P)],
    ['d là ngày chưa tới → bỏ d', '#/ngay?m=2026-10&d=2026-10-29', '#/ngay?m=2026-10', false, async (P, rec) => !rec.of(ORDERS).length && !(await onDays(P)).length
        && !(await onCal(P)).length && await ordersEmpty(P)],
    ['m không đệm số 0', '#/ngay?m=2026-9', '#/ngay?m=2026-09', true, async (P, rec) => J(rec.of(REPORT)) === J([{ year: '2026', month: '9' }])
        && await P.$eval('#ng-thang', (e) => e.value) === '2026-09'],
    ['m sai → tháng hiện tại', '#/ngay?m=abc&k=mt', '#/ngay?m=2026-10&k=mt', false, async (P, rec) => J(rec.of(REPORT)) === J([{ channel: 'mt' }])
        && await P.$eval('#ng-thang', (e) => e.value) === '2026-10' && (await txt(P, '#ng-ctx')).includes('kênh MT')],
    ['chỉ có d năm 1999 (máy chủ không nhận) → bỏ qua', '#/ngay?d=1999-12-31', '#/ngay?m=2026-10', false, async (P, rec) => J(rec.of(REPORT)) === J([{}])
        && !rec.of(ORDERS).length && !(await onDays(P)).length && await ordersEmpty(P) && (await P.$$eval('#ng-thang option', (o) => o.length)) === 18],
    ['chỉ có d năm 2101 (máy chủ không nhận) → bỏ qua', '#/ngay?d=2101-01-01&k=npp', '#/ngay?m=2026-10&k=npp', true, async (P, rec) => J(rec.of(REPORT)) === J([{ channel: 'npp' }])
        && !rec.of(ORDERS).length && !(await onDays(P)).length && await ordersEmpty(P) && (await P.$$eval('#ng-thang option', (o) => o.length)) === 18],
    ['Chủ nhật chỉ có trả, kênh Khác', '#/ngay?m=2026-10&k=khac&d=2026-10-25', '#/ngay?m=2026-10&k=khac&d=2026-10-25', true, async (P) => {
        const row = (await P.$$eval('#ng-days-table tbody tr', dayFn)).find((r) => r.date === '2026-10-25');
        return J(row?.cells) === J(['25/10 · CN', '—', '900k', '-900k', '0 · 1 trả', '0']) && (await txt(P, '#ng-orders-sub')) === 'Chỉ hoá đơn kênh Khác · 1/1 hoá đơn của ngày';
    }],
]) {
    const errors = [];
    const { page: P, rec } = await open(mobile, `${viewer}/bc${hash}`, { errors });
    const tag = `[URL ${name}${mobile ? ' 390' : ''}]`;
    try {
        await settle(P);
        await waitCharts(P);
        await ordersIdle(P);
        const h = await hashOf(P);
        check(`${tag} ${hash} → ${want}`, h === want && await fn(P, rec), `${h} ${J(rec.log)}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag, errors);
}
// Tháng nằm ngoài 18 tháng: thêm vào ô chọn chứ không lặng lẽ đổi tháng
{
    const errors = [];
    const { page: P } = await open(false, `${viewer}/bc#/ngay?m=2025-01`, { errors });
    try {
        await waitMonth(P, '2025-01');
        const opts = await P.$$eval('#ng-thang option', (o) => o.map((x) => [x.value, x.textContent.trim(), x.selected]));
        const dx = await rep(P, viewer, '2025-01');
        check('[URL ngoài 18 tháng] #/ngay?m=2025-01: ô Tháng có thêm "Tháng 1/2025" (19 mục, đang chọn, xếp cuối), URL giữ nguyên', opts.length === 19
            && J(opts[18]) === J(['2025-01', 'Tháng 1/2025', true]) && opts[0][0] === '2026-10' && (await hashOf(P)) === '#/ngay?m=2025-01', J(opts.slice(-2)));
        check('[URL ngoài 18 tháng] API tháng 1/2025: 2 hoá đơn', dx.totals.orders === 2 && dx.meta.days_passed === 31, J(dx.totals));
        await reportChecks(P, dx, '[URL ngoài 18 tháng]');
        await custChecks(P, dx, '[URL ngoài 18 tháng]');
        await P.selectOption('#ng-thang', '2026-10');
        await waitMonth(P, '2026-10');
        check('[URL ngoài 18 tháng] chọn lại tháng 10 → ô Tháng về 18 mục', (await P.$$eval('#ng-thang option', (o) => o.length)) === 18 && (await hashOf(P)) === '#/ngay?m=2026-10');
    } catch (e) { check('[URL ngoài 18 tháng] kịch bản chạy hết', false, e.message.split('\n')[0]); }
    await done(P, '[URL ngoài 18 tháng]', errors);
}
// Tháng chưa bắt đầu (11/2026; hôm nay của máy chủ 27/10/2026) — hai khổ màn
console.log('\n— Tháng chưa bắt đầu');
for (const mobile of [false, true]) {
    const errors = [];
    const tag = `[tháng chưa tới${mobile ? ' 390' : ''}]`;
    const { page: P, rec } = await open(mobile, `${viewer}/bc#/ngay?m=2026-11&k=npp&d=2026-11-03`, { errors });
    try {
        await settle(P);
        const dz = await rep(P, viewer, '2026-11', 'npp');
        const body = await txt(P, '#ng-body');
        check(`${tag} API tháng 11/2026: days_passed 0, mọi số 0 (dù có hoá đơn ghi trước ngày 03/11)`, dz.meta.days_passed === 0 && dz.days.every((r) => r.future)
            && dz.totals.sales === 0 && !dz.customers.length && J(await chuaToi(P, viewer, 11)) === J(['2026-11-03']), J(dz.meta));
        check(`${tag} màn chỉ báo "Tháng 11/2026 chưa bắt đầu": không ô số / lịch / biểu đồ / bảng / thẻ đơn hàng`, body === '🗓️ Tháng 11/2026 chưa bắt đầu'
            && !(await P.$('#ng-kpi, #ng-best, #ng-cal, #ng-days, #ng-cust, #ng-orders, #ng-body canvas, #ng-body table')), body);
        const opts = await P.$$eval('#ng-thang option', (o) => o.map((x) => [x.value, x.selected]));
        check(`${tag} ô Tháng có thêm 2026-11 (đang chọn, xếp đầu), ô Kênh giữ NPP; ngày trên link bị bỏ, không gọi get_orders`, opts.length === 19
            && J(opts[0]) === J(['2026-11', true]) && await P.$eval('#ng-kenh', (e) => e.value) === 'npp' && (await hashOf(P)) === '#/ngay?m=2026-11&k=npp'
            && !rec.of(ORDERS).length && J(rec.of(REPORT)) === J([{ year: '2026', month: '11', channel: 'npp' }]), `${J(opts.slice(0, 2))} ${await hashOf(P)} ${J(rec.log)}`);
        await P.selectOption('#ng-thang', '2026-10');
        await waitMonth(P, '2026-10');
        const dn = await rep(P, viewer, '2026-10', 'npp');
        check(`${tag} chọn lại tháng 10 → có số (kênh NPP giữ nguyên)`, J(await readKpi(P)) === J((await exp(P, dn)).kpi) && (await hashOf(P)) === '#/ngay?m=2026-10&k=npp');
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag, errors);
}

// ── Đồng hồ máy người xem lệch một tháng so với máy chủ: lịch vẫn neo theo tháng hiện tại của MÁY CHỦ (10/2026) ──
console.log('\n— Đồng hồ trình duyệt lệch tháng');
for (const [when, label] of [['2026-09-15T10:00:00', 'chậm một tháng (15/09/2026)'], ['2026-11-15T10:00:00', 'nhanh một tháng (15/11/2026)']]) {
    const errors = [];
    const tag = `[đồng hồ trình duyệt ${label}]`;
    const { page: P, rec } = await open(false, `${viewer}/bc#/ngay`, { errors, before: (pg) => pg.clock.setFixedTime(new Date(when)) });
    try {
        await settle(P);
        await waitCharts(P);
        const c = await readCal(P);
        const nowYm = await P.evaluate(() => { const n = new Date(); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}`; });
        check(`${tag} mở #/ngay: lịch + ô Tháng vẫn là tháng 10/2026 của máy chủ (đồng hồ trình duyệt ${nowYm}), nút ▶ khoá, vòng "hôm nay" ở ô 27/10 của máy chủ`,
            nowYm === when.slice(0, 7) && c?.head === 'Tháng 10/2026' && c.nav[2] === '1:true' && J(c.today) === J(['2026-10-27']) && (await hashOf(P)) === '#/ngay?m=2026-10'
            && await P.$eval('#ng-thang', (e) => e.value) === '2026-10' && (await P.$$eval('#ng-thang option', (o) => o[0].value)) === '2026-10', `${nowYm} ${c?.head} ${await hashOf(P)}`);
        rec.clear();
        await P.click('#ng-cal [data-cal-nav="0"]');
        await waitMonth(P, '2026-10');
        await P.click('#ng-cal [data-cal-nav="1"]', { force: true, timeout: 2000 }).catch(() => {});
        await P.waitForTimeout(400);
        check(`${tag} bấm ● / ▶ khi đang ở tháng hiện tại của máy chủ: ● hỏi máy chủ (không năm / tháng), ▶ không gửi gì — vẫn tháng 10 (không nhảy sang tháng ${Number(when.slice(5, 7))} theo đồng hồ trình duyệt)`,
            J(rec.of(REPORT)) === J([{}]) && (await hashOf(P)) === '#/ngay?m=2026-10' && (await readCal(P))?.head === 'Tháng 10/2026', `${J(rec.of(REPORT))} ${await hashOf(P)}`);
        await P.click('#ng-cal [data-cal-nav="-1"]');
        await waitMonth(P, '2026-09');
        rec.clear();
        await P.click('#ng-cal [data-cal-nav="0"]');
        await waitMonth(P, '2026-10');
        check(`${tag} ◀ sang tháng 9 rồi ●: về tháng 10/2026 của máy chủ`, J(rec.of(REPORT)) === J([{}]) && (await hashOf(P)) === '#/ngay?m=2026-10'
            && (await readCal(P))?.nav[2] === '1:true', `${J(rec.of(REPORT))} ${await hashOf(P)}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag, errors);
}

// ── Tab để mở qua nửa đêm sang tháng mới: lượt tải cũ nói "hôm nay 30/09" (giả tại trình duyệt), máy chủ giờ đã sang 10/2026 ──
console.log('\n— Lịch: tab mở qua tháng mới');
{
    const errors = [];
    const tag = '[lịch: tab mở qua tháng mới]';
    const cu = async (route) => {
        const resp = await route.fetch();
        const j = await resp.json();
        if (j.message?.meta?.month === 9) Object.assign(j.message.meta, { today: '2026-09-30', is_current: true });
        await route.fulfill({ response: resp, json: j });
    };
    const { page: P, rec } = await open(true, `${viewer}/bc#/ngay?m=2026-09`, { errors, before: (pg) => pg.route(REPORT_GLOB, cu) });
    try {
        await waitMonth(P, '2026-09');
        const c0 = await readCal(P);
        const o0 = await P.$$eval('#ng-thang option', (o) => o[0].value);
        await P.unroute(REPORT_GLOB, cu);
        rec.clear();
        await P.click('#ng-cal [data-cal-nav="0"]');
        await waitMonth(P, '2026-10');
        const c1 = await readCal(P);
        check(`${tag} lượt tải cũ: tháng 9 là "tháng hiện tại" (▶ khoá, ô Tháng mới nhất 2026-09); bấm ● → hỏi máy chủ (không năm / tháng) → sang 10/2026, ▶ khoá lại, ô Tháng có 2026-10, vòng "hôm nay" ở 27/10`,
            c0?.nav[2] === '1:true' && o0 === '2026-09' && J(rec.of(REPORT)) === J([{}]) && c1?.head === 'Tháng 10/2026' && c1.nav[2] === '1:true'
            && J(c1.today) === J(['2026-10-27']) && (await hashOf(P)) === '#/ngay?m=2026-10' && (await P.$$eval('#ng-thang option', (o) => o[0].value)) === '2026-10',
            `${J(c0?.nav)} ${o0} ${J(rec.of(REPORT))} ${c1?.head} ${J(c1?.nav)} ${await hashOf(P)}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag, errors);
}

// ── Lịch với payload sửa tại trình duyệt: ngày CHƯA TỚI có số rất lớn, ngày có hoá đơn 0 đ, tháng chỉ có trả ──
console.log('\n— Lịch: payload biên');
{
    const errors = [];
    const tag = '[lịch: payload biên]';
    const tamper = (d) => {
        const x = JSON.parse(JSON.stringify(d));
        const at = (day) => x.days.find((r) => r.day === day);
        if (x.meta.month === 10) {
            const mx = Math.max(...x.days.filter((r) => !r.future).map((r) => r.sales));
            Object.assign(at(29), { sales: mx * 10, net: mx * 10, orders: 3 });          // ngày chưa tới lớn gấp 10 → không được làm đổi ô đậm
            Object.assign(at(6), { orders: 1 });                                         // hoá đơn bán 0 đ
            Object.assign(at(13), { return_orders: 1 });                                 // hoá đơn trả 0 đ
        }
        if (x.meta.month === 7) for (const day of [1, 2, 3, 4, 5]) Object.assign(at(day), { returns: 1_000_000 * day, net: -1_000_000 * day, return_orders: 1 });
        return x;
    };
    const { page: P, rec } = await open(false, `${viewer}/bc#/ngay?m=2026-10`, { errors, before: (pg) => pg.route(REPORT_GLOB, async (route) => {
        const resp = await route.fetch();
        const j = await resp.json();
        if (j.message) j.message = tamper(j.message);
        await route.fulfill({ response: resp, json: j });
    }) });
    try {
        await waitMonth(P, '2026-10');
        const real = await rep(P, viewer, '2026-10');
        const dt = tamper(real);
        const xt = await exp(P, dt);
        const xr = await exp(P, real);
        const hot = (x) => x.cal.cells.filter((c) => c.hot).map((c) => c.date);
        const c = await calChecks(P, dt, xt, tag);
        check(`${tag} ngày chưa tới 29/10 có bán ra gấp 10 ngày cao nhất: ô đậm vẫn y như payload thật (${hot(xr).join(', ')}), ô 29 vẫn trơn`,
            J(hot(xt)) === J(hot(xr)) && hot(xr).includes('2026-10-27') && !!c && !c.cells.some((r) => r.date === '2026-10-29'), `${J(hot(xt))} ${J(hot(xr))}`);
        const z = (c?.cells || []).filter((r) => ['2026-10-06', '2026-10-13'].includes(r.date)).map((r) => `${r.date}:${r.val}`);
        check(`${tag} ngày có hoá đơn 0 đ (06/10 bán, 13/10 trả) là ô bấm được ghi "0" — như bảng ngày`, J(z) === J(['2026-10-06:0', '2026-10-13:0']), J(z));
        rec.clear();
        await P.click('#ng-cal [data-cal-date="2026-10-06"]');
        await ordersIdle(P);
        check(`${tag} bấm ô 06/10 → chọn ngày (một lượt get_orders date=2026-10-06), ô 06 tô`, J(rec.of(ORDERS)) === J([{ date: '2026-10-06' }])
            && J(await onCal(P)) === J(['2026-10-06:true']), `${J(rec.of(ORDERS))} ${J(await onCal(P))}`);
        await P.selectOption('#ng-thang', '2026-07');
        await waitMonth(P, '2026-07');
        const d7 = tamper(await rep(P, viewer, '2026-07'));
        const c7 = await calChecks(P, d7, await exp(P, d7), `${tag}[T7 chỉ có trả]`);
        check(`${tag} tháng chỉ có hoá đơn trả: 5 ô ghi "0", không ô nào tím đậm`, J((c7?.cells || []).map((r) => `${r.val}:${r.hot}`)) === J(Array(5).fill('0:false')), J(c7?.cells));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag, errors);
}

// ── Tháng sớm nhất máy chủ nhận (1/2000): ◀ khoá, không gửi năm 1999 ──
console.log('\n— Lịch: tháng sớm nhất');
{
    const errors = [];
    const tag = '[lịch: tháng 1/2000]';
    const { page: P, rec } = await open(true, `${viewer}/bc#/ngay?m=2000-02`, { errors });
    try {
        await waitMonth(P, '2000-02');
        const n0 = (await readCal(P))?.nav;
        rec.clear();
        await P.click('#ng-cal [data-cal-nav="-1"]');
        await waitMonth(P, '2000-01');
        const n1 = (await readCal(P))?.nav;
        check(`${tag} ở 2/2000 ◀ mở; bấm ◀ → tháng 1/2000 (year=2000 month=1) và ◀ khoá`, n0?.[0] === '-1:false' && n1?.[0] === '-1:true'
            && J(rec.of(REPORT)) === J([{ year: '2000', month: '1' }]) && (await hashOf(P)) === '#/ngay?m=2000-01', `${J(n0)} ${J(n1)} ${J(rec.of(REPORT))}`);
        rec.clear();
        await P.$eval('#ng-cal [data-cal-nav="-1"]', (b) => { b.disabled = false; });
        await P.click('#ng-cal [data-cal-nav="-1"]');
        await P.waitForTimeout(400);
        check(`${tag} gỡ khoá ◀ bằng JS rồi bấm → không gửi năm 1999, vẫn "Tháng 1/2000", không màn lỗi`, !rec.of(REPORT).length && (await hashOf(P)) === '#/ngay?m=2000-01'
            && (await readCal(P))?.head === 'Tháng 1/2000' && !(await txt(P, '#ng-body')).includes('Không tải được'), `${J(rec.of(REPORT))} ${await hashOf(P)}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag, errors);
}

// ── Chart.js tải chậm: tiêu điểm về nút ◀ NGAY khi lịch vẽ xong, và không bị giành lại khi biểu đồ tải xong sau đó ──
console.log('\n— Lịch: Chart.js tải chậm');
{
    const errors = [];
    const tag = '[lịch: Chart.js tải chậm]';
    let release;
    const gate = new Promise((r) => { release = r; });
    const holdChart = async (route) => { await gate; await route.fallback(); };
    // Chart.js chèn động: màn vẽ xong trước sự kiện "load" thì "load" phải chờ chính tệp đang bị giữ → chỉ chờ DOMContentLoaded
    const { page: P, rec } = await open(false, `${viewer}/bc#/ngay?m=2026-10`, { errors, waitUntil: 'domcontentloaded',
        before: (pg) => pg.route('**/chart.umd.js*', holdChart) });
    try {
        await settle(P);
        const coChart = await P.evaluate(() => !!window.Chart);
        await P.focus('#ng-cal [data-cal-nav="-1"]');
        rec.clear();
        await P.keyboard.press('Enter');
        await P.waitForFunction(() => !document.querySelector('.bc-main .bc-skeleton')
            && (document.getElementById('ng-ctx')?.textContent || '').replace(/\s+/g, ' ').includes('Tháng 9/2026 ·'), null, { timeout: 20000 });
        const f1 = await P.evaluate(() => document.activeElement?.getAttribute('data-cal-nav') ?? document.activeElement?.tagName);
        check(`${tag} Enter trên ◀ khi Chart.js chưa tải xong: tháng 9 hiện số, tiêu điểm về ◀ NGAY (không chờ biểu đồ) (${f1})`, !coChart && f1 === '-1'
            && J(rec.of(REPORT)) === J([{ year: '2026', month: '9' }]), `${coChart} ${f1} ${J(rec.of(REPORT))}`);
        await P.focus('#ng-q');
        await P.keyboard.type('pho');
        release();
        await waitCharts(P);
        await P.waitForTimeout(400);
        const f2 = await P.evaluate(() => [document.activeElement?.id || document.activeElement?.tagName, document.getElementById('ng-q')?.value]);
        check(`${tag} … rồi gõ "pho" vào ô tìm khách; Chart.js tải xong sau đó KHÔNG giành tiêu điểm về ◀ (${J(f2)})`, J(f2) === J(['ng-q', 'pho'])
            && (await hashOf(P)) === '#/ngay?m=2026-09', `${J(f2)} ${await hashOf(P)}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    release();
    await done(P, tag, errors);
}

// ── API lỗi (chặn tại trình duyệt) ──
console.log('\n— API lỗi');
{
    const pe = [];
    const { page: E } = await open(true, `${viewer}/bc#/ngay?m=2026-10&k=mt&d=2026-10-27`, { before: async (p) => {
        p.on('pageerror', (e) => pe.push(e.message));
        await p.route(REPORT_GLOB, fail500);
    } });
    try {
        await E.waitForFunction(() => document.querySelector('#ng-body .bc-empty'), null, { timeout: 20000 });
        const b = await txt(E, '#ng-body');
        check('[báo cáo 500] màn báo "Không tải được doanh số theo ngày" + câu tiếng Việt, không lộ lời của máy chủ; hai ô chọn còn (10/2026, MT); không pageerror', b.includes('Không tải được doanh số theo ngày')
            && b.includes(CAU_500) && !b.includes('hỏng thử') && await E.$eval('#ng-thang', (e) => e.value) === '2026-10' && await E.$eval('#ng-kenh', (e) => e.value) === 'mt'
            && !(await E.$('#ng-kpi')) && !pe.length, `${b} ${pe.join(' | ')}`);
        await E.unroute(REPORT_GLOB, fail500);
        await E.selectOption('#ng-kenh', 'npp');
        await waitMonth(E, '2026-10');
        await ordersIdle(E);
        check('[báo cáo 500] hết lỗi, chọn kênh NPP → có số, ngày 27/10 trên link vẫn được chọn và có đơn hàng', !!(await E.$('#ng-kpi'))
            && J(await onDays(E)) === J(['2026-10-27:true']) && (await txt(E, '#ng-orders-title')) === 'Chi tiết đơn hàng — ngày 27/10/2026'
            && (await hashOf(E)) === '#/ngay?m=2026-10&k=npp&d=2026-10-27' && !!(await E.$('#ng-orders-body tbody tr')), await hashOf(E));
        // Lỗi khi ĐỔI THÁNG sau một lượt tốt: báo lỗi của tháng vừa chọn, chọn lại tháng khác thì có số
        await E.fill('#ng-q', 'pho');
        const only9 = (route) => (/(^|&)month=9(&|$)/.test(route.request().postData() || '') ? fail500(route) : route.continue());
        await E.route(REPORT_GLOB, only9);
        await E.selectOption('#ng-thang', '2026-09');
        await E.waitForFunction(() => document.querySelector('#ng-body .bc-empty') && !document.querySelector('.bc-main .bc-skeleton'), null, { timeout: 20000 });
        check('[báo cáo 500 khi đổi tháng] thân màn báo lỗi, ô Tháng ở 2026-09, URL m=2026-09, không còn số tháng 10', (await txt(E, '#ng-body')).includes('Không tải được doanh số theo ngày')
            && await E.$eval('#ng-thang', (e) => e.value) === '2026-09' && (await hashOf(E)) === '#/ngay?m=2026-09&k=npp' && !(await E.$('#ng-kpi')) && !pe.length, await hashOf(E));
        await E.unroute(REPORT_GLOB, only9);
        await E.click('#ng-body [data-thu-lai]');
        await waitMonth(E, '2026-09');
        check('[báo cáo 500 khi đổi tháng] bấm Thử lại → đúng tháng 9, kênh NPP; chữ đang tìm khách còn nguyên', !!(await E.$('#ng-kpi')) && (await hashOf(E)) === '#/ngay?m=2026-09&k=npp'
            && await E.$eval('#ng-thang', (e) => e.value) === '2026-09' && await E.$eval('#ng-q', (e) => e.value) === 'pho', await hashOf(E));
        await E.selectOption('#ng-thang', '2026-10');
        await waitMonth(E, '2026-10');
        check('[báo cáo 500 khi đổi tháng] chọn lại tháng 10 → có số', !!(await E.$('#ng-kpi')) && (await hashOf(E)) === '#/ngay?m=2026-10&k=npp');
    } catch (e) { check('[báo cáo 500] kịch bản chạy hết', false, e.message.split('\n')[0]); }
    await done(E, '[báo cáo 500]');
}
{
    const pe = [];
    const { page: E, rec } = await open(false, `${viewer}/bc#/ngay`, { before: async (p) => {
        p.on('pageerror', (e) => pe.push(e.message));
        await p.route(ORDERS_GLOB, fail500);
    } });
    try {
        await waitMonth(E, '2026-10');
        const d = await rep(E, viewer);
        await pick(E, '2026-10-26');
        const b = await txt(E, '#ng-orders-body');
        check('[đơn hàng 500] thẻ đơn hàng báo "Không tải được đơn hàng của ngày" + câu tiếng Việt; không pageerror', b.includes('Không tải được đơn hàng của ngày')
            && b.includes(CAU_500) && !b.includes('hỏng thử') && (await txt(E, '#ng-orders-title')) === 'Chi tiết đơn hàng — ngày 26/10/2026' && !pe.length, `${b} ${pe.join(' | ')}`);
        check('[đơn hàng 500] lỗi chỉ hỏng thẻ đơn hàng: ô số, biểu đồ, bảng ngày còn nguyên; bảng khách vẫn lọc theo ngày 26/10', J(await readKpi(E)) === J((await exp(E, d)).kpi)
            && (await readCharts(E)).n === 2 && J(await onDays(E)) === J(['2026-10-26:true']));
        await custChecks(E, d, '[đơn hàng 500]', '2026-10-26');
        await E.unroute(ORDERS_GLOB, fail500);
        await E.fill('#ng-q', 'pho');
        await E.evaluate(() => { window.__lich = document.querySelector('#ng-cal > *'); });
        rec.clear();
        await E.click('#ng-orders-body [data-thu-lai]');
        await E.waitForFunction(() => document.querySelector('#ng-orders-body tbody tr'), null, { timeout: 15000 });
        check('[đơn hàng 500] bấm Thử lại ở thẻ đơn hàng → chỉ tải lại đơn hàng ngày 26/10; lịch đứng yên, chữ đang tìm khách còn nguyên',
            J(rec.log.map((x) => [x.method, x.body.date])) === J([[ORDERS, '2026-10-26']]) && await E.evaluate(() => window.__lich.isConnected && document.getElementById('ng-q').value === 'pho'), J(rec.log));
        await E.fill('#ng-q', '');
        await pick(E, '2026-10-20');
        await orderChecks(E, viewer, d, '2026-10-20', '', '[đơn hàng 500 → hết lỗi]');
    } catch (e) { check('[đơn hàng 500] kịch bản chạy hết', false, e.message.split('\n')[0]); }
    await done(E, '[đơn hàng 500]');
}

{
    const CDN = /cdn\.jsdelivr\.net/, trong = saoTrong();
    const { page: E, rec } = await open(true, `${viewer}/bc#/ngay`, { before: (p) => p.route(CDN, (r) => r.abort()) });
    const hong = (n) => E.waitForFunction((x) => document.querySelectorAll('#ng-stack-wrap [data-thu-lai], #ng-cum-wrap [data-thu-lai]').length === x, n, { timeout: 20000 });
    try {
        await hong(2);
        await E.fill('#ng-q', 'pho');
        rec.clear();
        await E.click('#ng-cum-wrap [data-thu-lai]');
        await hong(2);
        await E.unroute(CDN);
        await E.click('#ng-stack-wrap [data-thu-lai]');
        await waitCharts(E);
        const ch = await readCharts(E);
        check('[thư viện biểu đồ hỏng] hai khung biểu đồ cùng báo; bấm Thử lại ở một khung là cả hai cùng vẽ, không tải lại số, chữ đang tìm khách còn nguyên',
            ch.n === 2 && ch.stack?.w > 0 && ch.cum?.w > 0 && !rec.log.length && await E.$eval('#ng-q', (e) => e.value) === 'pho', J([ch.n, ch.stack?.w, ch.cum?.w, rec.log]));
        // Tháng không có doanh số: khung cột chồng là lời nhắn, Thử lại không được biến nó thành khung trống
        await E.route(REPORT_GLOB, trong);
        await E.route(CDN, (r) => r.abort());
        await E.reload();
        await hong(2);
        await E.unroute(CDN);
        await E.click('#ng-cum-wrap [data-thu-lai]');
        await E.waitForFunction(() => window.Chart?.getChart('ng-cum'), null, { timeout: 15000 });
        check('[thư viện biểu đồ hỏng] tháng không có doanh số: Thử lại rồi khung cột chồng vẫn báo "Tháng này chưa có doanh số bán ra"',
            (await txt(E, '#ng-stack-wrap')).includes('Tháng này chưa có doanh số bán ra') && !(await E.$('#ng-stack')), await txt(E, '#ng-stack-wrap'));
    } catch (e) { check('[thư viện biểu đồ hỏng] kịch bản chạy hết', false, e.message.split('\n')[0]); }
    await done(E, '[thư viện biểu đồ hỏng]');
}

// ── Phản hồi chậm về sau không được đè phản hồi mới ──
console.log('\n— Phản hồi chậm về sau');
{
    const { page: S } = await open(false, `${viewer}/bc#/ngay`, { before: (p) => p.route(REPORT_GLOB, slow(/(^|&)month=9(&|$)/, 1500)) });
    try {
        await waitMonth(S, '2026-10');
        await S.selectOption('#ng-thang', '2026-09');   // chậm 1,5 giây
        await S.selectOption('#ng-thang', '2026-08');   // nhanh — về trước
        await waitMonth(S, '2026-08');
        await S.waitForTimeout(2300);                    // phản hồi tháng 9 về SAU
        const d8 = await rep(S, viewer, '2026-08');
        const ch = await readCharts(S);
        check('[báo cáo chậm] chọn tháng 9 (chậm) rồi tháng 8: phản hồi tháng 9 về sau KHÔNG đè — màn, ô Tháng, URL, biểu đồ vẫn là tháng 8',
            (await txt(S, '#ng-ctx')).startsWith('Tháng 8/2026 ·') && await S.$eval('#ng-thang', (e) => e.value) === '2026-08' && (await hashOf(S)) === '#/ngay?m=2026-08'
            && J(await readKpi(S)) === J((await exp(S, d8)).kpi) && ch.cum?.sets[0].label === 'Tháng 8/2026' && ch.cum.labels.length === 31 && ch.n === 2,
            `${await txt(S, '#ng-ctx')} | ${await hashOf(S)} | ${ch.cum?.sets[0].label} ${ch.n}`);
    } catch (e) { check('[báo cáo chậm] kịch bản chạy hết', false, e.message.split('\n')[0]); }
    await done(S, '[báo cáo chậm]');
}
for (const mobile of [false, true]) {
    const tag = `[đơn hàng chậm${mobile ? ' 390' : ''}]`;
    const { page: S } = await open(mobile, `${viewer}/bc#/ngay`, { before: (p) => p.route(ORDERS_GLOB, slow(/date=2026-10-20/, 1500)) });
    try {
        await waitMonth(S, '2026-10');
        const d = await rep(S, viewer);
        await S.click('#ng-days-table [data-ng-day="2026-10-20"]');   // đơn hàng ngày 20 chậm 1,5 giây
        await S.click('#ng-days-table [data-ng-day="2026-10-26"]');   // ngày 26 về trước
        await S.waitForFunction(() => document.getElementById('ng-orders-title')?.textContent.includes('26/10/2026') && !document.querySelector('#ng-orders .bc-skeleton'),
            null, { timeout: 15000 });
        await S.waitForTimeout(2300);
        check(`${tag} bấm 20/10 (chậm) rồi 26/10: đơn hàng ngày 20 về sau KHÔNG đè`, J(await onDays(S)) === J(['2026-10-26:true']));
        await orderChecks(S, viewer, d, '2026-10-26', '', tag);
        await custChecks(S, d, tag, '2026-10-26');
        // Bấm ngày chậm rồi bỏ chọn: phản hồi về sau không được vẽ bảng vào thẻ đang nhắc bấm ngày
        await S.click('#ng-days-table [data-ng-day="2026-10-20"]');
        await S.click('#ng-days-table [data-ng-day="2026-10-20"]');
        await S.waitForTimeout(2300);
        check(`${tag} bấm 20/10 (chậm) rồi bỏ chọn: thẻ đơn hàng vẫn là lời nhắc`, await ordersEmpty(S) && !(await onDays(S)).length, await txt(S, '#ng-orders'));
        // Bấm ngày chậm rồi đổi tháng: đơn hàng tháng cũ không hiện dưới tháng mới
        await S.click('#ng-days-table [data-ng-day="2026-10-20"]');
        await S.selectOption('#ng-thang', '2026-09');
        await waitMonth(S, '2026-09');
        await S.waitForTimeout(2300);
        check(`${tag} bấm 20/10 (chậm) rồi đổi sang tháng 9: thẻ đơn hàng của tháng 9 vẫn là lời nhắc, không ngày nào bật`, await ordersEmpty(S) && !(await onDays(S)).length
            && (await hashOf(S)) === '#/ngay?m=2026-09', `${await txt(S, '#ng-orders')} ${await hashOf(S)}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(S, tag);
}

// ── Điện thoại hẹp: bảng kênh không có nút cuộn nên phải đủ 5 cột trong khung ──
console.log('\n— Điện thoại hẹp 360 / 375 px');
for (const width of [360, 375]) {
    const tag = `[điện thoại ${width}]`;
    const P = await (await ctxOf(true, width)).newPage();
    try {
        await P.goto(`${viewer}/bc#/ngay?m=2026-10`);
        await waitMonth(P, '2026-10');
        const x = await exp(P, await rep(P, viewer, '2026-10'));
        const kenh = await P.$$eval('#ng-kenh-table tbody tr', cellsFn);
        const box = await P.evaluate(() => {
            const sc = document.querySelector('#ng-kenh-table .bc-table-scroll'), s = sc.getBoundingClientRect();
            return { over: sc.scrollWidth - sc.clientWidth, cut: [...sc.querySelectorAll('th:last-child, td:last-child')].filter((c) => c.getBoundingClientRect().right > s.right + 1).length };
        });
        check(`${tag} bảng kênh đủ 5 cột trong khung: không phải cuộn ngang trong bảng (tràn ${box.over}px), cột Tỷ trọng không ô nào bị cắt; số = API`,
            box.over <= 1 && !box.cut && !diff(kenh, x.kenh) && x.kenh.length === 5, `${J(box)} ${diff(kenh, x.kenh)}`);
        const c = await readCal(P);
        check(`${tag} lịch: ${x.cal.cells.length} ô có số = API, số không ô nào bị cắt "…" (đơn vị xuống dòng dưới số), lịch nằm trọn trong thẻ`,
            !!c && !diff(c.cells, x.cal.cells) && !c.cut.length && J(c.unit) === J(['block'])
            && await P.evaluate(() => { const g = document.querySelector('#ng-cal .bc-cal-grid').getBoundingClientRect(), k = document.getElementById('ng-cal-card').getBoundingClientRect();
                return g.left >= k.left && g.right <= k.right + 0.5; }), c ? `${diff(c.cells, x.cal.cells)} bị cắt: ${J(c.cut)} ${J(c.unit)}` : 'không có lịch');
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag);
}

// ── Bảng dựng MỘT lần (bảng ngày; bảng đơn hàng của ngày đang chọn) còn phân trang / sắp xếp sau hơn 100 lượt màn vẽ lại bảng khác ──
console.log('\n— Bảng sống lâu');
{
    const errors = [];
    const tag = '[bảng sống lâu]';
    const { page: P } = await open(false, `${viewer}/bc#/ngay?m=2026-10&d=2026-10-27`, { errors });
    try {
        await waitMonth(P, '2026-10');
        await ordersIdle(P);
        const d = await rep(P, viewer, '2026-10');
        const firstDay = () => P.$eval('#ng-days-table [data-ng-day]', (b) => b.getAttribute('data-ng-day'));
        const next = async (root) => { await P.click(`${root} .bc-pager-btn[data-dir="1"]`, { timeout: 5000 }); return pager(P, root); };
        // (a) 110 lượt gõ ô tìm — mỗi lượt màn dựng lại bảng khách
        for (let i = 0; i < 110; i++) await P.fill('#ng-q', i % 2 ? 'n' : 'p');
        const coDong = await P.$$eval('#ng-cust-table tbody tr', (t) => t.length);
        await P.fill('#ng-q', '');
        const p1 = await pager(P, '#ng-days-table');
        const p2 = await next('#ng-days-table');
        check(`${tag} sau 110 lượt gõ ô tìm (mỗi lượt vẽ lại bảng khách): nút "Sau ›" của bảng ngày vẫn sang trang 2`, coDong > 0 && p1 === 'Trang 1/3 · 27 dòng'
            && p2 === 'Trang 2/3 · 27 dòng', `${p1} → ${p2}`);
        const top = d.days.filter((r) => !r.future).reduce((a, b) => (b.returns > a.returns ? b : a));
        await P.click('#ng-days-table th[data-key="returns"]');
        check(`${tag} … bấm tiêu đề "Trả về" của bảng ngày vẫn sắp xếp: dòng đầu là ngày trả về nhiều nhất ${dm(top.date)} (không còn là 27/10), về trang 1`,
            top.date !== '2026-10-27' && (await firstDay()) === top.date && (await pager(P, '#ng-days-table')) === 'Trang 1/3 · 27 dòng',
            `${await firstDay()} ${await pager(P, '#ng-days-table')}`);
        const o1 = await pager(P, '#ng-orders-body');
        const o2 = await next('#ng-orders-body');
        check(`${tag} … nút "Sau ›" của bảng đơn hàng (dựng từ lúc chọn ngày 27/10) vẫn sang trang 2`, o1 === 'Trang 1/2 · 16 dòng' && o2 === 'Trang 2/2 · 16 dòng', `${o1} → ${o2}`);
        // (b) 64 lượt bấm ngày (hai ngày đầu bảng, xen kẽ) — mỗi lượt dựng lại bảng khách + bảng đơn hàng
        const hai = await P.$$eval('#ng-days-table [data-ng-day]', (bs) => bs.slice(0, 2).map((b) => b.getAttribute('data-ng-day')));
        for (let i = 0; i < 64; i++) {
            await P.click(`#ng-days-table [data-ng-day="${hai[i % 2]}"]`);
            await ordersIdle(P);
        }
        const bat = await onDays(P);                    // đọc khi ngày đang chọn còn nằm trên trang đang xem
        const q1 = await next('#ng-days-table');
        await P.click('#ng-days-table th[data-key="date"]');
        check(`${tag} sau thêm 64 lượt bấm ngày (mỗi lượt vẽ lại bảng khách + bảng đơn hàng): bảng ngày vẫn sang trang 2 và sắp lại theo ngày (dòng đầu 27/10)`,
            q1 === 'Trang 2/3 · 27 dòng' && (await firstDay()) === '2026-10-27' && J(bat) === J([`${hai[1]}:true`]), `${q1} ${await firstDay()} ${J(bat)}`);
        await orderChecks(P, viewer, d, hai[1], '', tag);
        // (c) sổ bảng đã đầy; một màn dựng XONG ba bảng rồi mới gắn vào trang (các màn Kho dựng 6–9 bảng một lượt): không bảng
        //     nào trong lượt dựng bị bỏ khỏi sổ, và 150 bảng chưa từng lên trang không đẩy bảng đang trên màn ra khỏi sổ
        const lo = await P.evaluate(async () => {
            const url = performance.getEntriesByType('resource').map((e) => e.name).find((n) => /\/components\/data-table\.js(\?|$)/.test(n));
            if (!url) return null;
            const { dataTable } = await import(url);        // cùng URL ⇒ cùng module, cùng sổ bảng với các màn
            const mk = (n, rows) => dataTable({ rows: Array.from({ length: rows }, (_, i) => ({ a: n * 100 + i })),
                columns: [{ key: 'a', label: 'A' }], sortKey: 'a', sortDir: 'asc' });
            for (let i = 0; i < 150; i++) mk(900 + i, 1);
            const box = document.createElement('div');
            box.id = 'ng-lo-test';
            box.innerHTML = [1, 2, 3].map((n) => `<div data-lo="${n}">${mk(n, 12)}</div>`).join('');
            document.querySelector('.bc-main').appendChild(box);
            return url;
        });
        const loGot = [];
        for (const n of [1, 2, 3]) {
            const root = `#ng-lo-test [data-lo="${n}"]`;
            const cell = () => txt(P, `${root} tbody tr td`);
            const a = `${await pager(P, root)} ${await cell()}`;
            const b = `${await next(root)} ${await cell()}`;
            await P.click(`${root} th[data-key="a"]`);
            loGot.push([a, b, `${await pager(P, root)} ${await cell()}`]);
        }
        const loWant = [1, 2, 3].map((n) => [`Trang 1/2 · 12 dòng ${n * 100}`, `Trang 2/2 · 12 dòng ${n * 100 + 10}`, `Trang 1/2 · 12 dòng ${n * 100 + 11}`]);
        check(`${tag} sổ bảng đã đầy, ba bảng dựng xong mới gắn vào trang: cả ba đều sang được trang 2 và sắp xếp lại được (không bảng nào trong lượt dựng bị bỏ khỏi sổ)`,
            !!lo && J(loGot) === J(loWant), `${lo} ${J(loGot)}`);
        const r1 = await pager(P, '#ng-days-table');
        const r2 = await next('#ng-days-table');
        check(`${tag} … 150 bảng chưa từng lên trang không đẩy bảng ngày ra khỏi sổ: nút "Sau ›" vẫn sang trang 2`,
            r1 === 'Trang 1/3 · 27 dòng' && r2 === 'Trang 2/3 · 27 dòng', `${r1} → ${r2}`);
        await P.evaluate(() => document.getElementById('ng-lo-test')?.remove());
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n')[0]); }
    await done(P, tag, errors);
}

// ── Quản trị ẩn mảng → người xem mất menu, route, API 403; quản trị vẫn thấy ──
console.log('\n— Ẩn mảng Theo ngày');
{
    const A = await (await ctxOf(false)).newPage();
    const V = await (await ctxOf(false)).newPage();
    try {
        const r = await setHidden(A, ['ngay'], true);
        check('quản trị ẩn mảng ngay', r.status() === 200, r.status());
        await V.goto(`${viewer}/bc#/ngay?m=2026-10`);
        await V.waitForFunction(() => !location.hash.startsWith('#/ngay'), null, { timeout: 15000 });
        await V.waitForSelector('#bc-sidebar .bc-side-link', { timeout: 15000 });
        check('người xem: mở #/ngay bị đưa về trang đầu, menu không còn mục Theo ngày', !(await V.$('a[data-route="/ngay"]'))
            && (await V.$('a[data-route="/thang"]')) !== null && !(await V.$('#ng-thang')), V.url());
        for (const [m, a] of [[REPORT, {}], [REPORT, { year: 2026, month: 10, channel: 'npp' }], [ORDERS, { date: '2026-10-27' }], ['bc.api.kd.get_daily', {}]]) {
            const x = await post(V, viewer, m, a);
            check(`người xem: ${m}${Object.keys(a).length ? ` ${J(a)}` : ''} → 403`, x.status === 403 && !x.j.message, `${x.status} ${J(x.j).slice(0, 200)}`);
        }
        await A.goto(`${admin}/bc#/ngay`);
        await waitMonth(A, '2026-10');
        check('quản trị: vẫn mở được, menu có dấu "đang ẩn"', (await A.$('#bc-sidebar a[data-route="/ngay"] .bc-side-hidden')) !== null && !!(await A.$('#ng-kpi')));
        const x = await post(A, admin, REPORT, {});
        check('quản trị: API vẫn 200', x.status === 200 && x.j.message?.meta?.month === 10, x.status);
    } catch (e) {
        check('ẩn mảng: kịch bản chạy hết', false, e.message.split('\n')[0]);
    } finally {
        await setHidden(A, ['ngay'], false).catch(() => {});
    }
    await V.goto(`${viewer}/bc#/ngay`);
    await settle(V).catch(() => {});
    check('mở lại mảng → người xem có lại màn + menu', (await V.$('a[data-route="/ngay"]')) !== null && !!(await V.$('#ng-kpi')));
    await A.context().close();
    await V.context().close();
}

await browser.close();
console.log(`\n${total - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);
