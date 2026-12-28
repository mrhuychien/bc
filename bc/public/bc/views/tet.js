// #/tet — Phân tích Hàng Tết {năm}: 4 panel bảng (NPP tăng trưởng, NPP chi tiết,
// Siêu thị MT, Mã hàng). Mốc mùa + cách so cùng kỳ từ BC Settings (server trả meta). Mùa trước nằm ở hệ thống cũ (payload có
// meta.history, lib/so-cu.js): số ước tính có dấu ≈, tăng trưởng lấy cặp đủ tháng; khách cũ chưa khớp là dòng riêng.

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtDate, fmtNum, fmtPct, growthClass, growthText } from '../lib/format.js';
// Namespace (không import theo tên): tab mở trước deploy giữ format.js cũ chưa có export này.
import * as fmt from '../lib/format.js';
import * as cu from '../lib/so-cu.js';
import { dataTable } from '../components/data-table.js';
import { skeleton } from '../components/skeleton.js';
import { errorState } from '../components/empty-state.js';
import { hideBtn, bindHide } from '../components/hide-item.js';

const num = (k) => (r) => fmtNum(r[k]);
const growthBadge = (v) => `<span class="bc-badge ${v === null || v === undefined ? 'bc-badge-muted' : (v >= 0 ? 'bc-badge-success' : 'bc-badge-danger')}">${growthText(v)}</span>`;
const growthCell = (k) => (r) => `<span class="${growthClass(r[k])}">${growthText(r[k])}</span>`;
function retCell(v, uoc = false) {
    if (v === null || v === undefined) return '<span class="bc-muted">—</span>';
    if (uoc) return `<span class="bc-muted" title="Số ước tính">≈ ${fmtPct(v)}</span>`;   // như mọi số ước tính: không mang màu
    return `<span class="${v > 15 ? 'bc-txt-danger' : (v > 10 ? 'bc-txt-warning' : 'bc-txt-success')}">${fmtPct(v)}</span>`;
}
function planBadge(v) {
    if (v === null || v === undefined) return '<span class="bc-badge bc-badge-muted">—</span>';
    return `<span class="bc-badge ${v >= 100 ? 'bc-badge-success' : (v >= 70 ? 'bc-badge-warning' : 'bc-badge-danger')}">${fmtPct(v, 0)}</span>`;
}
const sum = (rows, k) => rows.reduce((a, r) => a + (Number(r[k]) || 0), 0);
const pctOf = (a, b) => (b ? Math.round(a / b * 1000) / 10 : null);
const pctSpan = (v) => `<span class="${growthClass(v)}">${growthText(v)}</span>`;

/** Hai bảng theo khách: cột nào là số ước tính, và cột tăng trưởng nào đúng để hiện.
 *  nay / truoc: {uoc, nhan: tiền tố nhãn cột, o: hàm vẽ ô, tong: số ở dòng tổng} cho các cột của mùa này / cùng kỳ mùa trước. */
function cotSoCu(res) {
    const cot = (ky) => (cu.laUoc(res.meta, ky)
        ? { uoc: true, nhan: '≈ ', o: (k) => (r) => `<span class="bc-muted">${cu.tienUoc(r[k])}</span>`, tong: (v) => cu.tienUoc(v) }
        : { uoc: false, nhan: '', o: num, tong: fmtNum });
    const khongSo = cu.khongSo(res.meta, 'this_year', 'last_year_out'), c = khongSo ? res.meta.closed : null;
    return { nay: cot('this_year'), truoc: cot('last_year_out'), khongSo, c, k: c ? 'growth_closed' : 'growth_pct',
        nhan: c ? `Tăng trưởng (${c.label})` : 'Tăng trưởng' };
}
/** Tên khách; khách của hệ thống cũ chưa khớp khách đang dùng thì ghi rõ (so tăng trưởng không có nghĩa). */
const tenKhach = (r, sau = '') => `${escapeHtml(r.customer)}${r.old_only ? '<div class="bc-muted cu-nho">Khách cũ, chưa khớp</div>' : sau}`;
function nhanTong(rows) {
    const cuRieng = rows.filter((r) => r.old_only).length;
    return `Tổng (${rows.length - cuRieng}${cuRieng ? ` +&nbsp;${cuRieng}&nbsp;chưa&nbsp;khớp` : ''})`;
}

function panel(id, title, sub) {
    return `<div class="bc-card"><div class="bc-card-head"><div><div class="bc-card-title">${title}</div>
        <div class="bc-card-sub" id="${id}-sub">${sub || ''}</div></div></div><div id="${id}">${skeleton(220)}</div></div>`;
}

