// #/cong-no — Phải thu khách hàng: số dư sổ cái như Kế toán (quá hạn phân bổ FIFO), MT theo
// bảng kê chuỗi. Một lượt gọi bc.api.cn.get_receivables; tiền GỒM VAT (khác doanh số trước VAT).
// Từng khách (danh sách, trang ?khach=<mã>) ở components/cong-no-ct.js.

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtDate, fmtMoney, fmtMoneyFull, fmtNum, fmtPct } from '../lib/format.js';
import { loadChartLib, chartRegistry } from '../lib/chart.js';
import { statCard } from '../components/stat-card.js';
import { dataTable } from '../components/data-table.js';
import { skeleton, skeletonGrid } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { batLien, dsKhach, tenKhach, topQuaHan, trangKhach } from '../components/cong-no-ct.js';

const charts = chartRegistry();
// Tuổi nợ: xanh (trong hạn) → vàng → cam → đỏ đậm; xám = chưa rõ hạn.
const BUCKET_COLORS = { current: '#10b981', b1: '#facc15', b2: '#f59e0b', b3: '#f97316', over: '#b91c1c', unknown: '#9ca3af' };

function money(v) { return `<span title="${fmtMoneyFull(v)}">${fmtMoney(v)}</span>`; }

function kpisHtml(d) {
    const k = d.kpis, dso = k.dso || {};
    // Hạn mức so với sổ cái: siêu thị đã hết nợ theo bảng kê vẫn được đếm, mà không có tên trong danh sách bên dưới.
    const hetNo = d.customers ? k.over_limit - d.customers.filter((r) => r.over_limit).length : 0;
    return `<div class="bc-grid bc-grid-4">
        ${statCard({ label: 'Phải thu', icon: '💳', value: money(k.receivable),
            rows: [['Khách trả trước', money(k.advances)], ['Còn phải thu ròng', money(k.net)]] })}
        ${statCard({ label: 'Quá hạn', icon: '⏰', value: money(k.overdue), tone: 'danger',
            rows: [['Tỷ lệ', fmtPct(k.overdue_pct)], ['Số khách quá hạn', fmtNum(k.overdue_customers)],
                ['Chưa rõ hạn', money(k.unknown)]] })}
        ${statCard({ label: `DSO ${fmtNum(dso.window_days)} ngày`, icon: '📆', tone: 'warning',
            value: dso.dso === null || dso.dso === undefined ? '—' : `${String(dso.dso).replace('.', ',')} ngày`,
            rows: [['Nợ trên sổ cái', money(dso.debt)], ['Doanh thu gồm VAT', money(dso.revenue)]] })}
        ${statCard({ label: 'Cần lưu ý', icon: '⚠️',
            value: `${fmtNum(k.over_limit)} <span class="bc-text-sm">khách vượt hạn mức</span>`,
            rows: [...(hetNo > 0 ? [['Gồm siêu thị hết nợ theo bảng kê', fmtNum(hetNo)]] : []), ['Tiền trả chưa gắn HĐ', money(k.unallocated)]] })}
    </div>`;
}

const XEM_LECH = 'Xem từng khoản lệch: app Kế toán, mục Kênh MT, mở từng chuỗi, bấm Vì sao lệch. Khách chưa khai chuỗi thì không có ở đó.';

