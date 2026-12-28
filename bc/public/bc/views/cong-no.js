// #/cong-no — Phải thu khách hàng: mọi khách, kể cả siêu thị, nợ theo số dư sổ cái như Kế toán. Siêu thị thì hoá đơn nào còn nợ
// lấy theo bảng kê của chuỗi. Một lượt gọi bc.api.cn.get_receivables; tiền GỒM VAT (khác doanh số trước VAT).
// Từng khách (danh sách, trang ?khach=<mã>) ở components/cong-no-ct.js.
// d.mt chỉ có ở máy chủ bản cũ (vừa cập nhật xong mà chưa khởi động lại): khi đó siêu thị còn tính theo bảng kê.

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtDate, fmtMoney, fmtMoneyFull, fmtNum, fmtPct } from '../lib/format.js';
import { loadChartLib, chartRegistry } from '../lib/chart.js';
import { CHUA_CAP_NHAT } from '../lib/loi.js';
import { statCard } from '../components/stat-card.js';
import { dataTable } from '../components/data-table.js';
import { skeleton, skeletonGrid } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { batLien, dsKhach, tenKhach, topQuaHan, trangKhach } from '../components/cong-no-ct.js';

const charts = chartRegistry();
// Tuổi nợ: xanh (trong hạn) → vàng → cam → đỏ đậm; xám = chưa rõ hạn.
const BUCKET_COLORS = { current: '#10b981', b1: '#facc15', b2: '#f59e0b', b3: '#f97316', over: '#b91c1c', unknown: '#9ca3af' };

function money(v) { return `<span title="${fmtMoneyFull(v)}">${fmtMoney(v)}</span>`; }
const lon = (v) => Math.abs(v) >= 1000;   // chênh dưới một nghìn đồng là số lẻ do làm tròn
/** Dòng tiền khách trả chưa gắn hoá đơn, máy chủ đã trừ tiền trả lại khách. Trả lại nhiều hơn thu thì số âm: đổi nhãn, ghi phần nhiều hơn. */
const chuaGan = (v) => (Math.round(v) < 0 ? ['Trả lại khách nhiều hơn thu, chưa gắn HĐ', money(-v)] : ['Tiền trả chưa gắn HĐ', money(Math.max(v, 0))]);

function kpisHtml(d) {
    const k = d.kpis, dso = k.dso || {};
    // Máy chủ bản cũ: siêu thị đã hết nợ theo bảng kê vẫn được đếm, mà không có tên trong danh sách bên dưới.
    const hetNo = d.mt && d.customers ? k.over_limit - d.customers.filter((r) => r.over_limit).length : 0;
    const hon = d.chains ? d.chains.rows.reduce((a, r) => a + r.above, 0) : 0;
    return `<div class="bc-grid bc-grid-4">
        ${statCard({ label: 'Phải thu', icon: '💳', value: money(k.receivable),
            rows: [['Khách trả trước', money(k.advances)], ['Còn phải thu ròng', money(k.net)]] })}
        ${statCard({ label: 'Quá hạn', icon: '⏰', value: money(k.overdue), tone: 'danger',
            rows: [['Tỷ lệ', fmtPct(k.overdue_pct)], ['Số khách quá hạn', fmtNum(k.overdue_customers)],
                ['Chưa rõ hạn', money(k.unknown)], ...(lon(hon) ? [['Trong đó sổ cái siêu thị cao hơn bảng kê', money(hon)]] : [])] })}
        ${statCard({ label: `DSO ${fmtNum(dso.window_days)} ngày`, icon: '📆', tone: 'warning',
            value: dso.dso === null || dso.dso === undefined ? '—' : `${String(dso.dso).replace('.', ',')} ngày`,
            rows: [['Nợ trên sổ cái', money(dso.debt)], ['Doanh thu gồm VAT', money(dso.revenue)]] })}
        ${statCard({ label: 'Cần lưu ý', icon: '⚠️',
            value: `${fmtNum(k.over_limit)} <span class="bc-text-sm">khách vượt hạn mức</span>`,
            rows: [...(hetNo > 0 ? [['Gồm siêu thị hết nợ theo bảng kê', fmtNum(hetNo)]] : []), chuaGan(k.unallocated)] })}
    </div>`;
}

const XEM_LECH = 'Xem từng khoản lệch: app Kế toán, mục Kênh MT, mở từng chuỗi, bấm Vì sao lệch. Khách chưa khai chuỗi thì không có ở đó.';