function nppGrowthTable(res) {
    const rows = res.rows, s = cotSoCu(res);
    const ty = sum(rows, 'this_year'), ly = sum(rows, 'last_year');
    const [a, b] = s.c ? [sum(rows, 'ty_closed'), sum(rows, 'ly_closed')] : [ty, ly];   // hai vế của tăng trưởng dòng tổng
    return dataTable({
        rows, nho: ['tang'], sortKey: 'this_year', emptyMessage: 'Chưa có NPP mua Hàng Tết',
        columns: [
            { key: 'customer', label: 'NPP', align: 'left', render: (r) => tenKhach(r) },
            { key: 'this_year', label: `${s.nay.nhan}Năm nay`, render: s.nay.o('this_year') },
            { key: 'last_year', label: `${s.truoc.nhan}Năm trước (cùng kỳ)`, render: s.truoc.o('last_year') },
            { key: s.k, label: s.nhan, render: growthCell(s.k) },
        ],
        totalRow: { customer: nhanTong(rows), this_year: s.nay.tong(ty), last_year: s.truoc.tong(ly),
            [s.k]: pctSpan(s.khongSo && !s.c ? null : pctOf(a - b, b)) },
    });
}

function detailTable(res, who, targetPct) {
    const rows = res.rows, s = cotSoCu(res);
    const tin = sum(rows, 'total_in'), tret = sum(rows, 'total_return');
    // Tăng trưởng của cặp đủ tháng thì ghi rõ tính đến đâu, vì các số cùng dòng là của kỳ khác. Nằm ở dòng riêng dưới tên khách: cột đầu
    // hẹp và cắt chữ thừa, để cùng dòng với tên dài thì đúng phần này bị cắt mất.
    const cua = (v) => (s.c && v !== null ? ` <div>${growthBadge(v)} <span class="bc-muted cu-nho">${escapeHtml(s.c.label)}</span></div>`
        : ` ${growthBadge(v)}`);
    return dataTable({
        rows, nho: [who], sortKey: 'this_year', emptyMessage: `Chưa có ${who} mua Hàng Tết`,
        columns: [
            { key: 'customer', label: who, align: 'left', render: (r) => tenKhach(r, cua(r[s.k])), sortValue: (r) => r.customer },
            { key: 'last_year', label: 'Năm trước', render: num('last_year') },
            { key: 'last_year_target', label: `NT + ${fmtNum(targetPct)}%`, render: num('last_year_target') },
            { key: 'last_year_out', label: `${s.truoc.nhan}NT đi (cùng kỳ)`, render: s.truoc.o('last_year_out') },
            { key: 'this_year', label: `${s.nay.nhan}Năm nay`, render: s.nay.o('this_year') },
            { key: 'total_in', label: `${s.nay.nhan}Tổng nhập`, render: s.nay.o('total_in') },
            { key: 'total_return', label: `${s.nay.nhan}Tổng về`, render: s.nay.o('total_return') },
            { key: 'return_pct', label: `${s.nay.nhan}% Về`, render: (r) => retCell(r.return_pct, s.nay.uoc) },
            { key: s.k, label: s.nhan, render: growthCell(s.k) },
        ],
        totalRow: { customer: nhanTong(rows), last_year: fmtNum(sum(rows, 'last_year')),
            last_year_target: fmtNum(sum(rows, 'last_year_target')), last_year_out: s.truoc.tong(sum(rows, 'last_year_out')),
            this_year: s.nay.tong(sum(rows, 'this_year')), total_in: s.nay.tong(tin), total_return: s.nay.tong(tret),
            return_pct: retCell(pctOf(tret, tin), s.nay.uoc) },
    });
}

