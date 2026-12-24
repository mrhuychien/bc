// #/tong-quan — 4 thẻ tổng quan + 4 thẻ kênh + 3 doughnut (ngành hàng, kênh, top KH).
// Các khối tải song song, khối nào về trước vẽ trước. Kỳ so sánh nằm ở hệ thống cũ (payload có meta.history): lib/so-cu.js.

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtMoney, fmtMoneyFull, fmtPct } from '../lib/format.js';
// Namespace (không import theo tên): tab mở trước deploy giữ format.js cũ chưa có export này.
import * as fmt from '../lib/format.js';
import * as cu from '../lib/so-cu.js';
import { loadChartLib, chartRegistry, PALETTE } from '../lib/chart.js';
import { statCard } from '../components/stat-card.js';
import { skeletonGrid } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';

const charts = chartRegistry();
const CHANNEL_ICONS = { npp: '🚚', mt: '🏬', dulich: '🧳', showroom: '🏪', khac: '📦' };

function byPeriod(rows) { return Object.fromEntries(rows.map((r) => [r.period, r])); }
function money(v) { return `<span title="${fmtMoneyFull(v)}">${fmtMoney(v)}</span>`; }
function ptsDiff(cur, prev) {
    if (cur === null || prev === null || cur === undefined || prev === undefined) return '<span class="bc-muted">—</span>';
    const d = Math.round((cur - prev) * 10) / 10;
    return `<span class="${d <= 0 ? 'bc-up' : 'bc-down'}">${d > 0 ? '+' : ''}${String(d).replace('.', ',')} điểm</span>`;
}

function summaryHtml(res) {
    const p = byPeriod(res.rows), meta = res.meta;
    const cur = p.current, sp = p.same_period, ly = p.last_year;
    const g = meta.growth || {}, c = meta.closed;
    const khongSo = cu.khongSo(meta, 'current', 'same_period');   // hai kỳ không so thẳng được → tăng trưởng của cặp đủ tháng (c)
    const tien = (r, k) => (cu.laUoc(meta, r.period) ? cu.tienUoc(r[k]) : money(r[k]));
    const tyLe = (r) => `${cu.laUoc(meta, r.period) ? '≈ ' : ''}${fmtPct(r.return_rate)}`;
    const the = (label, icon, k, tone) => statCard({ label, icon, tone, value: tien(cur, k),
        rows: [['Cùng kỳ', tien(sp, k)], ['Cả năm ngoái', tien(ly, k)],
            ...(khongSo ? [cu.dongTangTruong(meta, c?.growth[k], k === 'returns')] : [])],
        growth: khongSo ? undefined : g[k], giamTot: k === 'returns' });
    return `<div class="bc-grid bc-grid-4">
        ${the('Doanh số bán ra', '💰', 'sales')}
        ${the('Trả về', '↩️', 'returns', 'danger')}
        ${the('Thực bán', '✅', 'net', 'success')}
        ${statCard({ label: 'Tỷ lệ trả', icon: '📉', value: tyLe(cur), tone: 'warning',
            rows: [['Cùng kỳ', tyLe(sp)], ['Cả năm ngoái', tyLe(ly)],
                !khongSo ? ['So cùng kỳ', ptsDiff(cur.return_rate, sp.return_rate)]
                    : c ? [`So cùng kỳ (${c.label})`, ptsDiff(c.current.return_rate, c.same_period.return_rate)]
                        : ['So cùng kỳ', cu.dongTangTruong(meta)[1]]] })}
    </div>`;
}

/** Dưới bốn thẻ, chỉ khi có kỳ nằm ở hệ thống cũ: kỳ nào lấy từ đâu, vì sao có dấu ≈, thiếu số tháng nào. */
function soCuHtml(meta) {
    if (!meta.history) return '';
    const fy = meta.fy, uoc = cu.cauUoc(meta, ['current', 'same_period'], ['last_year']);
    const nguon = cu.cauNguon(meta, [['current', 'Năm nay', fy.to_date], ['same_period', 'Cùng kỳ', fy.sp_end], ['last_year', 'Cả năm ngoái', fy.ly_end]]);
    return uoc ? `<div class="bc-alert bc-mt-3">${uoc} ${nguon}</div>` : `<div class="bc-note">${nguon}</div>`;
}

function channelsHtml(res) {
    const get = (period, k) => res.rows.find((r) => r.period === period && r.channel_key === k) || {};
    const meta = res.meta, khongSo = cu.khongSo(meta, 'current', 'same_period');
    const tien = (r) => (cu.laUoc(meta, r.period) ? cu.tienUoc(r.sales) : money(r.sales));
    const tt = Object.fromEntries((meta.closed?.rows || []).map((r) => [r.channel_key, r.growth]));
    // Showroom chỉ hiện khi có số (site chưa khai kênh Showroom trong PKD Settings → giữ 4 thẻ như cũ).
    const keys = ['npp', 'mt', 'dulich', 'showroom', 'khac'].filter((k) => k !== 'showroom'
        || ['current', 'same_period'].some((p) => get(p, k).sales || get(p, k).returns));
    return `<div class="bc-grid ${keys.length > 4 ? 'bc-grid-5' : 'bc-grid-4'}">${keys.map((k) => {
        const cur = get('current', k), sp = get('same_period', k);
        const g = sp.sales ? Math.round((cur.sales - sp.sales) / sp.sales * 1000) / 10 : null;
        return statCard({ label: cur.channel || k, icon: CHANNEL_ICONS[k], value: tien(cur),
            rows: [['Cùng kỳ', tien(sp)], ['Tỷ lệ trả', `${cu.laUoc(meta, 'current') ? '≈ ' : ''}${fmtPct(cur.return_rate)}`],
                ...(khongSo ? [cu.dongTangTruong(meta, tt[k])] : [])], growth: khongSo ? undefined : g });
    }).join('')}</div>`;
}

