// #/thang — bar chart 12 tháng năm TC (bắt đầu theo BC Settings): Năm nay /
// Cùng kỳ năm trước / Trả hàng, nhãn tỷ/tr trên cột + bảng tháng có tăng trưởng. Tăng trưởng CHỈ tính trên tháng đã trọn: số của
// tháng đang chạy mới có đến hôm nay, đem so với cả tháng của năm trước thì tháng nào cũng ra giảm.

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtDate, fmtMoney, fmtNum, growthClass, growthText, calcGrowth } from '../lib/format.js';
// Namespace (không import theo tên): tab mở trước deploy giữ format.js cũ chưa có export này.
import * as fmt from '../lib/format.js';
import * as cu from '../lib/so-cu.js';
import { loadChartLib, chartRegistry } from '../lib/chart.js';
import { dataTable } from '../components/data-table.js';
import { kpiGrid } from '../components/kpi-grid.js';
import { skeleton } from '../components/skeleton.js';
import { errorState } from '../components/empty-state.js';

const charts = chartRegistry();
const DASH = '<span class="bc-muted">—</span>';
const tangTruong = (g) => `<span class="${growthClass(g)}">${growthText(g)}</span>`;
/** "YYYY-MM" của tháng thứ i (từ 0) kể từ ngày `dau`. */
function thangThu(dau, i) {
    const n = Number(dau.slice(0, 4)) * 12 + Number(dau.slice(5, 7)) - 1 + i;
    return `${Math.floor(n / 12)}-${String(n % 12 + 1).padStart(2, '0')}`;
}