function itemsTable(res) {
    const rows = res.rows, coTruoc = (res.meta?.history?.ly_boxes_all ?? null) !== null;   // mùa trước có ở số cũ
    const out = sum(rows, 'boxes_out'), back = sum(rows, 'boxes_back');
    const mtOut = sum(rows, 'mt_out'), mtBack = sum(rows, 'mt_back');
    const nppOut = sum(rows, 'npp_out'), nppBack = sum(rows, 'npp_back');
    const plan = sum(rows, 'plan'), net = sum(rows, 'net_boxes');
    return dataTable({
        rows, nho: ['ma'], sortKey: 'value', emptyMessage: 'Chưa có mã Hàng Tết phát sinh',
        columns: [
            { key: 'short_name', label: 'Mã hàng', align: 'left',
                render: (r) => `<div class="bc-flex bc-items-center bc-gap-2">${hideBtn(r.item_code, r.item_name)}<div><b>${escapeHtml(r.short_name)}</b><div class="bc-muted" style="font-size:.68rem">${escapeHtml(r.item_code)}</div></div></div>` },
            { key: 'value', label: 'Giá trị', render: num('value') },
            { key: 'plan', label: 'Kế hoạch', render: num('plan') },
            { key: 'plan_pct', label: '% KH', render: (r) => planBadge(r.plan_pct) },
            { key: 'net_boxes', label: 'Thực (hộp)', render: num('net_boxes') },
            ...(coTruoc ? [{ key: 'ly_net_boxes', label: 'Cả mùa trước (hộp)', render: (r) => (r.ly_net_boxes === null ? '<span class="bc-muted">—</span>' : fmtNum(r.ly_net_boxes)) }] : []),
            { key: 'boxes_out', label: 'Hộp đi', render: num('boxes_out') },
            { key: 'cartons_out', label: 'Thùng đi', render: (r) => fmtNum(r.cartons_out) },
            { key: 'boxes_back', label: 'Hộp về', render: num('boxes_back') },
            { key: 'return_pct', label: '% Về', render: (r) => retCell(r.return_pct) },
            { key: 'mt', label: 'MT', render: num('mt') },
            { key: 'gt', label: 'GT', render: num('gt') },
            { key: 'mt_out', label: 'MT đi', render: num('mt_out') },
            { key: 'mt_back', label: 'MT về', render: num('mt_back') },
            { key: 'mt_return_pct', label: '% MT về', render: (r) => retCell(r.mt_return_pct) },
            { key: 'npp_out', label: 'NPP đi', render: num('npp_out') },
            { key: 'npp_back', label: 'NPP về', render: num('npp_back') },
            { key: 'npp_return_pct', label: '% NPP về', render: (r) => retCell(r.npp_return_pct) },
        ],
        totalRow: { short_name: `Tổng (${rows.length})`, value: fmtNum(sum(rows, 'value')), plan: fmtNum(plan),
            plan_pct: planBadge(pctOf(net, plan)), net_boxes: fmtNum(net), ly_net_boxes: fmtNum(sum(rows, 'ly_net_boxes')), boxes_out: fmtNum(out),
            cartons_out: fmtNum(sum(rows, 'cartons_out')), boxes_back: fmtNum(back), return_pct: retCell(pctOf(back, out)),
            mt: fmtNum(sum(rows, 'mt')), gt: fmtNum(sum(rows, 'gt')), mt_out: fmtNum(mtOut), mt_back: fmtNum(mtBack),
            mt_return_pct: retCell(pctOf(mtBack, mtOut)), npp_out: fmtNum(nppOut), npp_back: fmtNum(nppBack),
            npp_return_pct: retCell(pctOf(nppBack, nppOut)) },
    });
}

/** Kỳ `ky` có lấy trọn phần trước Tết của tháng có mùng 1 Tết ở hệ thống cũ không (quy ước "conv" của bc/api/_ls.py). */
const tetCu = (meta, ky) => cu.cuaSo(meta, ky).q === 'conv';

/** Dưới bảng mã hàng, khi có số cũ: cột "Cả mùa trước" gồm gì, thiếu tháng nào, và mùa này có nằm ở hệ thống cũ không. */
function maHangNote({ meta, rows }) {
    const h = meta?.history;
    if (!h) return '';
    const thieu = cu.chuThieu(meta, 'last_year');
    const cau = [(h.ly_boxes_all ?? null) === null ? '' : `Cả mùa trước bán ${fmtNum(h.ly_boxes_all)} hộp Hàng Tết${
        thieu ? ` (thiếu số tháng ${thieu})` : ''}, gồm cả mã không bán mùa này và mã cũ chưa khớp mã đang dùng, không tính mã đang ẩn khỏi báo cáo.${
        rows.length ? ' Dấu — : mã chưa bán mùa trước, hoặc chưa khớp với mã cũ nào.' : ''}`,
    (h.ly_boxes_all ?? null) !== null && tetCu(meta, 'last_year') ? `Hệ thống cũ chỉ ghi số hộp đã trừ hàng trả, nên số hộp mùa
        trước trừ cả phần trả sau Tết trong tháng có Tết.` : '',
    cu.cuaSo(meta, 'this_year').used ? `Bảng này chỉ tính hoá đơn trên ERPNext; phần của mùa này ở hệ thống cũ xem tại ${
        cu.linkLichSu('hang', 'Lịch sử bán hàng › Sản phẩm')}.` : ''].filter(Boolean).join(' ');
    return cau && `<div class="bc-note">${cau}</div>`;
}