/** Dưới ba biểu đồ, chỉ khi năm nay có phần nằm ở hệ thống cũ: biểu đồ nào gồm phần đó. meta: của khối kênh. */
function coCauNote(meta) {
    if (!cu.cuaSo(meta, 'current').used) return '';
    return `<div class="bc-note">Kênh bán gồm cả phần của năm nay ở hệ thống cũ. Ngành hàng và Top khách hàng chỉ gồm hoá đơn trên ERPNext;
        đủ cả hai hệ thống xem ở ${cu.linkLichSu('', 'Lịch sử bán hàng')}.</div>`;
}

/** uoc: các số là số ước tính → chú thích ghi ≈. */
async function doughnut(canvasId, labels, values, uoc = false) {
    const Chart = await loadChartLib();
    const el = document.getElementById(canvasId);
    if (!el) return;
    const total = values.reduce((a, b) => a + b, 0) || 1;
    charts.add(new Chart(el, {
        type: 'doughnut',
        data: { labels, datasets: [{ data: values, backgroundColor: PALETTE, borderWidth: 2, borderColor: '#fff' }] },
        options: {
            cutout: '58%',
            plugins: {
                legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 11 } } },
                tooltip: { callbacks: { label: (c) => `${c.label}: ${uoc ? '≈ ' : ''}${fmtMoney(c.raw)} (${fmtPct(c.raw / total * 100)})` } },
                datalabels: { display: (c) => c.dataset.data[c.dataIndex] / total >= 0.06, color: '#fff',
                    font: { weight: 700, size: 10 }, formatter: (v) => fmtPct(v / total * 100, 0) },
            },
        },
    }));
}

function chartCard(id, title) {
    return `<div class="bc-card"><div class="bc-card-head"><div class="bc-card-title">${title}</div></div>
        <div class="bc-chart-wrap" id="${id}-wrap"><canvas id="${id}"></canvas></div></div>`;
}

function top(rows, n, labelKey) {
    const head = rows.slice(0, n);
    const rest = rows.slice(n).reduce((a, r) => a + (r.amount || 0), 0);
    const labels = head.map((r) => r[labelKey]);
    const values = head.map((r) => r.amount || 0);
    if (rest > 0) { labels.push('Khác'); values.push(rest); }
    return [labels, values];
}

export async function render({ container, isCurrent }) {
    charts.destroy();
    const fy = window.BC_CONTEXT?.fy;
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Tổng quan kinh doanh</div>
                <div class="bc-view-banner-sub">Năm tài chính ${escapeHtml(fy?.label || '')} · so cùng kỳ năm trước</div></div>
            <span class="bc-view-banner-badge">NTC ${escapeHtml((fy?.start || '').slice(0, 4))}</span>
        </div>
        <div id="tq-summary">${skeletonGrid(4, 128)}</div>
        <div id="tq-so-cu"></div>
        <div class="bc-section-title">Theo kênh</div>
        <div id="tq-channels">${skeletonGrid(4, 110)}</div>
        <div class="bc-section-title">Cơ cấu doanh số</div>
        <div class="bc-grid bc-grid-charts">
            ${chartCard('tq-c-groups', 'Ngành hàng')}${chartCard('tq-c-channels', 'Kênh bán')}${chartCard('tq-c-customers', 'Top khách hàng')}
        </div>
        <div id="tq-co-cau"></div>
        ${fmt.salesBasisNote ? fmt.salesBasisNote() : ''}`;

    const block = (promise, onOk, targetId) => promise.then((res) => { if (isCurrent()) onOk(res); })
        .catch((err) => { if (isCurrent()) fill(targetId, errorState(err)); });

    await Promise.all([
        block(api.kd.summary(), (r) => { fill('tq-summary', summaryHtml(r)); fill('tq-so-cu', soCuHtml(r.meta)); }, 'tq-summary'),
        block(api.kd.channels(), (r) => {
            fill('tq-channels', channelsHtml(r));
            fill('tq-co-cau', coCauNote(r.meta));
            const cur = r.rows.filter((x) => x.period === 'current' && x.sales > 0);
            if (!cur.length) return fill('tq-c-channels-wrap', emptyState({ title: 'Chưa có doanh số' }));
            return doughnut('tq-c-channels', cur.map((x) => x.channel), cur.map((x) => x.sales), cu.laUoc(r.meta, 'current'));
        }, 'tq-channels'),
        block(api.kd.itemGroups(), (r) => {
            if (!r.rows.length) return fill('tq-c-groups-wrap', emptyState({ title: 'Chưa có doanh số' }));
            const [l, v] = top(r.rows, 7, 'item_group');
            return doughnut('tq-c-groups', l, v);
        }, 'tq-c-groups-wrap'),
        block(api.kd.topCustomers(8), (r) => {
            if (!r.rows.length) return fill('tq-c-customers-wrap', emptyState({ title: 'Chưa có doanh số' }));
            return doughnut('tq-c-customers', r.rows.map((x) => x.customer), r.rows.map((x) => x.amount));
        }, 'tq-c-customers-wrap'),
    ]);
}
