// Bảng dữ liệu: cuộn ngang + cột đầu sticky, sort theo cột (bấm tiêu đề), phân
// trang 10 dòng, nút cuộn ngang ◀ ▶. Trả CHUỖI HTML (nhúng vào template bất kỳ);
// trạng thái giữ trong registry, sự kiện qua delegation cấp document (bind 1 lần).
// Lọc/tìm làm TRƯỚC khi đưa rows vào; đổi lọc → gọi dataTable() mới (về trang 1).
// Bảng có tên (nho) thì Quay lại, Làm mới, tải lại trang vẫn ở trang đang xem, sắp theo cột đang sắp.

import { escapeHtml, fmtNum } from '../lib/format.js';
import { daChon, nhoChon } from '../lib/nho-chon.js';
import { emptyState } from './empty-state.js';

const REG = new Map();
let seq = 0;

/**
 * @param {Array<{key,label,render?,sortable?,sortValue?,align?,cls?,trongCuoi?,chieuDau?}>} opts.columns  cls: lớp CSS thêm cho mọi ô của cột;
 *        trongCuoi: ô không có giá trị xếp cuối ở cả hai chiều (mặc định: coi như nhỏ nhất); chieuDau: chiều của lần bấm tiêu đề đầu tiên,
 *        mặc định 'desc'
 * @param {Array<object>} opts.rows
 * @param {number}   [opts.pageSize=10]
 * @param {string}   [opts.sortKey]   sort ban đầu
 * @param {'asc'|'desc'} [opts.sortDir='desc']
 * @param {object}   [opts.totalRow]  dòng tổng {key: HTML đã dựng sẵn} — tính trên FULL set, ghim cuối mỗi trang
 * @param {function} [opts.onRowClick] (row, sự kiện bấm) => void
 * @param {boolean}  [opts.scrollButtons=true]
 * @param {number}   [opts.page=0]    trang mở đầu (tính từ 0, sau khi sắp xếp) — quá số trang thì về trang cuối
 * @param {string}   [opts.cls]       lớp CSS thêm cho khung bảng
 * @param {function} [opts.onChange]  ({page, sortKey, sortDir}) => void: người xem vừa đổi cột sắp xếp hay sang trang
 * @param {Array}    [opts.nho]       [tên bảng, không trùng trong màn; ...bảng đang hiện gì: tháng, kênh, chữ lọc]: nhớ trang và cách sắp xếp theo mục
 *        lịch sử (lib/nho-chon.js). Dựng lại mà vẫn hiện đúng thứ đó thì như người xem để lại, hơn cả page, sortKey ở trên; hiện thứ khác thì bắt đầu mới
 */
export function dataTable(opts) {
    const { rows = [], emptyMessage = 'Không có dữ liệu' } = opts;
    const nho = opts.nho && daXem(opts.nho);
    if (!rows.length) return emptyState({ icon: '📭', title: emptyMessage });
    const id = 'dt' + (++seq);
    if (REG.size > 100) REG.delete(oldestGone() ?? REG.keys().next().value);
    REG.set(id, {
        columns: opts.columns, goc: opts.onChange ? rows.slice() : null, rows: rows.slice(), pageSize: opts.pageSize || 10, page: 0,
        sortKey: opts.sortKey || null, sortDir: opts.sortDir || 'desc',
        totalRow: opts.totalRow || null, onRowClick: opts.onRowClick || null,
        scrollButtons: opts.scrollButtons !== false, onChange: opts.onChange || null, nho,
    });
    const st = REG.get(id);
    applySort(st);
    // Sắp lại lần lượt các cột người xem đã bấm: dòng bằng nhau cũng đứng đúng thứ tự họ đang thấy (applySort).
    for (const [key, dir] of nho?.xep || []) {
        if (st.columns.some((c) => c.key === key)) { Object.assign(st, { sortKey: key, sortDir: dir }); applySort(st); }
    }
    st.page = Math.min(Math.max(0, Math.floor(Number(nho?.trang ?? opts.page) || 0)), Math.ceil(st.rows.length / st.pageSize) - 1);
    return `<div class="bc-table-wrap${opts.cls ? ` ${opts.cls}` : ''}" data-dt="${id}">${inner(id)}</div>`;
}