/** Dưới tiêu đề màn, khi mùa trước (và có thể cả mùa này) nằm ở hệ thống cũ. meta: của một bảng theo khách. */
function soCuHtml(meta) {
    if (!meta?.history) return '';
    const nguon = cu.cauNguon(meta, [['this_year', `Mùa này (Tết ${meta.tet_year})`, meta.asof],
        ['last_year', `Mùa trước (Tết ${meta.tet_year - 1})`, meta.ly_season_end]]);
    // "Cả mùa" và "Tiền": câu ước tính ngay sau nói về kỳ dừng giữa mùa, còn số hộp thì theo luật khác (maHangNote).
    return `<div class="bc-alert">${[nguon,
        tetCu(meta, 'this_year') || tetCu(meta, 'last_year')
            ? 'Tiền cả mùa: tháng có Tết của hệ thống cũ được tính đủ số bán đến mùng 1, không tính hàng trả về sau Tết.' : '',
        cu.cauUoc(meta, ['this_year', 'last_year_out'], ['last_year']),
        cu.laUoc(meta, 'this_year', 'last_year_out') ? 'Với từng khách, số ước tính có thể lệch nhiều.' : ''].filter(Boolean).join(' ')}</div>`;
}

function seasonLine(m) {
    return `Mùa ${fmtDate(m.season_start)} → ${fmtDate(m.asof)} · so cùng kỳ: ${escapeHtml(m.compare_label)} (đến ${fmtDate(m.ly_asof)})`;
}

export async function render({ container, isCurrent }) {
    const ctx = window.BC_CONTEXT || {};
    const t = ctx.tet;
    const title = t ? (t.betweenSeasons ? `Kết quả Tết ${t.year}` : `Phân tích Hàng Tết ${t.year}`) : 'Phân tích Hàng Tết';
    const targetPct = ctx.targetPct ?? 20;
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">${escapeHtml(title)}</div>
                <div class="bc-view-banner-sub">${t ? `Mùng 1 Tết ${fmtDate(t.date)} · so cùng kỳ: ${escapeHtml(t.compareLabel)}` : escapeHtml(ctx.tetError || '')}</div></div>
            <span class="bc-view-banner-badge">🧧 ${escapeHtml(ctx.groups?.tet || 'Hàng Tết')}</span>
        </div>
        ${t?.betweenSeasons ? `<div class="bc-alert">Đang giữa hai mùa — số liệu đã khoá tại mùng 1 Tết ${fmtDate(t.date)}. Mùa Tết ${t.year + 1} bắt đầu tính từ 01/${String(t.seasonStart).slice(5, 7)}/${t.year}.</div>` : ''}
        <div id="tet-so-cu"></div>
        ${panel('tet-growth', 'NPP tăng trưởng')}
        ${panel('tet-npp', 'NPP chi tiết Hàng Tết', `Cột NT + ${fmtNum(targetPct)}% = mục tiêu trong BC Settings`)}
        ${panel('tet-mt', 'Siêu thị (MT)')}
        ${panel('tet-items', 'Mã hàng Tết')}
        ${fmt.salesBasisNote ? fmt.salesBasisNote() : ''}`;

    const block = (promise, id, toHtml) => promise.then((res) => {
        if (!isCurrent()) return;
        fill(id, toHtml(res));
        if (res.meta?.history?.ref?.last_year_out) fill('tet-so-cu', soCuHtml(res.meta));   // ba bảng theo khách cùng mốc, cùng mùa
        const sub = document.getElementById(`${id}-sub`);
        if (sub && res.meta && !sub.textContent) sub.innerHTML = seasonLine(res.meta);
        else if (sub && res.meta) sub.innerHTML = `${seasonLine(res.meta)}<br>${sub.innerHTML}`;
    }).catch((err) => { if (isCurrent()) fill(id, errorState(err)); });

    // Admin ẩn 1 mã ở bảng Mã hàng → tải lại bảng (server đã xoá cache).
    const maHang = (r) => itemsTable(r) + maHangNote(r) + (r.meta && !r.meta.plan_column
        ? '<div class="bc-note">Chưa tìm thấy cột kế hoạch trên Item — cột Kế hoạch/% KH để trống.</div>' : '');
    bindHide(document.getElementById('tet-items'), () => api.tet.items()
        .then((r) => fill('tet-items', maHang(r))).catch((err) => fill('tet-items', errorState(err))));
    await Promise.all([
        block(api.tet.nppGrowth(), 'tet-growth', nppGrowthTable),
        block(api.tet.nppDetail(), 'tet-npp', (r) => detailTable(r, 'NPP', r.meta?.target_pct ?? targetPct)),
        block(api.tet.mtDetail(), 'tet-mt', (r) => detailTable(r, 'Siêu thị', r.meta?.target_pct ?? targetPct)),
        block(api.tet.items(), 'tet-items', maHang),
    ]);
}