export async function render({ container, isCurrent }) {
    charts.destroy();
    const fy = window.BC_CONTEXT?.fy;
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Doanh số theo tháng</div>
                <div class="bc-view-banner-sub">Năm tài chính ${escapeHtml(fy?.label || '')} so với năm trước</div></div>
            <span class="bc-view-banner-badge">12 tháng</span>
        </div>
        <div id="th-kpi">${skeleton(70)}</div>
        <div class="bc-card bc-mt-3"><div class="bc-card-head"><div><div class="bc-card-title">Năm nay · Cùng kỳ · Trả hàng</div>
            <div class="bc-card-sub" id="th-sub"></div></div></div>
            <div class="bc-chart-wrap bc-tall" id="th-wrap"><canvas id="th-bar"></canvas></div></div>
        <div class="bc-card bc-mt-3"><div class="bc-card-head"><div class="bc-card-title">Chi tiết tháng</div></div><div id="th-table">${skeleton(200)}</div></div>
        ${fmt.salesBasisNote ? fmt.salesBasisNote() : ''}`;
    let res;
    try {
        res = await api.kd.monthly();
    } catch (err) {
        if (!isCurrent()) return;
        fill('th-kpi', errorState(err));
        fill('th-wrap', '');
        fill('th-table', '');
        return;
    }
    if (!isCurrent()) return;
    const cur = res.rows.filter((r) => r.period === 'current');
    const ly = res.rows.filter((r) => r.period === 'last_year');
    const den = String(res.meta.fy.to_date || ''), [denNam, denThang, denNgay] = den.split('-').map(Number);
    const elapsed = cur.findIndex((r) => r.month === denThang) + 1 || 12;
    const dangChay = denNgay < new Date(denNam, denThang, 0).getDate();   // tháng cuối của `elapsed` chưa trọn
    const tron = elapsed - (dangChay ? 1 : 0);                            // số tháng đã trọn, tính từ đầu năm TC
    const toiNay = `T${denThang} đến ${fmtDate(den, true)}`;
    const uoc = cu.laUoc(res.meta, 'current');   // tháng đang chạy còn thuộc hệ thống cũ (mốc đặt ở tháng này) → số ước tính
    const sum = (arr, k, n = 12) => arr.slice(0, n).reduce((a, r) => a + r[k], 0);
    const curTron = sum(cur, 'sales', tron), lyTron = sum(ly, 'sales', tron);
    // Tháng không hệ thống nào có đủ số (năm nay hoặc năm trước): không so được, và kéo theo cả dòng tổng.
    const { fy_start: dauNay, ly_start: dauTruoc } = res.meta.fy, thieu = cu.thangThieu(res.meta, 'current', 'last_year');
    const soDuoc = (i) => ![dauNay, dauTruoc].some((dau) => thieu.includes(thangThu(dau, i)));
    /** Số của tháng thứ i kể từ `dau`; tháng thiếu số mà cũng không có đồng nào → null ("—"), không phải "bán 0 đồng". */
    const coSo = (v, dau, i) => (v || !thieu.includes(thangThu(dau, i)) ? v || 0 : null);
    // Tháng đang chạy mà không hệ thống nào có số thì cũng không có "số đến ngày nào" để nói
    const nayCoSo = dangChay && ['sales', 'returns'].some((k) => coSo(cur[elapsed - 1][k], dauNay, elapsed - 1) !== null);
    const soThieu = (n, dau) => Array.from({ length: n }, (_, i) => thangThu(dau, i)).filter((t) => thieu.includes(t)).length;
    /** "12 tháng" + chu; trong đó có tháng thiếu số thì "12 tháng, thiếu 2", để số thấp không trông như số đủ. */
    const soThang = (n, dau, chu = '') => `${n} tháng${soThieu(n, dau) ? `, thiếu ${soThieu(n, dau)}` : chu}`;
    const tangTong = tangTruong(cur.slice(0, tron).every((r, i) => soDuoc(i)) ? calcGrowth(curTron, lyTron) : null);
    fill('th-kpi', kpiGrid([
        { label: 'Lũy kế năm nay', value: uoc ? cu.tienUoc(sum(cur, 'sales')) : fmtMoney(sum(cur, 'sales')),
            sub: `${soThang(elapsed, dauNay)}${nayCoSo ? ` (${toiNay})` : ''}` },
        tron ? { label: `Cùng kỳ (${soThang(tron, dauTruoc, ' trọn')})`, value: fmtMoney(lyTron), sub: `Năm nay ${fmtMoney(curTron)} · ${tangTong}` }
            : { label: 'Cùng kỳ', value: '—', sub: 'Chưa có tháng nào trọn để so' },
        { label: `Cả năm trước${soThieu(12, dauTruoc) ? ` (${soThang(12, dauTruoc)})` : ''}`, value: fmtMoney(sum(ly, 'sales')),
            sub: `Trả ${fmtMoney(sum(ly, 'returns'))}` },
    ]));
    fill('th-sub', [nayCoSo ? `T${denThang} mới có số đến ${fmtDate(den, true)}, cột Cùng kỳ là cả tháng.` : '',
        cu.cauNguon(res.meta, [['current', 'Năm nay', den], ['last_year', 'Cùng kỳ', res.meta.fy.ly_end]]),
        cu.cauUoc(res.meta, [], ['current', 'last_year'])].filter(Boolean).join(' '));

    // Biểu đồ lỗi (CDN chặn / mạng yếu) chỉ thay khung biểu đồ: bảng bên dưới vẫn hiện.
    const Chart = await loadChartLib().catch((e) => { if (isCurrent()) fill('th-wrap', errorState(e, 'Không tải được biểu đồ')); });
    if (!isCurrent() || (Chart && !document.getElementById('th-bar'))) return;
    const labels = cur.map((r) => `T${r.month}`);
    const small = window.innerWidth < 640;
    // Cột của tháng đang chạy là số ước tính (uoc): ghi ≈ như trong bảng. Cột Cùng kỳ luôn là cả tháng, không phải ước tính.
    const chuCot = (v, c) => `${uoc && v && c.dataIndex === elapsed - 1 && c.datasetIndex !== 1 ? '≈ ' : ''}${fmtMoney(v)}`;
    if (Chart) charts.add(new Chart(document.getElementById('th-bar'), {
        type: 'bar',
        data: { labels, datasets: [
            { label: 'Năm nay', data: cur.map((r, i) => (i < elapsed ? coSo(r.sales, dauNay, i) : null)), backgroundColor: '#7c3aed', borderRadius: 6 },
            { label: 'Cùng kỳ', data: ly.map((r, i) => coSo(r.sales, dauTruoc, i)), backgroundColor: '#c4b5fd', borderRadius: 6 },
            { label: 'Trả hàng', data: cur.map((r, i) => (i < elapsed ? coSo(r.returns, dauNay, i) : null)), backgroundColor: '#f87171', borderRadius: 6 },
        ] },
        options: {
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: { position: 'bottom' },
                tooltip: { callbacks: {
                    title: (items) => { const i = items[0]?.dataIndex; return i === undefined ? '' : dangChay && i === elapsed - 1 ? toiNay : labels[i]; },
                    label: (c) => `${c.dataset.label}: ${c.raw === null ? '—' : chuCot(c.raw, c)}`,
                } },
                datalabels: { display: (c) => !small && c.datasetIndex < 2 && c.dataset.data[c.dataIndex] > 0,
                    anchor: 'end', align: 'end', rotation: -90, offset: 2, font: { size: 9, weight: 700 },
                    color: '#4b5563', formatter: chuCot },
            },
            layout: { padding: { top: small ? 0 : 36 } },
            scales: { y: { ticks: { callback: (v) => fmtMoney(v) } } },
        },
    }));

    // Tháng chưa tới: năm nay chưa có gì để ghi (không phải bằng 0). Dòng tổng chỉ gồm tháng đã trọn để hai cột so được với nhau.
    const rows = cur.map((r, i) => ({ month: dangChay && i === elapsed - 1 ? `T${r.month} (đến ${fmtDate(den, true)})` : `T${r.month}`,
        fy_month: r.fy_month, uoc: uoc && i === elapsed - 1, sales: i < elapsed ? coSo(r.sales, dauNay, i) : null,
        sp: coSo(ly[i]?.sales, dauTruoc, i), returns: i < elapsed ? coSo(r.returns, dauNay, i) : null,
        growth: i < tron && soDuoc(i) ? calcGrowth(r.sales, ly[i]?.sales || 0) : null }));
    const so = (k) => (r) => (r[k] === null ? DASH : r.uoc ? cu.tienUoc(r[k]) : fmtNum(r[k]));
    const tong = tron === 12 ? 'Tổng' : tron > 1 ? `Tổng (T${cur[0].month} → T${cur[tron - 1].month})` : `Tổng (T${cur[0].month})`;
    fill('th-table', dataTable({
        rows, nho: ['thang'], sortKey: 'fy_month', sortDir: 'asc', pageSize: 12, scrollButtons: false,
        columns: [
            { key: 'month', label: 'Tháng', align: 'left', sortValue: (r) => r.fy_month },
            { key: 'sales', label: 'Năm nay', render: so('sales') },
            { key: 'sp', label: 'Cùng kỳ', render: (r) => (r.sp === null ? DASH : fmtNum(r.sp)) },
            { key: 'growth', label: 'Tăng trưởng', render: (r) => tangTruong(r.growth) },
            { key: 'returns', label: 'Trả hàng', render: so('returns') },
        ],
        totalRow: tron ? { month: tong, sales: fmtNum(curTron), sp: fmtNum(lyTron), growth: tangTong, returns: fmtNum(sum(cur, 'returns', tron)) } : null,
    }));
}