/** Phải thu ở đây khác số dư sổ cái ở những khoản nào, cộng dần từng khoản ra đúng số dư. Máy chủ bản cũ thì không có khối này. */
function soCaiHtml(d) {
    const s = d.ledger, k = d.kpis, ngay = fmtDate(d.meta.as_of);
    if (!s || d.mt) return '';
    const dong = [['Trừ tiền khách trả trước', -k.advances], [`Không kể chứng từ ghi ngày sau ${ngay}`, -s.later],
        ['Bút toán không gắn với khách nào', s.no_customer]];
    const conLai = s.balance - dong.reduce((a, [, v]) => a + v, k.receivable);
    if (lon(conLai)) dong.push(['Khoản chưa rõ', conLai]);
    const hang = (ten, v, dau = '') => `<tr><th scope="row">${escapeHtml(ten)}</th><td>${v > 0 ? dau : ''}${fmtMoneyFull(Math.round(v) || 0)}</td></tr>`;   // || 0: không ra "-0"
    const tk = s.accounts.filter((a) => a.counted), ke = (ds) => ds.filter((a) => lon(a.balance)).map((a) => `${a.account} (${fmtMoney(a.balance)})`).join(', ');
    const boQua = ke(s.accounts.filter((a) => !a.counted));
    const khacDso = [lon(s.later) && `gồm cả ${fmtMoneyFull(s.later)} ghi ngày sau hôm nay`,
        lon(s.no_customer) && 'không kể bút toán không gắn với khách nào'].filter(Boolean).join(', ');
    const ghi = [
        lon(s.later) && 'Chứng từ ghi ngày sau hôm nay đã tính vào Phải thu hoặc Khách trả trước, như danh sách của Kế toán.',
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
        rows: d.customers ? topQuaHan(d) : d.top_overdue, sortKey: 'overdue', cls: 'bc-cn-bang', emptyMessage: 'Không có khách quá hạn',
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

const GACH = '<span class="bc-muted">–</span>';
/** Dòng chữ nhỏ dưới con số trong ô: [lời, số], số nhỏ dưới một nghìn đồng thì thôi. */
const chuThich = (cac) => cac.filter(([, v]) => lon(v)).map(([loi, v]) => `<div class="bc-cn-phu">${loi} ${money(v)}</div>`).join('');

/** Siêu thị theo chuỗi: nợ trên sổ cái đặt cạnh số còn nợ theo bảng kê của chuỗi. */
function mtHtml(d) {
    const c = d.chains, tien = (v, hien = money) => (lon(v) ? hien(v) : GACH);
    if (d.mt) return emptyState({ icon: '⏳', title: CHUA_CAP_NHAT });
    if (!c) {
        const why = (d.meta.mt || {}).error ? 'Không đọc được bảng kê chuỗi, lỗi đã được ghi lại cho người quản trị.'
            : 'Hệ thống Kế toán chưa có bảng kê thanh toán của chuỗi.';
        return `<div class="bc-alert">${escapeHtml(why)} Tuổi nợ của siêu thị đang tính như các kênh khác.</div>`;
    }
    // sau: chứng từ ghi ngày sau hôm nay, Phải thu có kể. Cột cuối chỉ đến hôm nay, bằng số ở nút Vì sao lệch của app Kế toán.
    const sau = (r) => r.receivable - r.advance - r.balance, lech = (r) => r.balance - r.statement;
    const cot = [
        ['receivable', 'Phải thu', (r) => money(r.receivable) + chuThich([['chưa trừ khách trả trước', r.advance],
            [sau(r) < 0 ? 'đã trừ phần ghi ngày sau' : 'gồm phần ghi ngày sau', Math.abs(sau(r))]])],
        ['overdue', 'Quá hạn', (r) => tien(r.overdue, (v) => `<b class="bc-txt-danger">${money(v)}</b>`)],
        ['unknown', 'Chưa rõ hạn', (r) => tien(r.unknown) + chuThich([['chưa khai hạn', r.unknown - r.above], ['sổ cái cao hơn bảng kê', r.above]])],
        ['statement', 'Theo\nbảng kê', (r) => tien(r.statement) + chuThich([['chưa có số HĐĐT', r.einv_pending || 0],
            ['quá hạn', r.statement_overdue - r.overdue >= 1000 ? r.statement_overdue : 0]])],
        ['lech', 'Sổ cái −\nbảng kê', (r) => tien(lech(r), (v) => (v > 0 ? '+' : '') + money(v))
            + chuThich(lon(lech(r)) && lech(r) * sau(r) < 0 ? [[sau(r) < 0 ? 'chưa trừ phần ghi ngày sau' : 'chưa kể phần ghi ngày sau', Math.abs(sau(r))]] : [])],
    ];
    const tong = {};
    c.rows.forEach((r) => Object.keys(r).forEach((k) => { if (k !== 'chain') tong[k] = (tong[k] || 0) + r[k]; }));
    const bu = [...c.rows, tong].some((r) => r.above - Math.max(lech(r) + sau(r), 0) >= 1000);   // có khách cao hơn, có khách thấp hơn bảng kê
    const thuc = (r) => lech(r) + Math.min(sau(r), 0);   // phần chênh vì phiếu trừ nợ ghi ngày sau thì đã ghi ngay ở cột cuối, khỏi kể lý do
    const cao = c.rows.some((r) => lon(r.above) || thuc(r) >= 1000), thap = bu || c.rows.some((r) => thuc(r) <= -1000);
    const warn = [];
    if (c.orphan_return_count) warn.push(`${fmtNum(c.orphan_return_count)} hoá đơn trả hàng của siêu thị (${fmtMoney(c.orphan_return_amount)}) chưa gắn hoá đơn gốc: sổ cái đã trừ, cột Theo bảng kê chưa trừ.`);
    if (lon(c.pending_review)) warn.push(`${fmtMoney(c.pending_review)} chuỗi báo đã trả còn chờ Kế toán xác nhận: cột Theo bảng kê chưa trừ, sổ cái trừ khi bút toán được duyệt.`);
    return `${warn.length ? `<div class="bc-alert">${warn.map(escapeHtml).join('<br>')}</div>` : ''}
        ${dataTable({ rows: c.rows, sortKey: 'receivable', cls: 'bc-cn-bang', emptyMessage: 'Siêu thị không còn nợ',
        columns: [{ key: 'chain', label: 'Chuỗi', align: 'left', chieuDau: 'asc' },
            ...cot.map(([key, label, render]) => ({ key, label, render, sortValue: key === 'lech' ? lech : undefined }))],
        totalRow: { chain: 'Tổng', ...Object.fromEntries(cot.map(([key, , render]) => [key, c.rows.length ? render(tong) : ''])) } })}
        <div class="bc-cn-ghi">Phải thu là tổng số dư sổ cái của các khách đang nợ trong chuỗi. Theo bảng kê là số chuỗi còn nợ tính từ bảng kê thanh toán đã nạp, như mục
            Kênh MT của app Kế toán, để đối chiếu.</div>
        ${cao ? `<div class="bc-cn-ghi"><b>Sổ cái cao hơn</b> có thể do chuỗi đã trả mà bút toán chưa duyệt, nợ cũ hoặc nợ đầu kỳ không có trong bảng kê, hoặc
            khách không ở nhóm ${escapeHtml(d.meta.mt.group)} nên bảng kê không có.</div>` : ''}
        ${thap ? `<div class="bc-cn-ghi"><b>Sổ cái thấp hơn</b> có thể do tiền đã ghi sổ mà bảng kê chưa nạp hoặc chưa khớp được hoá đơn, chiết khấu, phí chuỗi trừ,
            hàng trả lại chưa gắn hoá đơn hoặc thuộc hoá đơn đã trả đủ.</div>` : ''}
        ${bu ? `<div class="bc-cn-ghi">Khách cao hơn và khách thấp hơn bù nhau ở cột cuối, vd tiền chuỗi trả chung ghi cả vào một khách.</div>` : ''}
        ${cao || thap || c.rows.some((r) => lon(lech(r))) ? `<div class="bc-cn-ghi">${XEM_LECH}</div>` : ''}`;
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
        <div class="bc-section-title">Khách quá hạn nhiều nhất</div>
        <div class="bc-card"><div id="cn-top">${skeleton(200)}</div></div>
        <div class="bc-section-title">Siêu thị (MT) theo chuỗi</div>
        <div class="bc-card"><div id="cn-mt">${skeleton(160)}</div></div>
        <div class="bc-note bc-mt-3" id="cn-basis"></div>`;
    document.getElementById('cn-toi').addEventListener('click', () =>
        document.getElementById('cn-khach').scrollIntoView());
    try {
        const d = await api.call('bc.api.cn.get_receivables', { detail: 1 });
        if (!isCurrent()) return;
        fill('cn-sub', `Số liệu ngày ${escapeHtml(fmtDate(d.meta.as_of))} · tiền gồm VAT · ${escapeHtml(d.meta.company)}${
            d.mt ? ' · siêu thị còn tính theo bảng kê' : ''}`);
        fill('cn-kpis', kpisHtml(d));
        fill('cn-so-cai', soCaiHtml(d));
        fill('cn-aging', agingTable(d));
        fill('cn-top', topHtml(d));
        fill('cn-mt', mtHtml(d));
        fill('cn-basis', `ⓘ ${d.mt ? 'Ngoài siêu thị, nợ' : 'Nợ'} của từng khách là số dư sổ cái, như danh sách công nợ của Kế toán. Tiền khách trả được trừ
            vào hoá đơn cũ nhất trước; hạn = hạn trên hoá đơn, trống thì ngày hoá đơn + ${fmtNum(d.meta.due_days)} ngày. ${
            d.chains ? `Siêu thị (nhóm ${escapeHtml(d.meta.mt.group)}) thì hoá đơn nào còn nợ lấy theo bảng kê thanh toán đã nạp, hạn = ngày hoá đơn +
            số ngày Kế toán khai cho khách, chưa khai thì hạn trên hoá đơn nếu sau ngày hoá đơn. ` : ''}Phần nợ không
            gắn được hoá đơn (vd nợ đầu kỳ ghi bằng bút toán)${d.chains ? ' và hoá đơn siêu thị chưa có hạn' : ''} để ở cột "Chưa rõ hạn". Kênh theo nhóm khách hiện tại.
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
