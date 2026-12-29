// #/phai-tra — Phải trả nhà cung cấp (sổ cái TK phải trả, hạn theo Purchase Invoice) + số dư quỹ
// tiền mặt / ngân hàng (như màn Quỹ của Kế toán). Một lượt gọi bc.api.cn.get_payables.
// Từng nhà cung cấp (danh sách, trang ?ncc=<mã>) ở components/cong-no-ct.js.

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtDate, fmtMoney, fmtMoneyFull, fmtNum } from '../lib/format.js';
import { statCard } from '../components/stat-card.js';
import { kpiGrid } from '../components/kpi-grid.js';
import { dataTable } from '../components/data-table.js';
import { skeleton, skeletonGrid } from '../components/skeleton.js';
import { errorState } from '../components/empty-state.js';
import { batLien, dsNcc, tenNcc, topNcc, trangNcc } from '../components/cong-no-ct.js';

const TYPE_LABEL = { Cash: 'Tiền mặt', Bank: 'Ngân hàng' };

function money(v) { return `<span title="${fmtMoneyFull(v)}">${fmtMoney(v)}</span>`; }

function kpisHtml(d) {
    const ap = d.ap, due = ap.due, cash = d.cash;
    return `<div class="bc-grid bc-grid-4">
        ${statCard({ label: 'Phải trả nhà cung cấp', icon: '🧾', value: money(ap.total),
            rows: [['Quá hạn', `<span class="${ap.overdue > 0 ? 'bc-txt-danger' : ''}">${fmtMoney(ap.overdue)}</span>`]] })}
        ${statCard({ label: `Đến hạn ${fmtNum(d.meta.due_ahead)} ngày tới`, icon: '📅', tone: 'warning', value: money(due.upcoming_total),
            rows: [['Số hoá đơn', fmtNum(due.upcoming_count)]] })}
        ${statCard({ label: 'Quá hạn chưa trả', icon: '⏰', tone: 'danger', value: money(due.overdue_total),
            rows: [['Số hoá đơn', fmtNum(due.overdue_count)]] })}
        ${statCard({ label: 'Quỹ tiền', icon: '🏦', tone: 'success', value: money(cash.total),
            rows: [['Tiền mặt', money(cash.cash)], ['Ngân hàng', money(cash.bank)]] })}
    </div>`;
}

function agingHtml(d) {
    const b = d.ap.buckets;
    return kpiGrid(d.meta.buckets.map((x) => ({ label: x.label, value: fmtMoney(b[x.key] || 0),
        cls: x.key !== 'current' && b[x.key] > 0 ? 'bc-txt-danger' : '' })), 5);
}

/** Người xem mở được mảng Phải thu không (quản trị thì luôn mở được, kể cả đang ẩn). */
const moPhaiThu = () => { const c = window.BC_CONTEXT || {}; return !!c.isSysManager || !(c.hiddenSections || []).includes('cong-no'); };
/** Menu có mục Dòng tiền không: mảng đang ẩn với người xem này, hay thẻ mở từ trước khi có màn đó, thì không dẫn sang. */
const moDongTien = () => !!document.querySelector('[data-route="/dong-tien"]');