/** Phải thu ở đây khác số dư sổ cái ở những khoản nào, cộng dần từng khoản ra đúng số dư. Máy chủ bản cũ không gửi d.ledger thì không có khối này. */
function soCaiHtml(d) {
    const s = d.ledger, k = d.kpis, ngay = fmtDate(d.meta.as_of);
    if (!s) return '';
    const mt = d.mt ? s.mt - d.mt.total : 0, lon = (v) => Math.abs(v) >= 1000;
    const dong = [['Trừ tiền khách trả trước', -k.advances], [`Siêu thị: sổ cái ${mt > 0 ? 'cao' : 'thấp'} hơn bảng kê`, mt],
        [`Không kể chứng từ ghi ngày sau ${ngay}`, -s.later], ['Bút toán không gắn với khách nào', s.no_customer]];
    const conLai = s.balance - dong.reduce((a, [, v]) => a + v, k.receivable);
    if (lon(conLai)) dong.push(['Khoản chưa rõ', conLai]);
    const hang = (ten, v, dau = '') => `<tr><th scope="row">${escapeHtml(ten)}</th><td>${v > 0 ? dau : ''}${fmtMoneyFull(Math.round(v) || 0)}</td></tr>`;   // || 0: không ra "-0"
    const tk = s.accounts.filter((a) => a.counted), ke = (ds) => ds.filter((a) => lon(a.balance)).map((a) => `${a.account} (${fmtMoney(a.balance)})`).join(', ');
    const boQua = ke(s.accounts.filter((a) => !a.counted)), sauMt = s.mt_later || 0, sau = s.later + sauMt;
    const khacDso = [lon(sau) && `gồm cả ${fmtMoneyFull(sau)} ghi ngày sau hôm nay${lon(sauMt) ? ` (siêu thị ${fmtMoneyFull(sauMt)})` : ''}`,
        lon(s.no_customer) && 'không kể bút toán không gắn với khách nào'].filter(Boolean).join(', ');
    const ghi = [
        lon(mt) && `Nợ siêu thị ở trang này tính theo bảng kê thanh toán của chuỗi. ${XEM_LECH}`,
        lon(s.later) && `Chứng từ ghi ngày sau hôm nay đã tính vào Phải thu hoặc Khách trả trước, như danh sách của Kế toán${lon(sauMt) ? '; của siêu thị thì chưa' : ''}.`,
        lon(k.dso.debt - s.balance) && `Ô DSO lấy nợ sổ cái ${fmtMoneyFull(k.dso.debt)}${khacDso && `: ${khacDso}`}.`,
        tk.length && `Sổ cái lấy tài khoản ${(tk.length > 1 && ke(tk)) || tk[0].account}.`,
        boQua && `Chưa tính ${boQua}, vì cài đặt của app Kế toán chỉ khai một tài khoản phải thu.`];
    return `<div class="bc-section-title">Đối chiếu với sổ cái</div>
        <div class="bc-card"><table class="bc-cn-doi"><tbody>${hang('Phải thu ở trang này', k.receivable)}
            ${dong.filter(([, v]) => Math.abs(v) >= 1).map(([ten, v]) => hang(ten, v, '+')).join('')}
            ${hang(`Số dư sổ cái đến ${ngay}`, s.balance)}</tbody></table>
            <div class="bc-cn-ghi">${ghi.filter(Boolean).map(escapeHtml).join('<br>')}</div></div>`;
}

function agingTable(d) {
    const B = d.meta.buckets;
    const cols = [
        { key: 'label', label: 'Kênh', align: 'left', sortable: false },
        { key: 'receivable', label: 'Phải thu', render: (r) => money(r.receivable), sortable: false },
        ...B.map((b) => ({ key: b.key, label: b.label, sortable: false,
            render: (r) => (r.buckets[b.key] ? money(r.buckets[b.key]) : '<span class="bc-muted">–</span>') })),
        { key: 'cus', label: 'Khách nợ / quá hạn', sortable: false,
            render: (r) => `${fmtNum(r.customers)} / <b class="${r.overdue_customers ? 'bc-txt-danger' : ''}">${fmtNum(r.overdue_customers)}</b>` },
    ];
    const tot = { label: '<b>Tổng</b>', receivable: `<b>${money(d.kpis.receivable)}</b>`,
        cus: `${fmtNum(d.channels.reduce((a, c) => a + c.customers, 0))} / ${fmtNum(d.kpis.overdue_customers)}` };
    B.forEach((b) => {
        const v = d.channels.reduce((a, c) => a + (c.buckets[b.key] || 0), 0);
        tot[b.key] = v ? `<b>${money(v)}</b>` : '<span class="bc-muted">–</span>';
    });
    return dataTable({ columns: cols, rows: d.channels, totalRow: tot, emptyMessage: 'Không có công nợ phải thu' });
}