/** Bảng CŨ NHẤT đã rời trang. Registry chỉ giữ ~100 bảng; một màn vẽ lại bảng khác rất nhiều lần (gõ ô tìm, bấm từng ngày)
 *  không được làm bảng dựng từ đầu và vẫn còn trên màn mất trạng thái — mất là nút phân trang / tiêu đề sắp xếp bấm không
 *  ăn. Mọi bảng đều còn trên trang thì trả undefined (nơi gọi bỏ bảng cũ nhất như trước).
 *  Bảng vừa dựng nhưng CHƯA gắn vào trang (một màn dựng xong vài bảng rồi mới gắn) cũng tính là "đã rời trang"; nó nằm cuối
 *  sổ nên chỉ bị chọn khi hơn 100 bảng cũ hơn nó đều còn trên trang — hiện một màn nhiều nhất 9 bảng. */
function oldestGone() {
    for (const id of REG.keys()) if (!document.querySelector(`[data-dt="${id}"]`)) return id;
    return undefined;
}

function sortVal(col, row) {
    const v = col.sortValue ? col.sortValue(row) : row[col.key];
    return v === null || v === undefined ? -Infinity : v;
}

function applySort(st) {
    if (!st.sortKey) return;
    const col = st.columns.find((c) => c.key === st.sortKey);
    if (!col) return;
    const dir = st.sortDir === 'asc' ? 1 : -1;
    // Các dòng bằng nhau giữ thứ tự đang hiện, tức theo cột vừa sắp trước đó. Màn nghe onChange thì dựng lại bảng từ {page, sortKey, sortDir}:
    // sắp từ thứ tự gốc để bảng dựng lại giống hệt bảng người xem vừa rời.
    st.rows = (st.goc || st.rows).slice().sort((a, b) => {
        const x = sortVal(col, a), y = sortVal(col, b);
        if (col.trongCuoi && (x === -Infinity) !== (y === -Infinity)) return x === -Infinity ? 1 : -1;
        if (typeof x === 'string' || typeof y === 'string') return String(x).localeCompare(String(y), 'vi') * dir;
        return (x - y) * dir;
    });
}

const lop = (c) => `${c.align === 'left' ? 'bc-left' : ''}${c.cls ? ` ${c.cls}` : ''}`;

function cell(col, row) {
    return col.render ? col.render(row) : escapeHtml(row[col.key] ?? '');
}

function inner(id) {
    const st = REG.get(id);
    const total = st.rows.length;
    const pages = Math.max(1, Math.ceil(total / st.pageSize));
    const start = st.page * st.pageSize;
    const slice = st.rows.slice(start, start + st.pageSize);
    const head = st.columns.map((c) => {
        const sortable = c.sortable !== false;
        const sorted = st.sortKey === c.key;
        const ico = sorted ? (st.sortDir === 'asc' ? '▲' : '▼') : (sortable ? '↕' : '');
        return `<th class="${lop(c)} ${sortable ? 'bc-sortable' : ''} ${sorted ? 'bc-sorted' : ''}"
            ${sortable ? `data-dt-sort="${id}" data-key="${escapeHtml(c.key)}"` : ''}>${escapeHtml(c.label)}${ico ? `<span class="bc-sort-ico">${ico}</span>` : ''}</th>`;
    }).join('');
    const body = slice.map((r, i) => `<tr class="${st.onRowClick ? 'bc-clickable' : ''}" data-dt-row="${id}" data-i="${start + i}">
        ${st.columns.map((c) => `<td class="${lop(c)}">${cell(c, r)}</td>`).join('')}</tr>`).join('');
    const totalRow = st.totalRow ? `<tr class="bc-row-total">${st.columns.map((c) =>
        `<td class="${lop(c)}">${st.totalRow[c.key] ?? ''}</td>`).join('')}</tr>` : '';
    const scroll = st.scrollButtons ? `<div class="bc-scroll-btns">
        <button type="button" class="bc-btn bc-btn-sm" data-dt-scroll="${id}" data-dir="-1" aria-label="Cuộn trái">◀</button>
        <button type="button" class="bc-btn bc-btn-sm" data-dt-scroll="${id}" data-dir="1" aria-label="Cuộn phải">▶</button></div>` : '';
    const pager = pages > 1 ? `<div class="bc-pager">
        <button type="button" class="bc-pager-btn" data-dt-page="${id}" data-dir="-1" ${st.page <= 0 ? 'disabled' : ''}>‹ Trước</button>
        <span class="bc-pager-info">Trang ${fmtNum(st.page + 1)}/${fmtNum(pages)} · ${fmtNum(total)} dòng</span>
        <button type="button" class="bc-pager-btn" data-dt-page="${id}" data-dir="1" ${st.page >= pages - 1 ? 'disabled' : ''}>Sau ›</button></div>` : '';
    return `${scroll ? `<div class="bc-flex bc-justify-between bc-items-center" style="margin-bottom:6px">
            <span class="bc-muted bc-text-sm">${fmtNum(total)} dòng</span>${scroll}</div>` : ''}
        <div class="bc-table-scroll"><table class="bc-table"><thead><tr>${head}</tr></thead>
        <tbody>${body}${totalRow}</tbody></table></div>${pager}`;
}

