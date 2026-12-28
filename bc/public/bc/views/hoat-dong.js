// #/hoat-dong — Hoạt động nhân viên trên ERPNext theo ngày: ai đang trực tuyến, ai làm gì, lúc nào.
// Số liệu: bc.api.hoat_dong.get_day (một ngày, hôm nay → 89 ngày trước; máy chủ cache ~30 giây cho hôm nay, ~10 phút cho
// ngày đã qua). "Hôm nay", nút ▶, ngày nhỏ nhất và "x phút trước" theo giờ MÁY CHỦ (meta.server_now / meta.date /
// meta.min_date) — không theo đồng hồ trình duyệt. Xem hôm nay: tự làm mới mỗi 60 giây khi trang đang hiển thị (tab ẩn
// hay đang xem ngày đã qua: không gọi lại API).
// Riêng tư: payload không có email / id tài khoản (uid là mã băm ngắn); mọi chuỗi từ máy chủ qua escapeHtml. Quản trị
// (System Manager) có link mở chứng từ trên ERPNext. Chỉ dùng export đã có từ lâu của lib/ và components/ (tab cũ).

import { call } from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtDate, fmtNum } from '../lib/format.js';
import { loadChartLib, chartRegistry } from '../lib/chart.js';
import { dataTable } from '../components/data-table.js';
import { statCard } from '../components/stat-card.js';
import { skeleton, skeletonGrid } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { doiLoi, nutLoi, thuLai } from '../lib/loi.js';
import { showModal } from '../components/modal.js';
import { daChon, nhoChon } from '../lib/nho-chon.js';

const METHOD = 'bc.api.hoat_dong.get_day';
const REFRESH_SEC = 60;
const FEED_STEP = 50;          // dòng sự kiện: mỗi lần "Xem thêm" thêm 50 dòng
const TIMELINE_MAX = 300;      // dòng thời gian một người (khung chi tiết)
const NO_EMPLOYEE = 'Chưa gắn hồ sơ nhân viên';   // = hoat_dong.NO_EMPLOYEE: nhóm bộ phận của tài khoản không có hồ sơ
const DOW = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
const STATUS = { online: 'Trực tuyến', recent: 'Vừa rời', offline: 'Ngoại tuyến' };
const RANK = { online: 2, recent: 1, offline: 0 };
const ICON = { create: '🆕', edit: '✏️', submit: '✅', cancel: '⛔', amend: '🔁', delete: '🗑️', comment: '💬', attach: '📎',
    assign: '📌', assign_done: '☑️', workflow: '🔀', share: '🔗', login: '🔑', logout: '🚪', login_failed: '⚠️', view: '👁️' };
// Nhãn dự phòng khi payload thiếu meta.kinds (máy chủ luôn gửi — nhãn hiện trên màn lấy từ meta.kinds).
const KINDS = { create: 'Tạo', edit: 'Sửa', submit: 'Duyệt', cancel: 'Huỷ', amend: 'Sửa đổi (amend)', delete: 'Xoá',
    comment: 'Bình luận', attach: 'Đính kèm', assign: 'Giao việc', assign_done: 'Hoàn thành việc được giao',
    workflow: 'Chuyển bước duyệt', share: 'Chia sẻ', login: 'Đăng nhập', logout: 'Đăng xuất', login_failed: 'Đăng nhập sai',
    view: 'Xem trang' };
const COUNT_ORDER = ['create', 'edit', 'submit', 'cancel', 'amend', 'delete', 'comment', 'attach', 'assign', 'assign_done',
    'workflow', 'share', 'view', 'login', 'logout', 'login_failed'];
const SOURCES = { sessions: 'phiên đăng nhập (trạng thái trực tuyến)', versions: 'nhật ký sửa / duyệt / huỷ',
    creations: 'chứng từ tạo mới', deleted: 'chứng từ đã xoá', comments: 'bình luận / đính kèm / giao việc',
    auth: 'đăng nhập / đăng xuất', routes: 'trang đã xem', todo: 'việc được giao', employees: 'hồ sơ nhân viên (bộ phận, chức danh)' };

const charts = chartRegistry();
const state = { date: null, today: null, min: null, d: null, dept: '', q: '', feed: FEED_STEP };
let seq = 0;
let timer = null;
let lastSort = {};   // sắp xếp người xem chọn trên bảng nhân viên — giữ qua lọc bộ phận / tìm tên / tự làm mới
let left = REFRESH_SEC;

const isAdmin = () => !!window.BC_CONTEXT?.isSysManager;
const norm = (s) => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd').toLowerCase().trim();
const kindLabel = (k, kinds) => (kinds && kinds[k]) || KINDS[k] || 'Hoạt động';
const kindCls = (k) => (/^[a-z_]+$/.test(String(k || '')) ? k : 'khac');
const deptOf = (p) => p.department || NO_EMPLOYEE;
const statusOf = (p) => (STATUS[p.status] ? p.status : 'offline');

function stopTimer() { if (timer) clearInterval(timer); timer = null; }

// ─── Ngày (chuỗi ISO, tính theo lịch — không theo đồng hồ trình duyệt) ──────
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;
function validDay(s) {
    if (!DAY_RE.test(String(s || ''))) return null;
    const [y, m, d] = s.split('-').map(Number);
    const t = new Date(Date.UTC(y, m - 1, d));
    return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d ? s : null;
}
function shiftDay(iso, n) {
    const [y, m, d] = iso.split('-').map(Number);
    return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}