async function agingChart(d, isCurrent) {
    const rows = d.channels.filter((c) => c.receivable > 0);
    if (!rows.length) { fill('cn-chart-wrap', emptyState({ title: 'Không có công nợ phải thu' })); return; }
    const Chart = await loadChartLib();
    const el = document.getElementById('cn-chart');
    if (!isCurrent() || !el) return;  // lượt vẽ cũ (Làm mới / chuyển trang lúc đang tải Chart.js) không chiếm canvas mới
    charts.add(new Chart(el, {
        type: 'bar',
        data: {
            labels: rows.map((c) => c.label),
            datasets: d.meta.buckets.map((b) => ({ label: b.label, data: rows.map((c) => c.buckets[b.key] || 0),
                backgroundColor: BUCKET_COLORS[b.key], borderWidth: 0, barThickness: 22 })),
        },
        options: {
            indexAxis: 'y', maintainAspectRatio: false,
            scales: { x: { stacked: true, ticks: { callback: (v) => fmtMoney(v) } }, y: { stacked: true } },
            plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 11 } } },
                tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmtMoney(c.raw)}` } } },
        },
    }));
}

function topHtml(d) {
    return dataTable({
        rows: d.customers ? topQuaHan(d) : d.top_overdue, sortKey: 'overdue', emptyMessage: 'Không có khách quá hạn',
        columns: [
            { key: 'customer', label: 'Khách hàng', align: 'left', render: d.customers ? tenKhach : undefined },
            { key: 'channel', label: 'Kênh' },
            { key: 'receivable', label: 'Phải thu', render: (r) => money(r.receivable) },
            { key: 'overdue', label: 'Quá hạn', render: (r) => `<b class="bc-txt-danger">${money(r.overdue)}</b>` },
            { key: 'max_days', label: 'Quá hạn xa nhất', render: (r) => `${fmtNum(r.max_days)} ngày` },
            { key: 'unknown', label: 'Chưa rõ hạn', render: (r) => (r.unknown ? money(r.unknown) : '–') },
        ],
    });
}

function mtHtml(d) {
    const m = d.mt, meta = d.meta.mt || {};
    if (!m) {
        const why = meta.error ? 'Không đọc được bảng kê chuỗi (lỗi đã ghi Error Log).'
            : 'Hệ thống Kế toán chưa có bảng kê thanh toán của chuỗi.';
        return `<div class="bc-alert">${escapeHtml(why)} Công nợ MT đang tính theo sổ cái như các kênh khác.</div>`;
    }
    const cols = [
        { key: 'chain', label: 'Chuỗi', align: 'left' },
        { key: 'amount', label: 'Còn nợ', render: (r) => money(r.amount) },
        { key: 'overdue', label: 'Quá hạn', render: (r) => (r.overdue ? `<b class="bc-txt-danger">${money(r.overdue)}</b>` : '–') },
        { key: 'count', label: 'Số hoá đơn' },
        { key: 'unknown_term', label: 'HĐ chưa khai hạn', render: (r) => (r.unknown_term ? fmtNum(r.unknown_term) : '–') },
    ];
    if (m.einv_known) cols.push({ key: 'einv_pending', label: 'Nợ trên HĐ chưa có số HĐĐT', render: (r) => (r.einv_pending ? money(r.einv_pending) : '–') });
    const notes = [escapeHtml(meta.basis || '')];
    const soCai = d.ledger ? d.ledger.mt : meta.gl_total;   // đến hôm nay như bảng kê; gl_total có cả chứng từ ghi ngày sau
    if (soCai !== null && soCai !== undefined) {
        const diff = soCai - m.total;
        notes.push(`Số dư sổ cái của khách MT: ${money(soCai)}${Math.abs(diff) >= 1000 ? `, chênh ${money(diff)}. ${XEM_LECH}` : '.'}`);
    }
    const warn = [];
    if (m.orphan_return_count) warn.push(`${fmtNum(m.orphan_return_count)} hoá đơn trả hàng MT (${fmtMoney(m.orphan_return_amount)}) chưa gắn hoá đơn gốc — số còn nợ đang cao hơn thực tế chừng đó.`);
    if (m.pending_review) warn.push(`${fmtMoney(m.pending_review)} tiền chuỗi đã trả nhưng dòng bảng kê còn chờ Kế toán xác nhận — chưa trừ vào nợ.`);
    return `${warn.length ? `<div class="bc-alert">${warn.map(escapeHtml).join('<br>')}</div>` : ''}
        ${dataTable({ rows: m.chains, columns: cols, sortKey: 'overdue', emptyMessage: 'Không còn hoá đơn MT chưa thu' })}
        <div class="bc-note">${notes.join(' ')}</div>`;
}

export async function render({ container, query, isCurrent }) {
    charts.destroy();
    if (query.khach) return trangKhach({ container, ma: query.khach, isCurrent });
    if (!history.state?.bcCn) window.scrollTo(0, 0);   // mở từ menu khi màn trước đang cuộn ở giữa; quay lại thì về chỗ cũ (ds.veCho)
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Phải thu khách hàng</div>
                <div class="bc-view-banner-sub" id="cn-sub">Tiền gồm VAT</div>
                <button type="button" class="bc-btn bc-btn-sm bc-mt-2" id="cn-toi">Xem từng khách ↓</button></div>
            <span class="bc-view-banner-badge" id="cn-badge">💳 Công nợ</span>
        </div>
        <div id="cn-kpis">${skeletonGrid(4, 128)}</div>
        <div id="cn-so-cai">${skeleton(260)}</div>
        <div class="bc-section-title">Tuổi nợ theo kênh</div>
        <div class="bc-card"><div class="bc-chart-wrap" id="cn-chart-wrap"><canvas id="cn-chart"></canvas></div>
            <div id="cn-aging" class="bc-mt-3">${skeleton(160)}</div></div>
        <div class="bc-section-title">Công nợ từng khách hàng</div>
        <div id="cn-khach">${skeleton(320)}</div>
        <div class="bc-section-title">Khách quá hạn nhiều nhất<span id="cn-top-sub"></span></div>
        <div class="bc-card"><div id="cn-top">${skeleton(200)}</div></div>
        <div class="bc-section-title">Siêu thị (MT) theo chuỗi</div>
        <div class="bc-card"><div id="cn-mt">${skeleton(160)}</div></div>
        <div class="bc-note bc-mt-3" id="cn-basis"></div>`;
    document.getElementById('cn-toi').addEventListener('click', () =>
        document.getElementById('cn-khach').scrollIntoView());
    try {
        const d = await api.call('bc.api.cn.get_receivables', { detail: 1 });
        if (!isCurrent()) return;
        fill('cn-sub', `Số liệu ngày ${escapeHtml(fmtDate(d.meta.as_of))} · tiền gồm VAT · ${escapeHtml(d.meta.company)}`);
        fill('cn-kpis', kpisHtml(d));
        fill('cn-so-cai', soCaiHtml(d));
        fill('cn-aging', agingTable(d));
        fill('cn-top', topHtml(d));
        fill('cn-top-sub', d.mt ? ', chưa kể siêu thị tính theo bảng kê' : '');
        fill('cn-mt', mtHtml(d));
        fill('cn-basis', `ⓘ Ngoài MT: số dư sổ cái từng khách (như danh sách công nợ của Kế toán). Tiền khách trả được trừ
            vào hoá đơn cũ nhất trước; hạn = hạn trên hoá đơn, trống thì ngày hoá đơn + ${fmtNum(d.meta.due_days)} ngày. Phần nợ không
            gắn được hoá đơn (vd nợ đầu kỳ ghi bằng bút toán) để ở cột "Chưa rõ hạn". Kênh theo nhóm khách hiện tại.
            DSO tính như Kế toán: nợ sổ cái toàn công ty / doanh thu gồm VAT.`);
        const ds = dsKhach(document.getElementById('cn-khach'), d, query);
        if (ds) {
            batLien(document.getElementById('cn-top'), ds.mo);
            ds.veCho();
        }
        // Biểu đồ lỗi (CDN Chart.js chặn / mạng yếu) chỉ thay khung biểu đồ, không xoá số đã hiện.
        try { await agingChart(d, isCurrent); } catch (e) {
            if (isCurrent()) fill('cn-chart-wrap', errorState(e, 'Không tải được biểu đồ'));
        }
    } catch (err) {
        if (!isCurrent()) return;
        fill('cn-kpis', errorState(err));
        ['cn-so-cai', 'cn-aging', 'cn-chart-wrap', 'cn-khach', 'cn-top', 'cn-mt'].forEach((id) => fill(id, ''));
    }
}