function redraw(id, keepScroll = true) {
    const el = document.querySelector(`[data-dt="${id}"]`);
    if (!el) { REG.delete(id); return; }
    const left = el.querySelector('.bc-table-scroll')?.scrollLeft || 0;
    el.innerHTML = inner(id);
    if (keepScroll) { const sc = el.querySelector('.bc-table-scroll'); if (sc) sc.scrollLeft = left; }
}

/** Bảng này lần trước để ở trang nào, sắp ra sao: {khoa, theo: đang hiện gì, trang: chưa đổi gì thì null, xep: các cột đã bấm [cột, chiều], bấm sau cùng nằm
 *  cuối}. Nay hiện thứ khác thì quên lần trước. */
function daXem([ten, ...gi]) {
    const khoa = `bang:${ten}`, theo = JSON.stringify(gi), cu = daChon(khoa);
    if (cu?.[0] === theo) return { khoa, theo, trang: cu[1], xep: cu[2] };
    nhoChon(khoa, undefined);
    return { khoa, theo, trang: null, xep: [] };
}

function baoDoi(st) {
    if (st.nho) nhoChon(st.nho.khoa, [st.nho.theo, st.page, st.nho.xep]);
    st.onChange?.({ page: st.page, sortKey: st.sortKey, sortDir: st.sortDir });
}

/** Vừa kéo chuột bôi đen chữ trong dòng này (để chép một con số): không phải bấm mở dòng. Bấm hay Enter ở nút trong dòng thì vẫn là mở. */
function dangBoiDen(tr) {
    const s = window.getSelection();
    return !!s && !s.isCollapsed && tr.contains(s.anchorNode);
}

document.addEventListener('click', (e) => {
    const sortTh = e.target.closest('[data-dt-sort]');
    if (sortTh) {
        const st = REG.get(sortTh.dataset.dtSort);
        if (!st) return;
        const key = sortTh.dataset.key;
        st.sortDir = st.sortKey === key ? (st.sortDir === 'desc' ? 'asc' : 'desc') : st.columns.find((c) => c.key === key).chieuDau || 'desc';
        st.sortKey = key;
        st.page = 0;
        if (st.nho) st.nho.xep = [...st.nho.xep.filter(([k]) => k !== key), [key, st.sortDir]];
        applySort(st);
        redraw(sortTh.dataset.dtSort);
        baoDoi(st);
        return;
    }
    const pg = e.target.closest('[data-dt-page]');
    if (pg) {
        const st = REG.get(pg.dataset.dtPage);
        if (!st) return;
        const pages = Math.max(1, Math.ceil(st.rows.length / st.pageSize));
        const truoc = pg.parentElement.getBoundingClientRect().top;
        st.page = Math.min(Math.max(0, st.page + Number(pg.dataset.dir)), pages - 1);
        redraw(pg.dataset.dtPage, false);
        const nut = document.querySelector(`[data-dt="${pg.dataset.dtPage}"] .bc-pager`);
        // Bảng dài ra hay ngắn lại thì hai nút vẫn nằm dưới ngón tay (bấm liền lần nữa không trúng một dòng), và bàn phím bấm tiếp được.
        // Bảng trong hộp thoại: cuộn hộp, trang phía sau đứng yên. Màn tự lật trang bằng click() (Theo ngày: bấm một ngày trên lịch): chỉ đổi
        // trang, người xem không đứng ở nút này.
        if (nut && e.isTrusted) {
            (nut.closest('.bc-modal-content') || window).scrollBy(0, nut.getBoundingClientRect().top - truoc);
            (nut.querySelector(`[data-dir="${pg.dataset.dir}"]:enabled`) || nut.querySelector(':enabled')).focus({ preventScroll: true });
        }
        baoDoi(st);
        return;
    }
    const sc = e.target.closest('[data-dt-scroll]');
    if (sc) {
        const box = document.querySelector(`[data-dt="${sc.dataset.dtScroll}"] .bc-table-scroll`);
        if (box) box.scrollBy({ left: Number(sc.dataset.dir) * box.clientWidth * 0.7, behavior: 'smooth' });
        return;
    }
    const tr = e.target.closest('[data-dt-row]');
    if (tr && !e.target.closest('a') && (e.target.closest('button') || !dangBoiDen(tr))) {
        const st = REG.get(tr.dataset.dtRow);
        if (st?.onRowClick) st.onRowClick(st.rows[Number(tr.dataset.i)], e);
    }
});