function dowOf(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    return DOW[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
}
const curDay = () => state.date || state.today;   // ngày đang xem / đang tải (null = hôm nay)

/** "x phút trước" so với giờ máy chủ lúc dựng số liệu (chỉ hôm nay). */
function agoText(meta, hm) {
    if (!meta?.is_today) return '';
    const toMin = (s) => { const m = /^(\d{2}):(\d{2})/.exec(String(s || '')); return m ? Number(m[1]) * 60 + Number(m[2]) : null; };
    const a = toMin(String(meta.server_now || '').slice(11, 16)), b = toMin(hm);
    if (a === null || b === null) return '';
    const m = Math.max(0, a - b);
    if (m < 1) return 'vừa xong';
    if (m < 60) return `${m} phút trước`;
    const h = Math.floor(m / 60), r = m % 60;
    return r ? `${h} giờ ${r} phút trước` : `${h} giờ trước`;
}

// ─── Mô tả một hoạt động ────────────────────────────────────────────────────
function docHtml(doctype, doc) {
    if (!doc) return '';
    const name = escapeHtml(doc);
    if (!isAdmin() || !doctype) return `<span class="bc-hd-doc">${name}</span>`;
    const slug = String(doctype).toLowerCase().replace(/ /g, '-');   // route ERPNext: "Sales Invoice" → sales-invoice
    return `<a class="bc-hd-doc" href="/app/${encodeURIComponent(slug)}/${encodeURIComponent(doc)}" target="_blank" rel="noopener">${name}</a>`;
}

/** "<b>Sửa</b> · Hoá đơn bán hàng ACC-… · Khách X" — HTML đã escape. Đăng nhập / đăng xuất: chỉ nhãn loại. */
function actHtml(x, kinds) {
    const kl = kindLabel(x.kind, kinds);
    const parts = [`<b>${escapeHtml(kl)}</b>`];
    const what = [x.label && x.label !== kl ? escapeHtml(x.label) : '', docHtml(x.doctype, x.doc)].filter(Boolean).join(' ');
    if (what) parts.push(what);
    const party = x.customer || x.supplier;
    if (party) parts.push(`<span class="bc-hd-party">${escapeHtml(party)}</span>`);
    return parts.join(' · ');
}

const dot = (p) => `<span class="bc-hd-dot bc-hd-${statusOf(p)}" title="${escapeHtml(STATUS[statusOf(p)])}"></span>`;
const nameMap = (d) => Object.fromEntries((d.people || []).map((p) => [p.uid, p]));
const personBtn = (p) => `<button type="button" class="bc-hd-pbtn" data-hd-uid="${escapeHtml(p.uid)}">${escapeHtml(p.employee_name)}</button>`;

// ─── Khung số ────────────────────────────────────────────────────────────────
function kpisHtml(d) {
    const s = d.summary, m = d.meta, n = fmtNum, out = [];
    if (m.is_today) out.push(statCard({ label: 'Đang trực tuyến', icon: '🟢', tone: 'success', value: n(s.online), rows: [['Vừa rời', n(s.recent)]] }));
    out.push(statCard({ label: 'Người làm việc', icon: '👥', value: n(s.active), rows: [['Tổng tài khoản', n(s.people_total)],
        ['Lượt đăng nhập', n(s.logins)]] }));
    out.push(statCard({ label: 'Thao tác', icon: '⚡', value: n(s.actions), rows: [['Sửa', n(s.edits)], ['Bình luận, giao việc', n(s.comments)]] }));
    out.push(statCard({ label: 'Tạo mới', icon: '🆕', value: n(s.creates), rows: [['Sửa đổi (amend)', n(s.amends)]] }));
    out.push(statCard({ label: 'Duyệt', icon: '✅', value: n(s.submits) }));
    out.push(statCard({ label: 'Huỷ / Xoá', icon: '⛔', tone: s.cancels + s.deletes ? 'warning' : '',
        value: `${n(s.cancels)} / ${n(s.deletes)}`, rows: [['Huỷ', n(s.cancels)], ['Xoá', n(s.deletes)]] }));
    // Số chính = mọi lượt đăng nhập sai; đỏ khi có tài khoản nhân viên gõ sai, vàng khi chỉ có tên lạ / người ngoài
    // (id gõ sai, tài khoản không phải nhân viên như Website User). Nhãn dòng phụ ngắn để vừa ô 2 cột trên điện thoại 390 px.
    const bad = (Number(s.failed_logins) || 0) + (Number(s.failed_unknown) || 0);
    out.push(statCard({ label: 'Đăng nhập sai', icon: '⚠️', tone: s.failed_logins ? 'danger' : (bad ? 'warning' : ''), value: n(bad),
        rows: [['Tài khoản nhân viên', n(s.failed_logins)], ['Tên lạ / người ngoài', n(s.failed_unknown)]] }));
    out.push(statCard({ label: 'Trang xem', icon: '👁️', value: n(s.views), rows: [['Ghi trễ tới', `${n(m.delay_minutes?.views ?? 15)} phút`]] }));
    return `<div class="bc-grid bc-hd-kpis" id="hd-kpis">${out.join('')}</div>`;
}

// ─── Bảng nhân viên ─────────────────────────────────────────────────────────
const MIX = ['create', 'edit', 'submit', 'cancel', 'delete'];   // tách trong ô "Thao tác"; phần còn lại gộp "khác"

/** "3 tạo · 8 sửa · 1 duyệt · 1 huỷ · 3 xoá · 7 khác" — chỉ loại có số; cộng lại = số thao tác. */
function mixText(p, kinds) {
    const c = p.counts || {};
    const parts = MIX.filter((k) => c[k]).map((k) => `${fmtNum(c[k])} ${kindLabel(k, kinds).toLocaleLowerCase('vi')}`);
    const rest = (Number(p.actions) || 0) - MIX.reduce((s, k) => s + (Number(c[k]) || 0), 0);
    if (rest > 0) parts.push(`${fmtNum(rest)} khác`);
    return parts.join(' · ');
}

/** Ô số có nhãn (nhãn chỉ hiện ở dạng thẻ trên điện thoại — CSS ::before từ data-l). */
const metric = (label, html) => `<span class="bc-hd-m" data-l="${escapeHtml(label)}">${html}</span>`;

function peopleColumns(d) {
    const today = d.meta.is_today, kinds = d.meta.kinds;
    const num = (v) => (v ? fmtNum(v) : '<span class="bc-muted">0</span>');
    const cnt = (k, label) => ({ key: `c_${k}`, label, sortValue: (p) => p.counts?.[k] || 0, render: (p) => metric(label, num(p.counts?.[k] || 0)) });
    const status = (p) => (today ? `<div class="bc-hd-st"><b>${escapeHtml(STATUS[statusOf(p)])}</b>${p.last_seen
        ? ` · thấy lúc ${escapeHtml(p.last_seen)}` : ''}</div>` : '');
    return [
        { key: 'employee_name', label: 'Nhân viên', sortValue: (p) => norm(p.employee_name),
            render: (p) => {
                const sub = [p.designation ? escapeHtml(p.designation) : '', p.enabled === false ? '<span class="bc-hd-off">tài khoản đã tắt</span>' : '']
                    .filter(Boolean).join(' · ');
                return `<div class="bc-hd-pcell">${today ? dot(p) : ''}${personBtn(p)}</div>${sub ? `<div class="bc-hd-desig">${sub}</div>` : ''}`;
            } },
        { key: 'department', label: 'Bộ phận', align: 'left', sortValue: (p) => norm(deptOf(p)),
            render: (p) => `<span class="bc-hd-wrap">${escapeHtml(deptOf(p))}</span>` },
        { key: 'status', label: today ? 'Trạng thái · đang làm' : 'Hoạt động cuối', align: 'left',
            sortValue: (p) => (today ? RANK[statusOf(p)] * 1e4 : 0) + (Number(String(p.last_seen || '').replace(':', '')) || 0),
            render: (p) => `<div class="bc-hd-cur">${status(p)}${p.current ? `<div class="bc-hd-act">${actHtml(p.current, kinds)} <span class="bc-muted">· ${escapeHtml(p.current.time)}</span></div>`
                : (today ? '' : '—')}</div>` },
        { key: 'first', label: 'Đầu – cuối', sortValue: (p) => p.first || '',
            render: (p) => metric('Đầu – cuối', p.first ? `${escapeHtml(p.first)} – ${escapeHtml(p.last || p.first)}` : '—') },
        { key: 'actions', label: 'Thao tác', render: (p) => {
            const mix = mixText(p, kinds);
            return `${metric('Thao tác', `<b>${fmtNum(p.actions)}</b>`)}${mix ? `<div class="bc-hd-mix">${escapeHtml(mix)}</div>` : ''}`;
        } },
        cnt('view', 'Trang xem'),
        { key: 'open_todos', label: 'Việc đang giao', render: (p) => metric('Việc đang giao', num(p.open_todos)) },
        { key: 'top', label: 'Chứng từ chính', align: 'left', sortable: false,
            render: (p) => ((p.top || []).length ? `<div class="bc-hd-top">${p.top.map((t) => `<div>${escapeHtml(t.label)} <b>${fmtNum(t.n)}</b></div>`).join('')}</div>`
                : '<span class="bc-hd-none">—</span>') },
    ];
}

function peopleRows(d) {
    const q = norm(state.q);
    return (d.people || []).filter((p) => (!state.dept || deptOf(p) === state.dept) && (!q || norm(p.employee_name).includes(q)));
}

/** Sắp xếp / trang đang mở của bảng (đọc từ bảng trên màn) — tự làm mới không đưa người xem về trang 1. */
function tableState(boxId) {
    const box = document.getElementById(boxId);
    const th = box?.querySelector('th.bc-sorted[data-key]');
    const pg = /Trang (\d+)\//.exec(box?.querySelector('.bc-pager-info')?.textContent || '');
    return { sortKey: th?.getAttribute('data-key') || undefined,
        sortDir: th ? (th.querySelector('.bc-sort-ico')?.textContent === '▲' ? 'asc' : 'desc') : undefined,
        page: pg ? Number(pg[1]) - 1 : 0 };
}

/** Sắp xếp (+ trang) đang dùng của bảng nhân viên; bảng đang trống (lọc không ra ai) thì nhớ sắp xếp lần trước. */
function peopleState(resetPage) {
    if (document.querySelector('#hd-people-table table')) {
        const t = tableState('hd-people-table');
        lastSort = { sortKey: t.sortKey, sortDir: t.sortDir };
        if (!resetPage) return { ...lastSort, page: t.page };
    }
    return { ...lastSort, page: 0 };
}

/** st = { sortKey, sortDir, page } (peopleState) — trống thì theo thứ tự máy chủ, trang 1. */
function renderPeople(st = {}) {
    const d = state.d;
    if (!d || !document.getElementById('hd-people-table')) return;
    const all = d.people || [];
    const rows = peopleRows(d);
    document.querySelectorAll('#hd-chips [data-hd-dept]').forEach((b) => {
        const on = b.getAttribute('data-hd-dept') === state.dept;
        b.classList.toggle('bc-active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    const online = rows.filter((p) => p.status === 'online').length;
    const acts = rows.reduce((s, p) => s + (Number(p.actions) || 0), 0);
    fill('hd-people-sum', `Hiện <b>${fmtNum(rows.length)}</b>/${fmtNum(all.length)} người${d.meta.is_today ? ` · ${fmtNum(online)} trực tuyến` : ''}
        · ${fmtNum(acts)} thao tác${state.dept ? ` · bộ phận <b>${escapeHtml(state.dept)}</b>` : ''}${state.q ? ' · đang lọc theo tên' : ''}`);
    const nho = (t) => nhoChon('nhan-vien', { ...t, ngay: d.meta.date });
    nho(st);
    fill('hd-people-table', dataTable({ rows, columns: peopleColumns(d), pageSize: 25, sortKey: st.sortKey, sortDir: st.sortDir, onChange: nho,
        page: st.page || 0, emptyMessage: all.length ? 'Không có nhân viên khớp bộ lọc' : 'Chưa có tài khoản nhân viên nào' }));
}

function chipsHtml(d) {
    const all = d.people || [];
    const chip = (key, label, n) => `<button type="button" class="bc-tab${state.dept === key ? ' bc-active' : ''}" data-hd-dept="${escapeHtml(key)}"
        aria-pressed="${state.dept === key ? 'true' : 'false'}">${escapeHtml(label)} <span class="bc-tab-count">${fmtNum(n)}</span></button>`;
    return chip('', 'Tất cả', all.length) + (d.by_department || []).map((x) => chip(x.department, x.department, x.people)).join('');
}

/** Bộ phận, chữ đang tìm, số dòng đã mở thêm: cất theo mục lịch sử, Quay lại hay Làm mới thì còn. */
function luuChon(them) {
    Object.assign(state, them);
    try { history.replaceState({ ...history.state, bcHd: { dept: state.dept, q: state.q, feed: state.feed } }, ''); } catch { /* Safari: quá 100 lần trong 30 giây */ }
}

function pickDept(dept, scroll) {
    luuChon({ dept: state.d && (dept === '' || (state.d.by_department || []).some((x) => x.department === dept)) ? dept : '' });
    renderPeople(peopleState(true));
    // Đợi một khung hình: trang còn đang tải thì bảng vừa vẽ lại làm trang được chỉnh chỗ một lần, trượt trước lúc đó là bị ngắt ngang.
    if (scroll) requestAnimationFrame(() => document.getElementById('hd-people')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
}

// ─── Bảng theo bộ phận / loại chứng từ ──────────────────────────────────────
function deptTable(d) {
    return dataTable({ rows: d.by_department || [], nho: ['bo-phan', d.meta.date], pageSize: 50, scrollButtons: false, emptyMessage: 'Chưa có dữ liệu bộ phận',
        onRowClick: (r) => pickDept(r.department, true),
        columns: [
            { key: 'department', label: 'Bộ phận', render: (r) => `<span class="bc-hd-dlink">${escapeHtml(r.department)}</span>` },
            { key: 'people', label: 'Người', render: (r) => fmtNum(r.people) },
            { key: 'active', label: 'Làm việc', render: (r) => fmtNum(r.active) },
            ...(d.meta.is_today ? [{ key: 'online', label: 'Trực tuyến', render: (r) => fmtNum(r.online) }] : []),
            { key: 'actions', label: 'Thao tác', render: (r) => `<b>${fmtNum(r.actions)}</b>` },
        ] });
}

function doctypeTable(d) {
    return dataTable({ rows: d.by_doctype || [], nho: ['chung-tu', d.meta.date], pageSize: 50, scrollButtons: false, emptyMessage: 'Chưa có thao tác trên chứng từ',
        columns: [
            { key: 'label', label: 'Loại chứng từ', render: (r) => escapeHtml(r.label) },
            { key: 'n', label: 'Thao tác', render: (r) => `<b>${fmtNum(r.n)}</b>` },
            { key: 'people', label: 'Người', render: (r) => fmtNum(r.people) },
        ] });
}

// ─── Dòng sự kiện ───────────────────────────────────────────────────────────
/** Một dòng sự kiện; names = null → dòng thời gian của MỘT người (không lặp lại tên). */
function evRow(e, names, kinds) {
    const p = names && names[e.uid];
    const who = !names ? '' : `<div class="bc-hd-ev-who">${p ? `${personBtn(p)}<span class="bc-hd-ev-dept"> · ${escapeHtml(deptOf(p))}</span>`
        : '<span>Tài khoản khác</span>'}</div>`;
    return `<li class="bc-hd-ev bc-hd-k-${kindCls(e.kind)}">
        <span class="bc-hd-ev-time" title="${escapeHtml(e.time)}">${escapeHtml(String(e.time || '').slice(0, 5))}</span>
        <span class="bc-hd-ev-ico" aria-hidden="true">${ICON[e.kind] || '•'}</span>
        <div class="bc-hd-ev-body">${who}
            <div class="bc-hd-ev-what">${actHtml(e, kinds)}${e.impersonated ? ' <span class="bc-badge bc-badge-warning bc-hd-imp">quản trị đăng nhập thay</span>' : ''}</div></div>
        <span class="bc-hd-ev-rep"${e.repeat > 1 ? ` title="Sửa liên tiếp ${fmtNum(e.repeat)} lần"` : ''}>${e.repeat > 1 ? `×${fmtNum(e.repeat)}` : ''}</span></li>`;
}

function paintFeed() {
    const d = state.d;
    if (!d) return;
    const evs = d.events || [];
    if (!evs.length) {
        fill('hd-feed-body', emptyState({ icon: '🗂️', title: d.meta.is_today ? 'Chưa có hoạt động nào hôm nay' : 'Ngày này không có hoạt động nào' }));
        return;
    }
    const names = nameMap(d);
    const shown = evs.slice(0, state.feed);
    const more = evs.length - shown.length;
    fill('hd-feed-body', `<ol class="bc-hd-feed" id="hd-feed-list">${shown.map((e) => evRow(e, names, d.meta.kinds)).join('')}</ol>
        <div class="bc-hd-feed-foot"><span class="bc-muted bc-text-sm">${fmtNum(shown.length)}/${fmtNum(evs.length)} sự kiện</span>${more > 0
            ? `<button type="button" class="bc-btn bc-btn-sm" id="hd-feed-more">Xem thêm (còn ${fmtNum(more)})</button>` : ''}</div>`);
}

// ─── Khung chi tiết một người ───────────────────────────────────────────────
function openPerson(uid) {
    const d = state.d;
    const p = d && (d.people || []).find((x) => x.uid === uid);
    if (!p) return;
    const m = d.meta, kinds = m.kinds;
    const evs = (d.events || []).filter((e) => e.uid === uid);
    const vws = (d.views || []).filter((v) => v.uid === uid).map((v) => ({ time: v.time, uid, kind: 'view', label: v.label,
        doctype: v.doctype, doc: null, customer: null, supplier: null, repeat: 1, impersonated: false }));
    const line = [...evs, ...vws].sort((a, b) => (a.time < b.time ? 1 : (a.time > b.time ? -1 : 0)));
    const st = statusOf(p);
    const facts = [
        m.is_today ? `${dot(p)}<b>${escapeHtml(STATUS[st])}</b>${p.last_seen ? ` · lần cuối thấy ${escapeHtml(p.last_seen)} (${escapeHtml(agoText(m, p.last_seen) || '—')})` : ''}` : '',
        p.first ? `Trong ngày: <b>${escapeHtml(p.first)} – ${escapeHtml(p.last || p.first)}</b>` : 'Không có hoạt động trong ngày',
        p.last_login ? `Đăng nhập gần nhất: ${escapeHtml(fmtDate(p.last_login))} ${escapeHtml(String(p.last_login).slice(11, 16))}` : '',
    ].filter(Boolean);
    const counts = COUNT_ORDER.filter((k) => p.counts?.[k]).map((k) => `<span class="bc-hd-count">${escapeHtml(kindLabel(k, kinds))} <b>${fmtNum(p.counts[k])}</b></span>`);
    const cut = (m.truncated_parts || []).some((x) => x === 'events' || x === 'views');
    const todos = p.todos || [];
    const body = `<div class="bc-hd-panel" data-hd-panel="${escapeHtml(uid)}">
        <div class="bc-hd-ph">${escapeHtml(deptOf(p))}${p.designation ? ` · ${escapeHtml(p.designation)}` : ''}${p.enabled === false ? ' · <span class="bc-badge bc-badge-muted">tài khoản đã tắt</span>' : ''}</div>
        <div class="bc-hd-facts">${facts.map((f) => `<div>${f}</div>`).join('')}</div>
        <div class="bc-hd-counts"><span class="bc-hd-count bc-hd-count-main">Thao tác <b>${fmtNum(p.actions)}</b></span>${counts.join('')}</div>
        <div class="bc-section-title">Dòng thời gian (${fmtNum(line.length)})</div>
        ${line.length ? `<ol class="bc-hd-feed bc-hd-tl">${line.slice(0, TIMELINE_MAX).map((e) => evRow(e, null, kinds)).join('')}</ol>` : '<div class="bc-muted bc-text-sm">Không có hoạt động trong ngày.</div>'}
        ${line.length > TIMELINE_MAX ? `<div class="bc-note">Chỉ hiện ${fmtNum(TIMELINE_MAX)} dòng mới nhất.</div>` : ''}
        ${cut ? '<div class="bc-note">Ngày này nhiều hoạt động — dòng thời gian chỉ gồm phần mới nhất máy chủ giữ lại.</div>' : ''}
        <div class="bc-section-title">Việc đang giao (${fmtNum(p.open_todos || 0)})</div>
        ${todos.length ? `<ul class="bc-hd-todos">${todos.map((t) => `<li><span>${escapeHtml(t.label)}${t.doc ? ` ${docHtml(t.doctype, t.doc)}` : ''}${(t.customer || t.supplier)
            ? ` · <span class="bc-hd-party">${escapeHtml(t.customer || t.supplier)}</span>` : ''}</span><span class="bc-muted">${t.date ? `hạn ${escapeHtml(fmtDate(t.date))}` : 'không hạn'}</span></li>`).join('')}</ul>
            ${(p.open_todos || 0) > todos.length ? `<div class="bc-note">và ${fmtNum(p.open_todos - todos.length)} việc khác.</div>` : ''}`
            : '<div class="bc-muted bc-text-sm">Không có việc đang mở.</div>'}
    </div>`;
    showModal({ title: p.employee_name, body });
}

// ─── Biểu đồ theo giờ ───────────────────────────────────────────────────────
async function drawChart(d, alive) {
    const hourly = d.hourly || [], people = d.hourly_people || [];
    if (!hourly.some((v) => v)) {
        fill('hd-chart-wrap', emptyState({ icon: '⏱️', title: 'Chưa có thao tác nào trong ngày' }));
        return;
    }
    const Chart = await loadChartLib();
    if (!alive()) return;
    const el = document.getElementById('hd-chart') || fill('hd-chart-wrap', '<canvas id="hd-chart"></canvas>').firstChild;   // lần trước chưa tải được thư viện
    const used = hourly.map((v, h) => (v || people[h] ? h : null)).filter((h) => h !== null);
    const from = Math.min(6, ...used), to = Math.max(20, ...used);
    const hours = Array.from({ length: to - from + 1 }, (_, i) => from + i);
    const nowH = d.meta.is_today ? Number(String(d.meta.time || '').slice(0, 2)) : -1;
    charts.destroy();
    charts.add(new Chart(el, {
        data: {
            labels: hours.map((h) => `${h}h`),
            datasets: [
                { type: 'bar', label: 'Thao tác', data: hours.map((h) => hourly[h] || 0), yAxisID: 'y', order: 2, borderRadius: 5,
                    backgroundColor: hours.map((h) => (h === nowH ? '#7c3aed' : 'rgba(124,58,237,.45)')) },
                { type: 'line', label: 'Số người có thao tác', data: hours.map((h) => people[h] || 0), yAxisID: 'y1', order: 1,
                    borderColor: '#f59e0b', backgroundColor: '#f59e0b', tension: .3, pointRadius: 2 },
            ],
        },
        options: {
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { position: 'bottom' },
                tooltip: { callbacks: { label: (c) => (c.dataset.yAxisID === 'y' ? `Thao tác: ${fmtNum(c.raw)}` : `Số người: ${fmtNum(c.raw)}`) } } },
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } },
                y1: { position: 'right', beginAtZero: true, grid: { display: false }, ticks: { precision: 0 } } },
        },
    }));
}

// ─── Ghi chú về số liệu ─────────────────────────────────────────────────────
function partText(part) {
    const p = String(part || '');
    if (p === 'events') return 'Dòng sự kiện chỉ giữ các hoạt động mới nhất của ngày (quá nhiều để hiện hết).';
    if (p === 'views') return 'Trang xem chỉ giữ các lượt mới nhất của ngày.';
    if (p === 'people') return 'Danh sách người bị rút gọn.';
    if (p.startsWith('creations:')) return `Chứng từ “${escapeHtml(p.slice(10))}” tạo mới quá nhiều — chỉ đếm phần mới nhất.`;
    if (SOURCES[p]) return `Nguồn ${escapeHtml(SOURCES[p])} quá lớn — chỉ đọc phần mới nhất, số có thể thấp hơn thực tế.`;
    return `Một phần số liệu bị cắt (${escapeHtml(p)}).`;
}

function notesHtml(d) {
    const m = d.meta;
    const off = Object.entries(m.sources || {}).filter(([, v]) => v === false).map(([k]) => SOURCES[k] || k);
    const warn = [];
    if (off.length) warn.push(`Không đọc được: ${off.map(escapeHtml).join('; ')} — số liên quan có thể thiếu.`);
    for (const part of m.truncated_parts || []) warn.push(partText(part));
    if (m.skipped_doctypes) {
        const names = (m.skipped_names || []).map(escapeHtml).join(', ');
        warn.push(`${fmtNum(m.skipped_doctypes)} loại chứng từ không đếm được phần tạo mới (bảng thiếu chỉ mục theo thời gian tạo hoặc đọc lỗi)${names ? `: ${names}${m.skipped_doctypes > (m.skipped_names || []).length ? '…' : ''}` : ''}.`);
    }
    // Loại chứng từ có duyệt đang dùng mà chưa bật "Theo dõi thay đổi": ERPNext không ghi lịch sử sửa / duyệt / huỷ của chúng.
    const un = (m.untracked || []).map((x) => x?.label).filter(Boolean);
    const gap = un.length ? `<div class="bc-note bc-hd-untracked" id="hd-untracked">Chưa thấy được sửa / duyệt / huỷ của
        <b>${un.map(escapeHtml).join(', ')}</b>: các loại chứng từ này chưa bật “Theo dõi thay đổi” nên ERPNext không ghi lại. Quản trị
        bật trong Tuỳ chỉnh biểu mẫu (Customize Form) → Theo dõi thay đổi (Track Changes); số chỉ tính từ lúc bật.</div>` : '';
    return `<div class="bc-card bc-hd-card" id="hd-notes"><div class="bc-card-head"><div class="bc-card-title">ⓘ Về số liệu</div></div>
        ${warn.length ? `<div class="bc-alert" id="hd-warn">${warn.map((w) => `<div>⚠️ ${w}</div>`).join('')}</div>` : ''}${gap}
        <ul class="bc-hd-notes" id="hd-notes-list">${(m.notes || []).map((t) => `<li>${escapeHtml(t)}</li>`).join('')}
            <li>Trực tuyến = có phiên làm việc, thao tác, trang xem hoặc đăng nhập trong ${fmtNum(m.online_minutes || 15)} phút qua; vừa rời = trong ${fmtNum(m.recent_minutes || 60)} phút.</li>
            <li>Nguồn: nhật ký sẵn có của ERPNext (phiên đăng nhập, lịch sử sửa / duyệt, bình luận, đăng nhập, trang đã xem, việc được giao) — chỉ đọc, không cài thêm theo dõi.</li></ul></div>`;
}

// ─── Thân màn ───────────────────────────────────────────────────────────────
function card(id, title, inner, sub = '') {
    return `<div class="bc-card bc-hd-card" id="${id}"><div class="bc-card-head"><div class="bc-card-title">${title}</div>${sub}</div>${inner}</div>`;
}

function renderBody(body, d, isCurrent, keep) {
    // Vẽ mới hẳn thì về thứ tự máy chủ; Quay lại, Làm mới thì như người xem để lại ở ngày đó. Tự làm mới: đọc trước khi thay thân màn.
    const cu = daChon('nhan-vien'), tbl = keep ? peopleState(false) : cu?.ngay === d.meta.date ? cu : {};
    if (!keep) lastSort = { sortKey: tbl.sortKey, sortDir: tbl.sortDir };
    const q0 = document.getElementById('hd-q');
    const typing = keep && q0 && document.activeElement === q0 ? [q0.selectionStart, q0.selectionEnd] : null;
    body.innerHTML = `${kpisHtml(d)}
        ${card('hd-hourly', `Thao tác theo giờ${d.meta.is_today ? ' hôm nay' : ''}`, `<div class="bc-chart-wrap" id="hd-chart-wrap"><canvas id="hd-chart"></canvas></div>
            <div class="bc-note">Cột = số thao tác trong giờ · đường = số người có thao tác trong giờ.</div>`)}
        <div class="bc-card bc-hd-card" id="hd-people">
            <div class="bc-card-head"><div class="bc-card-title">Nhân viên</div>
                <input class="bc-input bc-hd-search" id="hd-q" type="search" placeholder="Tìm tên (không cần dấu)…" aria-label="Tìm nhân viên"
                    autocomplete="off" value="${escapeHtml(state.q)}"></div>
            <div class="bc-hd-chips" id="hd-chips" role="group" aria-label="Lọc theo bộ phận">${chipsHtml(d)}</div>
            <div class="bc-hd-sum" id="hd-people-sum"></div>
            <div id="hd-people-table"></div>
            <div class="bc-note">Bấm một người để xem dòng thời gian trong ngày và việc đang được giao. Người làm việc = có ít nhất một thao tác.</div>
        </div>
        <div class="bc-grid bc-grid-even bc-hd-pair">
            ${card('hd-depts', 'Theo bộ phận', `<div id="hd-dept-table">${deptTable(d)}</div><div class="bc-note">Làm việc = số người có thao tác · bấm một bộ phận để lọc bảng nhân viên.</div>`)}
            ${card('hd-doctypes', 'Theo loại chứng từ', `<div id="hd-doctype-table">${doctypeTable(d)}</div>`)}
        </div>
        ${card('hd-feed', 'Dòng sự kiện', '<div id="hd-feed-body"></div>', '<span class="bc-card-sub">Mới nhất trước</span>')}
        ${notesHtml(d)}`;
    renderPeople(tbl);
    paintFeed();
    if (typing) {   // đang gõ ô tìm lúc tự làm mới: giữ tiêu điểm + con trỏ
        const q = document.getElementById('hd-q');
        q?.focus({ preventScroll: true });   // gõ xong đã cuộn xuống đọc bảng thì đừng kéo lên
        try { q?.setSelectionRange(typing[0], typing[1]); } catch { /* trình duyệt không cho đặt con trỏ */ }
    }
    const khung = document.getElementById('hd-chart-wrap');   // tự làm mới mà số không đổi thì khung này vẫn đứng đó
    const alive = () => khung.isConnected && isCurrent();
    // Biểu đồ lỗi (CDN chặn / mạng yếu) chỉ thay khung biểu đồ, không xoá số đã hiện.
    const veBieuDo = () => drawChart(d, alive).catch((e) => {
        if (alive()) thuLai(fill('hd-chart-wrap', errorState(e, 'Không tải được biểu đồ')), veBieuDo);
    });
    return veBieuDo();
}

function paintControls() {
    const day = curDay(), today = state.today, min = state.min;
    const set = (id, off) => { const b = document.getElementById(id); if (b) b.disabled = !!off; };
    const input = document.getElementById('hd-date');
    if (input) {
        input.disabled = false;
        if (today) input.max = today;
        if (min) input.min = min;
        if (day) input.value = day;
    }
    set('hd-prev', !day || !today || (min && day <= min));
    set('hd-next', !day || !today || day >= today);
    set('hd-today', !state.date);
    set('hd-refresh', false);
    const d = state.d;
    fill('hd-badge', d ? (d.meta.is_today ? `Hôm nay · ${escapeHtml(d.meta.time)}` : `${escapeHtml(dowOf(d.meta.date))}, ${escapeHtml(fmtDate(d.meta.date))}`) : '');
    fill('hd-stamp', d ? (d.meta.is_today
        ? `Cập nhật ${escapeHtml(d.meta.time)} (giờ máy chủ) · tự làm mới mỗi ${REFRESH_SEC} giây`
        : `Ngày đã qua · đọc lúc ${escapeHtml(d.meta.time)} hôm nay (${escapeHtml(fmtDate(today))})`) : '');
}

function syncUrl() {
    const day = state.date;   // ngày đang xem / đang tải; hôm nay → không ghi ?d= (mở lại link luôn là hôm nay)
    const want = `#/hoat-dong${day ? `?d=${day}` : ''}`;
    if (location.hash !== want) history.replaceState(history.state, '', want);
}

/** Bỏ các mốc thời điểm dựng (giờ, cache) để so hai lần đọc có khác nhau thật không. */
function sig(d) {
    const { meta, ...rest } = d;
    const { time, server_now: sn, cached, generated_at: ga, ...m } = meta || {};
    return JSON.stringify([m, rest]);
}

/** quiet = tự làm mới: giữ số đang hiện trong lúc chờ, lỗi thì chỉ báo ở dòng "Cập nhật". */
async function load(isCurrent, { refresh = false, quiet = false } = {}) {
    const body = document.getElementById('hd-body');
    if (!body) return;
    const my = ++seq;
    const alive = () => my === seq && isCurrent();
    left = REFRESH_SEC;
    syncUrl();
    const prev = state.d;
    if (!quiet) {
        fill('hd-stamp', 'Đang tải…');
        fill('hd-badge', '');
        charts.destroy();   // huỷ biểu đồ cũ TRƯỚC khi khung chờ thay canvas
        body.innerHTML = `${skeletonGrid(8, 96, 'bc-hd-kpis')}<div class="bc-mt-3">${skeleton(240, 1, 12)}${skeleton(320, 1, 0)}</div>`;
    }
    document.getElementById('hd-refresh')?.classList.add('bc-hd-busy');
    const args = state.date ? { date: state.date } : {};
    if (refresh) args.refresh = 1;
    let d;
    try {
        d = await call(METHOD, args);
        if (!alive()) return;   // đã đổi ngày / sang màn khác → bỏ phản hồi cũ
    } catch (err) {
        if (!alive()) return;
        document.getElementById('hd-refresh')?.classList.remove('bc-hd-busy');
        const { viec } = doiLoi(err);
        // Tự làm mới lỗi (mạng chập chờn): giữ số đang hiện. 403 = quản trị vừa ẩn mảng → không giữ số của mảng đã ẩn; hết phiên
        // thì chờ bao lâu cũng không có số mới → báo hẳn, kèm nút vào lại.
        if (quiet && prev && err?.status !== 403 && viec !== 'tai-trang') { fill('hd-stamp', `Chưa làm mới được, đang hiện số lúc ${escapeHtml(prev.meta.time)}. Sẽ thử lại sau.`); return; }
        state.d = null;
        charts.destroy();
        body.innerHTML = errorState(err, 'Không tải được hoạt động nhân viên');
        // Tab mở từ trước lần cập nhật giữ components/empty-state.js cũ: khối lỗi chưa kèm nút. Đang xem một ngày khác thì thêm lối về hôm nay
        // (hết phiên thì ngày nào cũng vậy).
        const nut = (body.querySelector('button') ? '' : nutLoi(viec)) + (state.date && viec !== 'tai-trang'
            ? '<button type="button" class="bc-btn bc-btn-primary bc-mt-2" id="hd-back-today">Về hôm nay</button>' : '');
        if (nut) body.insertAdjacentHTML('beforeend', `<div class="bc-hd-retry">${nut}</div>`);
        thuLai(body, () => load(isCurrent));
        paintControls();
        return;
    }
    document.getElementById('hd-refresh')?.classList.remove('bc-hd-busy');
    state.d = d;
    state.today = String(d.meta.server_now || '').slice(0, 10) || d.meta.date;
    state.min = d.meta.min_date || null;
    state.date = d.meta.is_today ? null : d.meta.date;
    if (state.dept && !(d.by_department || []).some((x) => x.department === state.dept)) state.dept = '';
    syncUrl();
    paintControls();
    if (quiet && prev && sig(prev) === sig(d)) return;   // số không đổi: không vẽ lại (giữ trang bảng, cuộn, biểu đồ)
    await renderBody(body, d, isCurrent, quiet);
}

function go(day, isCurrent) {
    const v = day ? validDay(day) : null;
    state.date = v && v !== state.today ? v : null;
    luuChon({ feed: FEED_STEP });
    paintControls();
    return load(isCurrent);
}

export async function render({ container, query, isCurrent = () => true }) {
    stopTimer();
    charts.destroy();
    const q = query || {};
    Object.assign(state, { date: validDay(q.d), today: null, min: null, d: null, dept: '', q: '', feed: FEED_STEP, ...history.state?.bcHd });
    lastSort = {};
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Hoạt động nhân viên</div>
                <div class="bc-view-banner-sub">Ai đang làm việc trên ERPNext, làm gì, lúc nào — theo nhật ký sẵn có của ERPNext</div></div>
            <span class="bc-view-banner-badge" id="hd-badge"></span>
        </div>
        <div class="bc-filter-bar bc-hd-datebar">
            <div class="bc-hd-daynav">
                <button type="button" class="bc-btn bc-btn-sm" id="hd-prev" aria-label="Ngày trước" title="Ngày trước" disabled>◀</button>
                <input class="bc-input bc-hd-date" id="hd-date" type="date" aria-label="Chọn ngày" disabled>
                <button type="button" class="bc-btn bc-btn-sm" id="hd-next" aria-label="Ngày sau" title="Ngày sau" disabled>▶</button>
                <button type="button" class="bc-btn bc-btn-sm" id="hd-today" disabled>Hôm nay</button>
                <button type="button" class="bc-btn bc-btn-sm" id="hd-refresh" aria-label="Làm mới" title="Làm mới (đọc lại từ ERPNext)">↻</button>
            </div>
            <div class="bc-hd-stamp" id="hd-stamp"></div>
        </div>
        <div id="hd-body"></div>`;
    document.getElementById('hd-prev').addEventListener('click', () => { const d = curDay(); if (d) go(shiftDay(d, -1), isCurrent); });
    document.getElementById('hd-next').addEventListener('click', () => { const d = curDay(); if (d) go(shiftDay(d, 1), isCurrent); });
    document.getElementById('hd-today').addEventListener('click', () => go(null, isCurrent));
    document.getElementById('hd-refresh').addEventListener('click', () => load(isCurrent, { refresh: true }));
    document.getElementById('hd-date').addEventListener('change', (e) => { const v = validDay(e.target.value); if (v) go(v, isCurrent); });
    const body = document.getElementById('hd-body');
    body.addEventListener('click', (e) => {
        const chip = e.target.closest('[data-hd-dept]');
        if (chip) { pickDept(chip.getAttribute('data-hd-dept'), false); return; }
        if (e.target.closest('#hd-feed-more')) { luuChon({ feed: state.feed + FEED_STEP }); paintFeed(); return; }
        if (e.target.closest('#hd-back-today')) { go(null, isCurrent); return; }
        if (e.target.closest('a')) return;
        const who = e.target.closest('[data-hd-uid]')
            || e.target.closest('#hd-people-table tbody tr')?.querySelector('[data-hd-uid]');
        if (who) openPerson(who.getAttribute('data-hd-uid'));
    });
    body.addEventListener('input', (e) => {
        if (e.target.id !== 'hd-q') return;
        luuChon({ q: e.target.value });
        renderPeople(peopleState(true));
    });
    left = REFRESH_SEC;
    timer = setInterval(() => {
        if (!isCurrent() || !document.getElementById('hd-body')) { stopTimer(); return; }
        if (document.hidden || !state.d?.meta.is_today) return;   // tab ẩn / ngày đã qua: không đếm, không gọi API
        left -= 1;
        if (left <= 0) load(isCurrent, { quiet: true });
    }, 1000);
    await load(isCurrent);
}