export async function render({ container, query, isCurrent }) {
    if (query.ncc) return trangNcc({ container, ma: query.ncc, isCurrent });
    if (!history.state?.bcCn) window.scrollTo(0, 0);   // mở từ menu khi màn trước đang cuộn ở giữa; quay lại thì về chỗ cũ (ds.veCho)
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Phải trả & quỹ tiền</div>
                <div class="bc-view-banner-sub" id="pt-sub">Theo sổ cái như Kế toán · tiền gồm VAT</div>
                <button type="button" class="bc-btn bc-btn-sm bc-mt-2" id="pt-toi">Xem từng nhà cung cấp ↓</button></div>
            <span class="bc-view-banner-badge">🏦 Tài chính</span>
        </div>
        <div id="pt-kpis">${skeletonGrid(4, 120)}</div>
        <div class="bc-section-title">Tuổi nợ phải trả</div>
        <div id="pt-aging">${skeleton(70)}</div>
        <div class="bc-section-title">Công nợ từng nhà cung cấp</div>
        <div id="pt-ncc">${skeleton(320)}</div>
        <div class="bc-grid bc-grid-split bc-mt-3">
            <div class="bc-card"><div class="bc-card-head"><div class="bc-card-title">Nhà cung cấp phải trả nhiều nhất</div></div><div id="pt-top">${skeleton(200)}</div></div>
            <div class="bc-card"><div class="bc-card-head"><div class="bc-card-title">Sắp đến hạn trả</div><div class="bc-card-sub" id="pt-due-sub"></div></div><div id="pt-due">${skeleton(200)}</div></div>
        </div>
        <div class="bc-section-title">Số dư quỹ</div>
        <div class="bc-card"><div id="pt-cash">${skeleton(160)}</div>${moDongTien() ? '<a class="bc-tc-lien" id="pt-dong-tien" href="#/dong-tien">Tiền vào, tiền ra từng tài khoản ›</a>' : ''}</div>
        <div class="bc-note bc-mt-3">ⓘ Phải trả = số dư sổ cái các tài khoản phải trả nhà cung cấp; tuổi nợ theo hạn trên hoá đơn mua,
            khoản chi đã đối trừ vào hoá đơn nào thì trừ ở hoá đơn đó.
            Số dư quỹ theo sổ cái các tài khoản tiền mặt / ngân hàng (số tài khoản ngân hàng được che bớt).</div>`;
    document.getElementById('pt-toi').addEventListener('click', () =>
        document.getElementById('pt-ncc').scrollIntoView());
    try {
        const d = await api.call('bc.api.cn.get_payables', { detail: 1 });
        if (!isCurrent()) return;
        fill('pt-sub', `Số liệu ngày ${escapeHtml(fmtDate(d.meta.as_of))} · tiền gồm VAT · ${escapeHtml(d.meta.company)}`);
        fill('pt-kpis', kpisHtml(d));
        fill('pt-aging', agingHtml(d));
        fill('pt-top', dataTable({ rows: d.suppliers ? topNcc(d) : d.ap.top, sortKey: 'outstanding', emptyMessage: 'Không có công nợ phải trả',
            columns: [
                { key: 'supplier', label: 'Nhà cung cấp', align: 'left', render: d.suppliers ? tenNcc : undefined },
                { key: 'outstanding', label: 'Phải trả', render: (r) => money(r.outstanding) },
                { key: 'days_overdue', label: 'Quá hạn xa nhất', render: (r) => (r.days_overdue ? `<b class="bc-txt-danger">${fmtNum(r.days_overdue)} ngày</b>` : 'Trong hạn') },
            ] }));
        fill('pt-due-sub', `${fmtNum(d.meta.due_ahead)} ngày tới · ${fmtNum(d.ap.due.upcoming_count)} hoá đơn`);
        fill('pt-due', dataTable({ rows: d.ap.due.rows, sortKey: 'days_to_due', sortDir: 'asc', emptyMessage: 'Không có hoá đơn sắp đến hạn',
            columns: [
                { key: 'supplier', label: 'Nhà cung cấp', align: 'left' },
                { key: 'due_date', label: 'Hạn trả', render: (r) => escapeHtml(fmtDate(r.due_date)), sortValue: (r) => r.due_date },
                { key: 'days_to_due', label: 'Còn', render: (r) => (r.days_to_due ? `${fmtNum(r.days_to_due)} ngày` : '<b class="bc-txt-warning">Hôm nay</b>') },
                { key: 'amount', label: 'Số tiền', render: (r) => money(r.amount) },
            ] }));
        fill('pt-cash', dataTable({ rows: d.cash.rows, sortKey: 'balance', emptyMessage: 'Không có tài khoản tiền có số dư',
            totalRow: { account: '<b>Tổng</b>', balance: `<b>${money(d.cash.total)}</b>` },
            columns: [
                { key: 'account', label: 'Tài khoản', align: 'left' },
                { key: 'type', label: 'Loại', render: (r) => escapeHtml(TYPE_LABEL[r.type] || r.type || '') },
                { key: 'balance', label: 'Số dư', render: (r) => `<span class="${r.balance < 0 ? 'bc-txt-danger' : ''}">${money(r.balance)}</span>` },
            ] }));
        const ds = dsNcc(document.getElementById('pt-ncc'), d, query, moPhaiThu());
        if (ds) {
            batLien(document.getElementById('pt-top'), ds.mo);
            ds.veCho();
        }
    } catch (err) {
        if (!isCurrent()) return;
        fill('pt-kpis', errorState(err));
        ['pt-aging', 'pt-ncc', 'pt-top', 'pt-due', 'pt-cash'].forEach((id) => fill(id, ''));
    }
}
