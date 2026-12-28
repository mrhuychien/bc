// Kiểm màn #/hoat-dong (Hoạt động nhân viên) và khối "👥 Nhân viên trên ERPNext" của #/thoi-gian-thuc thật: import map +
// view thật + bc.api.hoat_dong.get_day / get_live thật trên MariaDB (seed_ui_hd.py). Hai server cùng DB: vai người xem
// (BC Viewer) và vai quản trị (BC_UI_USER=Administrator).
// node ui_hd.mjs <viewerBase> <adminBase>        (HD_WIDTHS=1366,390 mặc định: các bề rộng màn cho phần chính;
//   HD_ONLY=main,live,date,url,refresh,back,auto,errors,liveerr,hidden — chỉ chạy các phần này, dùng khi thử phá)
//   Mỗi vai × mỗi bề rộng, #/hoat-dong: 8 ô số = summary; ô ngày / ▶ / "Hôm nay" / "x phút trước" theo giờ MÁY CHỦ (đồng hồ
//   trình duyệt cố tình đặt lệch sang 2027); biểu đồ theo giờ = hourly / hourly_people; bảng nhân viên mọi ô = payload theo
//   thứ tự máy chủ; chip bộ phận (đếm, lọc, aria-pressed), tìm không dấu, bấm dòng bảng bộ phận để lọc; bảng loại chứng từ;
//   dòng sự kiện 50 dòng + "Xem thêm"; "×N" sửa liên tiếp; nhãn "quản trị đăng nhập thay"; khung chi tiết một người (dòng thời
//   gian = sự kiện + trang xem của người đó, việc đang giao, số đếm) mở từ nút tên / dòng bảng / dòng sự kiện; tên / khách có
//   HTML hiện thành chữ; không có email, không lộ đường dẫn rác / số tài khoản / số điện thoại; người xem không có link /app/,
//   quản trị có link đúng chứng từ (bấm link không mở khung chi tiết); bố cục (4 / 2 cột ô số, thanh ngày một hàng trên điện
//   thoại, khung chi tiết trọn màn); không cuộn ngang; không lỗi JS / HTTP.
//   Khối trên #/thoi-gian-thuc (mỗi vai × bề rộng): tóm tắt = get_live, ai đang làm gì + "x phút trước" theo giờ máy chủ,
//   20 thao tác mới nhất, link "Xem chi tiết →", ghi chú độ trễ, không link /app/ với người xem.
//   Rồi: đổi ngày (◀ ▶ "Hôm nay", ô chọn ngày, URL ?d= đúng / trống / tương lai / quá 90 ngày / ngày nhỏ nhất / sai dạng);
//   ↻ của trang và ↻ của khung gửi refresh=1 (giữ ?d=); tự làm mới 60 giây (đồng hồ giả): đúng nhịp, không gọi khi tab ẩn /
//   ngày đã qua / đã rời màn, số không đổi thì không vẽ lại, số đổi thì vẽ lại mà giữ sắp xếp, lỗi thì giữ số + báo ở dòng cập
//   nhật; get_day lỗi 500 → thẻ lỗi + "Thử lại"; phản hồi cũ về muộn không đè; Chart.js không tải được chỉ hỏng khung biểu đồ.
//   Khối thời gian thực: get_live lỗi / get_snapshot lỗi / get_live chậm không kéo nhau; 403 → bỏ khối, thôi gọi get_live; sơ
//   đồ 3D: danh sách "Đang làm việc trên ERPNext" thêm vào CUỐI khu trùng tên bộ phận (số cũ của khu giữ nguyên), khu không có
//   số → card tối giản, khu không trùng ("Kho hàng", "Phòng họp") không đổi.
//   Cuối: quản trị ẩn mảng hoat-dong → trang đang mở của người xem tự bỏ khối / thay bằng thẻ lỗi; người xem mất menu + route
//   + khối + API 403; sơ đồ 3D không còn danh sách nhân viên; quản trị vẫn thấy; mở lại mảng → người xem có lại khối.
// Không ra mạng ngoài: mọi request tới máy khác 127.0.0.1 bị chặn tại trình duyệt — Chart.js thay bằng bản giả ghi lại cấu
// hình biểu đồ (kiểm dữ liệu biểu đồ = payload), CSS phông chữ / biểu tượng trả rỗng.
import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const viewer = process.argv[2] || 'http://127.0.0.1:8187';
const admin = process.argv[3] || 'http://127.0.0.1:8186';
const WIDTHS = (process.env.HD_WIDTHS || '1366,390').split(',').map((x) => Number(x.trim())).filter(Boolean);
const ONLY = new Set((process.env.HD_ONLY || '').split(',').map((x) => x.trim()).filter(Boolean));
const on = (k) => !ONLY.size || ONLY.has(k);
const DAY = 'bc.api.hoat_dong.get_day', LIVE = 'bc.api.hoat_dong.get_live', SNAP = 'bc.api.live.get_snapshot';
// Trùng seed_ui_hd.py
const XSS_NAME = 'Nhân viên <img src=x onerror=window.__xss=1> Sáu';
const XSS_CUST = 'Công ty <b>Khách</b> & Bạn';
const DOC_LINK = '/app/sales-invoice/ACC-SINV-2026-00012-1';
const NO_EMP = 'Chưa gắn hồ sơ nhân viên';
const SECRETS = ['ROUTESECRET', 'BANKSECRET', 'PHONESECRET', '@'];
const HIDDEN_MSG = 'Mảng báo cáo này đang được quản trị ẩn.';
const BROWSER_NOW = new Date('2027-02-10T08:45:00Z');   // đồng hồ trình duyệt — lệch xa giờ máy chủ giả (27/10/2026 10:30)
const STATUS = { online: 'Trực tuyến', recent: 'Vừa rời', offline: 'Ngoại tuyến' };
const DOW = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
const COUNT_ORDER = ['create', 'edit', 'submit', 'cancel', 'amend', 'delete', 'comment', 'attach', 'assign', 'assign_done',
    'workflow', 'share', 'view', 'login', 'logout', 'login_failed'];
// Khu của sơ đồ 3D (id + tên như xuong3d/app.js)
const ZONES = [
    { id: 'accounting', title: 'Phòng kế toán' }, { id: 'sales', title: 'Phòng kinh doanh' }, { id: 'director', title: 'Phòng giám đốc' },
    { id: 'guard', title: 'Phòng bảo vệ' }, { id: 'main-pack', title: 'Phòng đóng gói chính' }, { id: 'powder', title: 'Đóng gói bột' },
    { id: 'stock', title: 'Kho hàng' }, { id: 'meeting', title: 'Phòng họp' }, { id: 'chairman', title: 'Phòng Chủ tịch HĐQT' },
    { id: 'hd-to-dong-goi', title: 'Tổ đóng gói' },   // khu thêm (không có trong cảnh thật): chưa có số nào → card tối giản
];
const PEOPLE_LIST = 'Đang làm việc trên ERPNext';
const cut34 = (v) => (v.length > 34 ? `${v.slice(0, 33)}…` : v);
// Danh sách chờ trên từng khu (seed cố định, 10:30): người KHÔNG ngoại tuyến của bộ phận trùng tên khu
const ZONE_ROWS = {
    accounting: [['Nhân viên Một', cut34(`Sửa · Hoá đơn bán hàng ACC-SINV-2026-00012-1 · ${XSS_CUST}`)]],
    sales: [['Nhân viên Hai', cut34('Xem trang · Trang khác trên ERPNext')], ['Nhân viên Ba', 'Vừa rời · 09:50', 'warn']],
    director: [['Nhân viên Năm', 'Đang trực tuyến']],
    guard: [['Nhân viên Mười', 'Đăng nhập']],
    'main-pack': [['Nhân viên Mười Một', 'Vừa rời · 09:45', 'warn']],
    powder: [['Nhân viên Mười Một', 'Vừa rời · 09:45', 'warn']],
    'hd-to-dong-goi': [['Nhân viên Mười Một', 'Vừa rời · 09:45', 'warn']],
};
const WITH_INFO = ['accounting', 'sales', 'director', 'guard', 'main-pack', 'powder'];   // khu đã có số sẵn (khối / sản xuất)

let bad = 0, total = 0;
function check(label, ok, detail = '') {
    total++;
    if (ok) console.log(`  ✓ ${label}`); else { bad++; console.log(`  ✗ ${label} ${String(detail).slice(0, 700)}`); }
}
const J = (x) => JSON.stringify(x);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const squash = (s) => String(s || '').replace(/\s+/g, ' ').trim();
const NUM = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 0 });   // = lib/format.js fmtNum
const N = (n) => (n === null || n === undefined || isNaN(n) ? '0' : NUM.format(Math.round(Number(n))));
const fd = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const dowOf = (iso) => DOW[new Date(`${iso}T00:00:00Z`).getUTCDay()];
const shiftDay = (iso, n) => { const t = new Date(`${iso}T00:00:00Z`); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(0, 10); };
/** So danh sách tham số gửi lên (không phụ thuộc thứ tự khoá). */
const sameArgs = (got, want) => J(got.map((o) => Object.fromEntries(Object.entries(o).sort())))
    === J(want.map((o) => Object.fromEntries(Object.entries(o).sort())));
function firstDiff(got, want) {
    if (!Array.isArray(got) || !Array.isArray(want)) return `${J(got)?.slice(0, 300)} ≠ ${J(want)?.slice(0, 300)}`;
    if (got.length !== want.length) return `${got.length} dòng ≠ ${want.length} dòng chờ: ${J(got).slice(0, 300)}`;
    for (let i = 0; i < want.length; i++) if (J(got[i]) !== J(want[i])) return `dòng ${i + 1}: ${J(got[i])} ≠ ${J(want[i])}`;
    return '';
}

// ─── Số CHỜ dựng từ payload API (luật của đặc tả, viết độc lập với view) ─────
function minsAgo(meta, hm) {
    const toMin = (x) => { const m = /^(\d{2}):(\d{2})/.exec(String(x || '')); return m ? Number(m[1]) * 60 + Number(m[2]) : null; };
    const a = toMin(String(meta.server_now || '').slice(11, 16)), b = toMin(hm);
    return a === null || b === null ? null : Math.max(0, a - b);
}
function ago(meta, hm) {
    const m = minsAgo(meta, hm);
    if (m === null) return hm ? `lúc ${hm}` : '';
    if (m < 1) return 'vừa xong';
    if (m < 60) return `${m} phút trước`;
    const h = Math.floor(m / 60), r = m % 60;
    return r ? `${h} giờ ${r} phút trước` : `${h} giờ trước`;
}
/** "Sửa · Hoá đơn bán hàng ACC-… · Khách X" (chữ thô). */
function actText(x, kinds) {
    const kl = kinds[x.kind] || 'Hoạt động';
    const what = [x.label && x.label !== kl ? x.label : '', x.doc || ''].filter(Boolean).join(' ');
    return [kl, what, x.customer || x.supplier || ''].filter(Boolean).join(' · ');
}
const deptOf = (p) => p.department || NO_EMP;
const st = (p) => (STATUS[p.status] ? p.status : 'offline');

function kpiWant(d) {
    const s = d.summary, m = d.meta, out = [];
    if (m.is_today) out.push(['Đang trực tuyến', N(s.online), [['Vừa rời', N(s.recent)]]]);
    out.push(['Người làm việc', N(s.active), [['Tổng tài khoản', N(s.people_total)], ['Lượt đăng nhập', N(s.logins)]]]);
    out.push(['Thao tác', N(s.actions), [['Sửa', N(s.edits)], ['Bình luận, giao việc', N(s.comments)]]]);
    out.push(['Tạo mới', N(s.creates), [['Sửa đổi (amend)', N(s.amends)]]]);
    out.push(['Duyệt', N(s.submits), []]);
    out.push(['Huỷ / Xoá', `${N(s.cancels)} / ${N(s.deletes)}`, [['Huỷ', N(s.cancels)], ['Xoá', N(s.deletes)]]]);
    out.push(['Đăng nhập sai', N(s.failed_logins + s.failed_unknown), [['Tài khoản nhân viên', N(s.failed_logins)],
        ['Tên lạ / người ngoài', N(s.failed_unknown)]]]);
    out.push(['Trang xem', N(s.views), [['Ghi trễ tới', `${N(m.delay_minutes.views)} phút`]]]);
    return out;
}
function chartWant(d) {
    const h = d.hourly, p = d.hourly_people;
    const used = h.map((v, i) => (v || p[i] ? i : null)).filter((i) => i !== null);
    const from = Math.min(6, ...used), to = Math.max(20, ...used);
    const hours = Array.from({ length: to - from + 1 }, (_, i) => from + i);
    return { labels: hours.map((x) => `${x}h`),
        sets: [['bar', 'Thao tác', 'y', hours.map((x) => h[x] || 0)], ['line', 'Số người có thao tác', 'y1', hours.map((x) => p[x] || 0)]] };
}
const HEAD_TODAY = ['Nhân viên', 'Bộ phận', 'Trạng thái · đang làm', 'Đầu – cuối', 'Thao tác', 'Trang xem', 'Việc đang giao',
    'Chứng từ chính'];
const MIX = ['create', 'edit', 'submit', 'cancel', 'delete'];
/** Dòng tách loại trong ô "Thao tác": "3 tạo · 8 sửa · 1 duyệt · 1 huỷ · 3 xoá · 7 khác" (null khi 0 thao tác). */
function mixWant(p, kinds) {
    const c = p.counts || {};
    const parts = MIX.filter((k) => c[k]).map((k) => `${N(c[k])} ${kinds[k].toLocaleLowerCase('vi')}`);
    const rest = p.actions - MIX.reduce((a, k) => a + (c[k] || 0), 0);
    if (rest > 0) parts.push(`${N(rest)} khác`);
    return parts.length ? parts.join(' · ') : null;
}
const HEAD_PAST = HEAD_TODAY.map((x) => (x === 'Trạng thái · đang làm' ? 'Hoạt động cuối' : x));
function peopleWant(d, rows) {
    const today = d.meta.is_today, kinds = d.meta.kinds;
    return rows.map((p) => {
        const sub = [p.designation || '', p.enabled === false ? 'tài khoản đã tắt' : ''].filter(Boolean).join(' · ');
        return {
            name: p.employee_name, uid: p.uid, dot: today ? st(p) : null, desig: sub || null, dept: deptOf(p),
            st: today ? `${STATUS[st(p)]}${p.last_seen ? ` · thấy lúc ${p.last_seen}` : ''}` : null,
            act: p.current ? `${actText(p.current, kinds)} · ${p.current.time}` : (today ? null : '—'),
            nums: [p.first ? `${p.first} – ${p.last || p.first}` : '—', N(p.actions), N(p.counts?.view || 0), N(p.open_todos || 0)],
            mix: mixWant(p, kinds),
            top: (p.top || []).length ? p.top.map((t) => `${t.label} ${N(t.n)}`) : '—',
        };
    });
}
function feedWant(d) {
    const by = Object.fromEntries(d.people.map((p) => [p.uid, p]));
    return d.events.map((e) => {
        const p = by[e.uid];
        return [String(e.time).slice(0, 5), p ? `${p.employee_name} · ${deptOf(p)}` : 'Tài khoản khác',
            `${actText(e, d.meta.kinds)}${e.impersonated ? ' quản trị đăng nhập thay' : ''}`, e.repeat > 1 ? `×${N(e.repeat)}` : ''];
    });
}
function timelineOf(d, uid) {
    const evs = d.events.filter((e) => e.uid === uid);
    const vws = d.views.filter((v) => v.uid === uid).map((v) => ({ time: v.time, uid, kind: 'view', label: v.label, doctype: v.doctype, doc: null }));
    return [...evs, ...vws].sort((a, b) => (a.time < b.time ? 1 : (a.time > b.time ? -1 : 0)));
}
function panelWant(d, p) {
    const m = d.meta, line = timelineOf(d, p.uid);
    return {
        title: p.employee_name,
        ph: `${deptOf(p)}${p.designation ? ` · ${p.designation}` : ''}${p.enabled === false ? ' · tài khoản đã tắt' : ''}`,
        facts: [m.is_today ? `${STATUS[st(p)]}${p.last_seen ? ` · lần cuối thấy ${p.last_seen} (${ago(m, p.last_seen) || '—'})` : ''}` : '',
            p.first ? `Trong ngày: ${p.first} – ${p.last || p.first}` : 'Không có hoạt động trong ngày',
            p.last_login ? `Đăng nhập gần nhất: ${fd(p.last_login)} ${p.last_login.slice(11, 16)}` : ''].filter(Boolean),
        counts: [`Thao tác ${N(p.actions)}`, ...COUNT_ORDER.filter((k) => p.counts?.[k]).map((k) => `${m.kinds[k]} ${N(p.counts[k])}`)],
        tlTitle: `Dòng thời gian (${N(line.length)})`,
        tl: line.slice(0, 300).map((e) => [String(e.time).slice(0, 5), `${actText(e, m.kinds)}${e.impersonated ? ' quản trị đăng nhập thay' : ''}`]),
        todoTitle: `Việc đang giao (${N(p.open_todos || 0)})`,
        todos: (p.todos || []).map((t) => [`${t.label}${t.doc ? ` ${t.doc}` : ''}${t.customer || t.supplier ? ` · ${t.customer || t.supplier}` : ''}`,
            t.date ? `hạn ${fd(t.date)}` : 'không hạn']),
    };
}
function doingWant(p, meta) {
    const c = p.current;
    if (c) {
        const now = p.status === 'online' && (minsAgo(meta, c.time) ?? Infinity) <= (meta.online_minutes || 15);
        return `${now ? 'Đang' : 'Lần cuối'}: ${actText(c, meta.kinds)} · ${ago(meta, c.time)}`;
    }
    if (p.status === 'online') return `Đang trực tuyến${p.last_seen ? ` · ${ago(meta, p.last_seen)}` : ''}`;
    return p.last_seen ? `Lần cuối thấy · ${ago(meta, p.last_seen)}` : 'Chưa hoạt động hôm nay';
}
const livePeopleWant = (h) => h.people.map((p) => [st(p), p.employee_name, p.department ? `· ${p.department}` : null, doingWant(p, h.meta), N(p.actions)]);
function liveFeedWant(h) {
    const names = Object.fromEntries(h.people.map((p) => [p.uid, p.employee_name]));
    return h.events.map((e) => [String(e.time).slice(0, 5), names[e.uid] || 'Nhân viên khác',
        `${actText(e, h.meta.kinds)}${e.impersonated ? ' · quản trị đăng nhập thay' : ''}`, e.repeat > 1 ? `×${N(e.repeat)}` : '']);
}

// ─── Đọc màn ────────────────────────────────────────────────────────────────
const readKpis = (page) => page.evaluate(() => [...document.querySelectorAll('#hd-kpis .bc-stat')].map((c) => [
    [...c.querySelector('.bc-stat-label').childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim(),
    c.querySelector('.bc-stat-value').textContent.trim(),
    [...c.querySelectorAll('.bc-stat-row')].map((r) => [r.children[0].textContent.trim(), r.children[1].textContent.trim()]),
]));
const kpiCols = (page) => page.evaluate(() => {
    const tops = [...document.querySelectorAll('#hd-kpis .bc-stat')].map((c) => Math.round(c.getBoundingClientRect().top));
    return tops.filter((t) => Math.abs(t - tops[0]) < 3).length;
});
const readHead = (page, box) => page.evaluate((b) => [...document.querySelectorAll(`${b} thead th`)]
    .map((th) => (th.childNodes[0]?.textContent || '').trim()), box);
const readPeople = (page) => page.evaluate(() => [...document.querySelectorAll('#hd-people-table tbody tr')].map((tr) => {
    const t = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : null);
    const td = [...tr.children];
    const btn = tr.querySelector('.bc-hd-pbtn');
    return {
        name: t(btn), uid: btn?.getAttribute('data-hd-uid') ?? null,
        dot: (tr.querySelector('.bc-hd-dot')?.className.match(/bc-hd-(online|recent|offline)/) || [])[1] || null,
        desig: t(tr.querySelector('.bc-hd-desig')), dept: t(td[1]), st: t(tr.querySelector('.bc-hd-st')),
        act: t(tr.querySelector('.bc-hd-act')) ?? (td[2] && !tr.querySelector('.bc-hd-st') ? t(td[2]) : null),
        nums: td.slice(3, 7).map((x) => t(x.querySelector('.bc-hd-m') || x)),
        mix: t(td[4]?.querySelector('.bc-hd-mix')),
        top: tr.querySelector('.bc-hd-top') ? [...tr.querySelectorAll('.bc-hd-top > div')].map(t) : t(td[7]),
    };
}));
const readRows = (page, box) => page.evaluate((b) => [...document.querySelectorAll(`${b} tbody tr`)]
    .map((tr) => [...tr.children].map((c) => c.textContent.replace(/\s+/g, ' ').trim())), box);
const readChips = (page) => page.evaluate(() => [...document.querySelectorAll('#hd-chips [data-hd-dept]')].map((b) => [
    b.getAttribute('data-hd-dept'), b.childNodes[0].textContent.trim(), b.querySelector('.bc-tab-count')?.textContent.trim(),
    b.getAttribute('aria-pressed'), b.classList.contains('bc-active')]));
const readFeed = (page) => page.evaluate(() => ({
    rows: [...document.querySelectorAll('#hd-feed-list > li')].map((li) => [
        li.querySelector('.bc-hd-ev-time').textContent.trim(), li.querySelector('.bc-hd-ev-who').textContent.replace(/\s+/g, ' ').trim(),
        li.querySelector('.bc-hd-ev-what').textContent.replace(/\s+/g, ' ').trim(), li.querySelector('.bc-hd-ev-rep').textContent.trim()]),
    foot: document.querySelector('.bc-hd-feed-foot .bc-muted')?.textContent.trim() ?? null,
    more: document.getElementById('hd-feed-more')?.textContent.trim() ?? null,
}));
const readPanel = (page) => page.evaluate(() => {
    const m = document.querySelector('#bc-modal-mount.bc-show');
    const t = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : null);
    if (!m || !m.querySelector('.bc-hd-panel')) return null;
    const titles = [...m.querySelectorAll('.bc-section-title')].map(t);
    return {
        title: t(m.querySelector('.bc-modal-title')), ph: t(m.querySelector('.bc-hd-ph')),
        facts: [...m.querySelectorAll('.bc-hd-facts > div')].map(t), counts: [...m.querySelectorAll('.bc-hd-count')].map(t),
        tlTitle: titles[0] ?? null,
        tl: [...m.querySelectorAll('.bc-hd-tl > li')].map((li) => [t(li.querySelector('.bc-hd-ev-time')), t(li.querySelector('.bc-hd-ev-what'))]),
        todoTitle: titles[1] ?? null,
        todos: [...m.querySelectorAll('.bc-hd-todos > li')].map((li) => [...li.children].map(t)),
    };
});
const ctlState = (page) => page.evaluate(() => {
    const g = (id) => document.getElementById(id);
    return { v: g('hd-date')?.value, min: g('hd-date')?.min, max: g('hd-date')?.max, prev: g('hd-prev')?.disabled, next: g('hd-next')?.disabled,
        today: g('hd-today')?.disabled, badge: g('hd-badge')?.textContent.trim(), stamp: (g('hd-stamp')?.textContent || '').replace(/\s+/g, ' ').trim(),
        hash: location.hash };
});
const txt = (page, sel) => page.evaluate((x) => document.querySelector(x)?.textContent || '', sel).then(squash);
const hashOf = (page) => page.evaluate(() => location.hash);
async function overflow(page) { return page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth); }

// ─── Hạ tầng ────────────────────────────────────────────────────────────────
async function post(page, base, method, args = {}) {   // đi ngoài trang: không lẫn vào lượt gọi của màn, không dính page.route
    const r = await page.request.post(`${base}/api/method/${method}`, { form: args });
    return { status: r.status(), j: await r.json().catch(() => ({})) };
}
const serverMsgs = (j) => { try { return JSON.parse(j._server_messages || '[]').map((x) => JSON.parse(x).message); } catch { return []; } };
function record(page) {
    const log = [];
    page.on('request', (r) => {
        const m = /\/api\/method\/(bc\.api\.[\w.]+)/.exec(r.url());
        if (m) log.push({ method: m[1], body: Object.fromEntries(new URLSearchParams(r.postData() || '')) });
    });
    return { log, of: (name) => log.filter((x) => x.method === name).map((x) => x.body), clear: () => { log.length = 0; } };
}
function watch(page, errors, allow) {
    const ok = (s) => allow && allow(s);
    page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error' && !ok(m.text())) errors.push('console: ' + m.text()); });
    page.on('response', (r) => {
        const s = `${r.status()} ${r.url()}`;
        if (r.status() >= 400 && !r.url().endsWith('favicon.ico') && !ok(s)) errors.push(s);
    });
}
/** Chờ điều kiện trong trang — hỏi từ Node (chạy được cả khi đồng hồ giả của trang đang dừng). */
async function until(page, fn, arg = null, ms = 20000, what = '') {
    const t0 = Date.now();
    for (;;) {
        let v = false;
        try { v = await page.evaluate(fn, arg); } catch { v = false; }
        if (v) return v;
        if (Date.now() - t0 > ms) throw new Error(`hết giờ chờ ${what}`);
        await sleep(80);
    }
}
async function untilNode(cond, ms = 10000) {
    const t0 = Date.now();
    while (!cond()) { if (Date.now() - t0 > ms) return false; await sleep(50); }
    return true;
}
const BADGE_TODAY = (m) => `Hôm nay · ${m.time}`;
const BADGE_DAY = (iso) => `${dowOf(iso)}, ${fd(iso)}`;
/** Màn #/hoat-dong vẽ xong số của ngày có nhãn `badge` (ô số + biểu đồ / khung trống + dòng sự kiện, hết quay). */
const ready = (page, badge) => until(page, (b) => {
    const chart = document.querySelector('#hd-chart-wrap .bc-empty')
        || (window.Chart && window.Chart.getChart && window.Chart.getChart(document.getElementById('hd-chart')));
    return document.getElementById('hd-badge')?.textContent.trim() === b && !!document.getElementById('hd-kpis') && !!chart
        && !!document.querySelector('#hd-feed-body > *') && !document.getElementById('hd-refresh')?.classList.contains('bc-hd-busy');
}, badge, 20000, `màn "${badge}"`);
const liveReady = (page) => until(page, () => (document.querySelectorAll('#lv-hd .bc-hd-p').length > 0 || document.querySelector('#lv-hd-people .bc-empty'))
    && (document.getElementById('lv-hd-note')?.textContent || '').trim() && (document.getElementById('lv-sales')?.textContent || '—').trim() !== '—',
null, 20000, 'khối nhân viên + số thời gian thực');

// Chart.js giả: ghi cấu hình để kiểm dữ liệu biểu đồ — bộ kiểm không ra mạng ngoài.
const CHART_STUB = `(() => {
    const live = new Map();
    class Chart {
        constructor(el, cfg) { this.canvas = el; this.config = cfg; this.data = cfg.data; this.options = cfg.options || {}; live.set(el, this); Chart.made += 1; }
        destroy() { if (live.get(this.canvas) === this) live.delete(this.canvas); this.dead = true; }
        update() {} resize() {} stop() {}
        static getChart(el) { return live.get(el); }
        static register() {}
    }
    Chart.made = 0;
    Chart.defaults = { font: {}, plugins: {}, set() {} };
    Chart.__stub = true;
    window.Chart = Chart;
})();`;
const EXTERNAL = new Set();
async function offline(route) {
    const req = route.request(), url = req.url();
    EXTERNAL.add(new URL(url).host);
    if (/chart\.umd/.test(url)) return route.fulfill({ status: 200, contentType: 'application/javascript', body: CHART_STUB });
    if (/chartjs-plugin-datalabels/.test(url)) return route.fulfill({ status: 200, contentType: 'application/javascript', body: 'window.ChartDataLabels = { id: "datalabels" };' });
    return route.fulfill({ status: 200, contentType: req.resourceType() === 'stylesheet' ? 'text/css' : 'text/plain', body: '' });
}
const browser = await chromium.launch();
async function ctxOf(width) {
    const ctx = await browser.newContext(width < 600 ? { viewport: { width, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 }
        : { viewport: { width, height: 900 }, deviceScaleFactor: 1 });
    await ctx.route(/^https?:\/\/(?!127\.0\.0\.1[:/])/, offline);
    return ctx;
}
/** Mở một URL ở trang MỚI; đồng hồ trình duyệt đặt lệch sang 2027 (chạy tự nhiên — đến lúc kiểm nhịp làm mới mới dừng). */
async function open(width, base, hash, { allow = null, before = null } = {}) {
    const page = await (await ctxOf(width)).newPage();
    const errors = [];
    watch(page, errors, allow);
    const rec = record(page);
    await page.clock.install({ time: BROWSER_NOW });
    if (before) await before(page);
    await page.goto(`${base}/bc#${hash}`);
    return { page, rec, errors };
}
async function done(page, tag, errors) {
    const o = await overflow(page).catch(() => 99);
    check(`${tag} không cuộn ngang trang (${o}px)`, o <= 1);
    check(`${tag} không lỗi JS / HTTP`, errors.length === 0, errors.join(' | '));
    await page.context().close();
}
const fail500 = (route) => route.fulfill({ status: 500, contentType: 'application/json',
    body: JSON.stringify({ exc_type: 'Exception', exception: 'Exception: hỏng thử', _server_messages: JSON.stringify([JSON.stringify({ message: 'Máy chủ hỏng thử' })]) }) });
const fail403 = (route) => route.fulfill({ status: 403, contentType: 'application/json',
    body: JSON.stringify({ exc_type: 'PermissionError', _server_messages: JSON.stringify([JSON.stringify({ message: HIDDEN_MSG })]) }) });
const setHidden = (page, keys, hidden) => page.request.post(`${admin}/api/method/bc.api.sections.set_hidden`,
    { form: { sections: JSON.stringify(keys), hidden: hidden ? 1 : 0 } });
/** Gửi "bc-3d-ready" từ khung sơ đồ (trang giả /bc_xuong), nhận gói "bc-live" đầu tiên. */
async function post3d(page, zones) {
    await page.locator('#lv-3d').scrollIntoViewIfNeeded();
    await until(page, () => (document.getElementById('lv-3d')?.contentWindow?.location?.pathname || '').startsWith('/bc_xuong'), null, 15000, 'khung 3D');
    const fr = await (await page.$('#lv-3d')).contentFrame();
    return fr.evaluate((zs) => new Promise((resolve) => {
        window.addEventListener('message', (e) => { if (e.data?.type === 'bc-live') resolve(e.data); });
        parent.postMessage({ type: 'bc-3d-ready', zones: zs }, location.origin);
        setTimeout(() => resolve(null), 8000);
    }), zones);
}
const readLive = (page) => page.evaluate(() => {
    const t = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : null);
    return {
        sum: [t(document.getElementById('lv-hd-online')), t(document.getElementById('lv-hd-active')), t(document.getElementById('lv-hd-actions'))],
        sumText: t(document.getElementById('lv-hd-sum')),
        people: [...document.querySelectorAll('#lv-hd .bc-hd-plist > li')].map((li) => [
            (li.className.match(/bc-hd-(online|recent|offline)/) || [])[1] || null, t(li.querySelector('.bc-hd-p-name b')),
            t(li.querySelector('.bc-hd-p-dept')), t(li.querySelector('.bc-hd-p-act')), t(li.querySelector('.bc-hd-p-n'))]),
        feed: [...document.querySelectorAll('#lv-hd-feed li')].map((li) => [t(li.querySelector('.bc-lv-ev-time')), t(li.querySelector('.bc-lv-ev-title')),
            t(li.querySelector('.bc-lv-ev-sub')), t(li.querySelector('.bc-lv-ev-val'))]),
        more: [document.querySelector('#lv-hd a.bc-hd-live-more')?.getAttribute('href') ?? null, t(document.querySelector('#lv-hd a.bc-hd-live-more'))],
        note: t(document.getElementById('lv-hd-note')),
    };
});
const secCheck = (page, root, S) => page.evaluate(([r, s, xn, xc]) => {
    const el = document.querySelector(r);
    const all = [el, document.querySelector('#bc-modal-mount')].filter(Boolean);
    const text = all.map((x) => x.textContent).join(' ');
    return { xss: window.__xss ?? null, img: all.reduce((n, x) => n + x.querySelectorAll('img').length, 0),
        b: all.reduce((n, x) => n + x.querySelectorAll('.bc-hd-party b, .bc-hd-p-name b b').length, 0),
        hits: s.filter((w) => text.includes(w)), xn: text.includes(xn), xc: text.includes(xc) };
}, [root, S, XSS_NAME, XSS_CUST]);
const appLinks = (page, root) => page.evaluate((r) => [...document.querySelectorAll(`${r} a[href^="/app/"], #bc-modal-mount a[href^="/app/"]`)]
    .map((a) => [a.getAttribute('href'), a.getAttribute('target'), a.getAttribute('rel')]), root);

// ─── 1. #/hoat-dong: mỗi vai × mỗi bề rộng ──────────────────────────────────
async function mainScenario(role, base, width) {
    const tag = `[${role} ${width}]`;
    const isAdmin = base === admin;
    const { page, rec, errors } = await open(width, base, '/hoat-dong');
    try {
        const d = (await post(page, base, DAY)).j.message;
        const m = d.meta, today = m.server_now.slice(0, 10);
        await ready(page, BADGE_TODAY(m));
        const bday = await page.evaluate(() => new Date().toISOString().slice(0, 10));
        check(`${tag} đồng hồ trình duyệt (${bday}) lệch ngày máy chủ (${today}) — các kiểm "theo giờ máy chủ" có nghĩa`, bday !== today && m.is_today);
        check(`${tag} mở màn: gọi get_day đúng 1 lần, không tham số`, sameArgs(rec.of(DAY), [{}]), J(rec.log));
        const c = await ctlState(page);
        check(`${tag} ô ngày = ${today} theo máy chủ (min ${m.min_date}, max ${today}); ◀ mở, ▶ + "Hôm nay" khoá; URL #/hoat-dong`,
            c.v === today && c.max === today && c.min === m.min_date && !c.prev && c.next && c.today && c.hash === '#/hoat-dong', J(c));
        check(`${tag} nhãn "Hôm nay · ${m.time}" + "Cập nhật ${m.time} (giờ máy chủ) · tự làm mới mỗi 60 giây"`,
            c.badge === BADGE_TODAY(m) && c.stamp === `Cập nhật ${m.time} (giờ máy chủ) · tự làm mới mỗi 60 giây`, J(c));
        const kp = await readKpis(page), kw = kpiWant(d);
        check(`${tag} 8 ô số = summary (trực tuyến ${N(d.summary.online)}, người làm việc ${N(d.summary.active)}/${N(d.summary.people_total)}, thao tác ${N(d.summary.actions)}, tạo, duyệt, huỷ / xoá, đăng nhập sai, trang xem)`,
            J(kp) === J(kw), firstDiff(kp, kw));
        const cols = await kpiCols(page), wantCols = width >= 900 ? 4 : 2;
        check(`${tag} ô số xếp ${wantCols} cột`, cols === wantCols, cols);
        const [tone, cut] = await page.evaluate(() => {
            const card = [...document.querySelectorAll('#hd-kpis .bc-stat')].find((c) => c.querySelector('.bc-stat-label').textContent.includes('Đăng nhập sai'));
            return [card?.className || '', [...(card?.querySelectorAll('.bc-stat-row > span') || [])].filter((x) => x.scrollWidth > x.clientWidth + 1).map((x) => x.textContent)];
        });
        const toneW = d.summary.failed_logins ? 'bc-tone-danger' : (d.summary.failed_unknown ? 'bc-tone-warning' : '');
        check(`${tag} ô "Đăng nhập sai" = tài khoản nhân viên + tên lạ (${N(d.summary.failed_logins)} + ${N(d.summary.failed_unknown)}), tô ${toneW || 'thường'}, nhãn dòng phụ không bị cắt "…"`,
            d.summary.failed_logins > 0 && d.summary.failed_unknown > 0 && (toneW ? tone.split(/\s+/).includes(toneW) : !/bc-tone-/.test(tone))
            && cut.length === 0, J([tone, cut]));
        const ch = await page.evaluate(() => {
            const x = window.Chart?.getChart(document.getElementById('hd-chart'));
            return x ? { stub: !!window.Chart.__stub, labels: x.data.labels, sets: x.data.datasets.map((s) => [s.type, s.label, s.yAxisID, s.data]) } : null;
        });
        const cw = chartWant(d);
        check(`${tag} biểu đồ: cột "Thao tác" = hourly, đường "Số người có thao tác" = hourly_people (${cw.labels[0]} → ${cw.labels.at(-1)}); tổng cột = ô Thao tác`,
            ch?.stub && J(ch.labels) === J(cw.labels) && J(ch.sets) === J(cw.sets)
            && d.hourly.reduce((a, b) => a + b, 0) === d.summary.actions, J(ch).slice(0, 400));
        // Bảng nhân viên
        const head = await readHead(page, '#hd-people-table');
        const pr = await readPeople(page), pw = peopleWant(d, d.people);
        check(`${tag} bảng nhân viên: ${pw.length} dòng theo đúng thứ tự máy chủ (trực tuyến trước), mọi ô = payload`,
            J(head) === J(HEAD_TODAY) && J(pr) === J(pw), J(head) !== J(HEAD_TODAY) ? J(head) : firstDiff(pr, pw));
        const sumMix = pr.every((r, i) => (r.mix || '').split(' · ').filter(Boolean)
            .reduce((a, x) => a + Number(x.split(' ')[0].replace(/\./g, '')), 0) === d.people[i].actions);
        check(`${tag} ô "Thao tác": dòng tách loại cộng lại đúng số thao tác của từng người`, sumMix && pr.some((r) => (r.mix || '').includes('khác')),
            J(pr.map((r) => [r.nums[1], r.mix])));
        const lay = await page.evaluate(() => {
            const sc = document.querySelector('#hd-people-table .bc-table-scroll');
            const rows = [...document.querySelectorAll('#hd-people-table tbody tr')];
            const inView = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.left >= -1 && r.right <= innerWidth + 1; };
            return { over: sc.scrollWidth - sc.clientWidth, card: rows.every((tr) => getComputedStyle(tr).display === 'flex'),
                vis: rows.every((tr) => inView(tr.children[0]) && inView(tr.children[2]) && inView(tr.children[4])),
                labels: getComputedStyle(document.querySelector('#hd-people-table .bc-hd-m'), '::before').content };
        });
        if (width >= 900) {
            check(`${tag} bảng nhân viên vừa bề ngang (không phải cuộn ngang trong bảng mới thấy cột cuối: ${lay.over}px)`,
                lay.over <= 1 && !lay.card && lay.labels === 'none', J(lay));
        } else if (width < 600) {
            check(`${tag} điện thoại: mỗi người một thẻ — tên, trạng thái · đang làm, số thao tác nằm trọn trong màn, số có nhãn`,
                lay.card && lay.vis && lay.over <= 1 && !['none', 'normal', ''].includes(lay.labels), J(lay));
        }
        // Ghi chú "Về số liệu": phạm vi đếm (meta.notes) + loại chứng từ có duyệt chưa bật Theo dõi thay đổi (meta.untracked)
        const notes = await page.evaluate(() => [...document.querySelectorAll('#hd-notes-list > li')].map((li) => li.textContent.replace(/\s+/g, ' ').trim()));
        const unW = (m.untracked || []).map((x) => x.label), unT = await txt(page, '#hd-untracked');
        check(`${tag} ghi chú: ${m.notes.length} câu phạm vi từ máy chủ + loại chưa theo dõi (${unW.join(', ')}) kèm cách bật`,
            J(notes.slice(0, m.notes.length)) === J(m.notes) && unW.includes('Báo giá')
            && unT.includes(`Chưa thấy được sửa / duyệt / huỷ của ${unW.join(', ')}:`) && unT.includes('Tuỳ chỉnh biểu mẫu (Customize Form)'),
            `${J(notes)} | ${unT}`);
        check(`${tag} dòng tóm tắt "Hiện ${d.people.length}/${d.people.length} người · ${N(d.summary.online)} trực tuyến · ${N(d.summary.actions)} thao tác"`,
            (await txt(page, '#hd-people-sum')) === `Hiện ${d.people.length}/${d.people.length} người · ${N(d.summary.online)} trực tuyến · ${N(d.summary.actions)} thao tác`,
            await txt(page, '#hd-people-sum'));
        // Chip bộ phận
        const chips = await readChips(page);
        const chipW = [['', 'Tất cả', N(d.people.length), 'true', true], ...d.by_department.map((x) => [x.department, x.department, N(x.people), 'false', false])];
        check(`${tag} ${chipW.length} chip = "Tất cả" + by_department (đúng thứ tự + số người), "Tất cả" đang bật`, J(chips) === J(chipW), firstDiff(chips, chipW));
        await page.click(`#hd-chips [data-hd-dept="${NO_EMP}"]`);
        const noEmp = d.people.filter((p) => !p.department);
        let rows = await readPeople(page), ch2 = await readChips(page);
        check(`${tag} chip "${NO_EMP}" → ${noEmp.length} người không có hồ sơ (${noEmp.map((p) => p.employee_name).join(', ')}); chip bật, aria-pressed`,
            J(rows.map((r) => r.uid)) === J(noEmp.map((p) => p.uid)) && ch2.filter((x) => x[3] === 'true').map((x) => x[0]).join() === NO_EMP
            && ch2.filter((x) => x[4]).length === 1 && (await txt(page, '#hd-people-sum')).startsWith(`Hiện ${noEmp.length}/${d.people.length} người`)
            && (await txt(page, '#hd-people-sum')).endsWith(`bộ phận ${NO_EMP}`), J(rows.map((r) => r.name)));
        await page.fill('#hd-q', 'nhan vien MƯỜI');
        check(`${tag} tìm "nhan vien MƯỜI" trong chip "${NO_EMP}" → không ai, báo "Không có nhân viên khớp bộ lọc"`,
            (await readPeople(page)).length === 0 && (await txt(page, '#hd-people-table')).includes('Không có nhân viên khớp bộ lọc'));
        await page.click('#hd-chips [data-hd-dept=""]');
        const strip = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
        const muoi = d.people.filter((p) => strip(p.employee_name).includes('nhan vien muoi'));
        rows = await readPeople(page);
        check(`${tag} "Tất cả" + tìm không dấu / có dấu "nhan vien MƯỜI" → ${muoi.length} người (${muoi.map((p) => p.employee_name).join(', ')}), dòng tóm tắt ghi "đang lọc theo tên"`,
            muoi.length === 3 && J(rows.map((r) => r.uid)) === J(muoi.map((p) => p.uid)) && (await txt(page, '#hd-people-sum')).endsWith('đang lọc theo tên'),
            J(rows.map((r) => r.name)));
        await page.click('#hd-chips [data-hd-dept="Kinh doanh"]');
        const kdM = muoi.filter((p) => p.department === 'Kinh doanh');
        rows = await readPeople(page);
        check(`${tag} tìm + chip "Kinh doanh" cùng lọc → ${kdM.map((p) => p.employee_name).join(', ')}`, kdM.length === 1 && J(rows.map((r) => r.uid)) === J(kdM.map((p) => p.uid)),
            J(rows.map((r) => r.name)));
        await page.fill('#hd-q', '');
        await page.click('#hd-chips [data-hd-dept=""]');
        check(`${tag} xoá ô tìm + "Tất cả" → lại đủ ${d.people.length} người`, (await readPeople(page)).length === d.people.length);
        // Bảng bộ phận / loại chứng từ
        const dh = await readHead(page, '#hd-dept-table'), dr = await readRows(page, '#hd-dept-table');
        const dw = d.by_department.map((x) => [x.department, N(x.people), N(x.active), N(x.online), N(x.actions)]);
        check(`${tag} bảng bộ phận = by_department (Bộ phận · Người · Làm việc · Trực tuyến · Thao tác)`,
            J(dh) === J(['Bộ phận', 'Người', 'Làm việc', 'Trực tuyến', 'Thao tác']) && J(dr) === J(dw), J(dh) + firstDiff(dr, dw));
        await page.click('#hd-dept-table tbody tr:has-text("Kế toán")');
        const kt = d.people.filter((p) => p.department === 'Kế toán');
        rows = await readPeople(page);
        check(`${tag} bấm dòng "Kế toán" của bảng bộ phận → bảng nhân viên chỉ còn ${kt.map((p) => p.employee_name).join(', ')}, chip "Kế toán" bật`,
            J(rows.map((r) => r.uid)) === J(kt.map((p) => p.uid)) && (await readChips(page)).find((x) => x[0] === 'Kế toán')?.[3] === 'true',
            J(rows.map((r) => r.name)));
        await page.click('#hd-chips [data-hd-dept=""]');
        const tr2 = await readRows(page, '#hd-doctype-table'), tw = d.by_doctype.map((x) => [x.label, N(x.n), N(x.people)]);
        check(`${tag} bảng loại chứng từ = by_doctype (${tw.length} loại, tên tiếng Việt)`, J(tr2) === J(tw) && tw.length > 3, firstDiff(tr2, tw));
        // Dòng sự kiện
        const fw = feedWant(d), n = fw.length;
        let f = await readFeed(page);
        check(`${tag} dòng sự kiện: 50 dòng đầu = events (giờ, người · bộ phận, thao tác, ×N), "50/${n} sự kiện", nút "Xem thêm (còn ${n - 50})"`,
            n > 50 && J(f.rows) === J(fw.slice(0, 50)) && f.foot === `50/${N(n)} sự kiện` && f.more === `Xem thêm (còn ${N(n - 50)})`,
            firstDiff(f.rows, fw.slice(0, 50)) + ` ${f.foot} ${f.more}`);
        check(`${tag} sửa liên tiếp gộp một dòng "×3"; sửa do quản trị đăng nhập thay có nhãn "quản trị đăng nhập thay"`,
            f.rows.some((r) => r[3] === '×3') && f.rows.some((r) => r[2].endsWith(' quản trị đăng nhập thay')));
        await page.click('#hd-feed-more');
        f = await readFeed(page);
        check(`${tag} bấm "Xem thêm" → đủ ${n} dòng, hết nút`, J(f.rows) === J(fw) && f.more === null && f.foot === `${N(n)}/${N(n)} sự kiện`, firstDiff(f.rows, fw));
        // An toàn / riêng tư
        const s = await secCheck(page, '#bc-view', SECRETS);
        check(`${tag} tên / tên khách có HTML hiện thành chữ (không chạy, không thẻ img / b); không email, đường dẫn rác, số tài khoản, số điện thoại`,
            s.xss === null && s.img === 0 && s.b === 0 && s.hits.length === 0 && s.xn && s.xc, J(s));
        const links = await appLinks(page, '#bc-view');
        if (!isAdmin) check(`${tag} người xem: không có link /app/ nào`, links.length === 0, J(links.slice(0, 4)));
        else {
            check(`${tag} quản trị: số chứng từ là link ERPNext (${DOC_LINK}, tab mới, rel=noopener), mọi link dạng /app/<loại>/<số>`,
                links.some(([h, t, r]) => h === DOC_LINK && t === '_blank' && (r || '').includes('noopener')) && links.every(([h]) => /^\/app\/[a-z0-9-]+\/[^/]+$/.test(h)),
                J(links.slice(0, 6)));
            await page.evaluate((href) => {   // bấm link (chặn điều hướng): không được mở khung chi tiết của người đó
                const a = document.querySelector(`#hd-people-table a[href="${href}"]`);
                a.addEventListener('click', (e) => e.preventDefault(), { once: true });
                a.click();
            }, DOC_LINK);
            await sleep(200);
            check(`${tag} quản trị bấm link chứng từ trong bảng → không mở khung chi tiết`, !(await page.$('#bc-modal-mount.bc-show')));
        }
        // Khung chi tiết một người
        const p1 = d.people.find((p) => p.employee_name === 'Nhân viên Một');
        await page.click(`#hd-people-table .bc-hd-pbtn[data-hd-uid="${p1.uid}"]`);
        await until(page, () => document.querySelector('#bc-modal-mount.bc-show .bc-hd-panel'), null, 5000, 'khung chi tiết');
        let pn = await readPanel(page);
        const pnw = panelWant(d, p1);
        check(`${tag} bấm tên "Nhân viên Một" → khung chi tiết: bộ phận · chức danh, "Trực tuyến · lần cuối thấy ${p1.last_seen} (${ago(m, p1.last_seen)})", giờ đăng nhập, số đếm`,
            pn && J([pn.title, pn.ph, pn.facts, pn.counts]) === J([pnw.title, pnw.ph, pnw.facts, pnw.counts]),
            J(pn && [pn.title, pn.ph, pn.facts, pn.counts]) + ' ≠ ' + J([pnw.title, pnw.ph, pnw.facts, pnw.counts]));
        check(`${tag} dòng thời gian = ${pnw.tl.length} sự kiện + trang xem của riêng người đó, mới nhất trước`,
            pn && pn.tlTitle === pnw.tlTitle && J(pn.tl) === J(pnw.tl), `${pn?.tlTitle} ${firstDiff(pn?.tl || [], pnw.tl)}`);
        check(`${tag} "Việc đang giao (${N(p1.open_todos)})": ${pnw.todos.length} việc, hạn dd/mm/yyyy hoặc "không hạn", tên khách có HTML hiện thành chữ`,
            pn && pn.todoTitle === pnw.todoTitle && J(pn.todos) === J(pnw.todos) && pnw.todos.some((x) => x[1] === 'không hạn')
            && pnw.todos.some((x) => x[0].includes(XSS_CUST)), J(pn?.todos));
        if (width < 600) {
            await until(page, () => new Promise((res) => {   // chờ hết hiệu ứng trượt lên của khung
                const y = () => document.querySelector('#bc-modal-mount .bc-modal-close').getBoundingClientRect().top;
                const a = y(); setTimeout(() => res(Math.abs(y() - a) < 0.5), 120);
            }), null, 5000, 'khung đứng yên');
            const box = await page.evaluate(() => {
                const r = document.querySelector('#bc-modal-mount .bc-modal-content').getBoundingClientRect();
                const x = document.querySelector('#bc-modal-mount .bc-modal-close').getBoundingClientRect();
                return { l: r.left, r: r.right, w: innerWidth, h: innerHeight, xt: x.top, xb: x.bottom, xr: x.right };
            });
            check(`${tag} khung chi tiết trên điện thoại trọn bề ngang, nút đóng nằm trong màn`,
                box.l >= -1 && box.r <= box.w + 1 && box.xt >= 0 && box.xb <= box.h && box.xr <= box.w + 1, J(box));
        }
        const s2 = await secCheck(page, '#bc-modal-mount', SECRETS);
        check(`${tag} khung chi tiết: không email / bí mật, tên khách có HTML là chữ`, s2.xss === null && s2.img === 0 && s2.b === 0 && s2.hits.length === 0, J(s2));
        await page.keyboard.press('Escape');
        await until(page, () => !document.querySelector('#bc-modal-mount.bc-show'), null, 5000, 'đóng khung');
        const p2 = d.people.find((p) => p.employee_name === 'Nhân viên Hai');
        const idx2 = d.people.indexOf(p2) + 1;
        // Bấm vào ô "Bộ phận" của dòng (cột tên dính trái khi bảng cuộn ngang — cuộn bảng về đầu cho ô hiện rõ)
        await page.$eval('#hd-people-table .bc-table-scroll', (el) => { el.scrollLeft = 0; });
        await page.click(`#hd-people-table tbody tr:nth-child(${idx2}) td:nth-child(2)`);
        await until(page, () => document.querySelector('#bc-modal-mount.bc-show .bc-hd-panel'), null, 5000, 'khung chi tiết (dòng)');
        pn = await readPanel(page);
        const p2w = panelWant(d, p2);
        const s3 = await secCheck(page, '#bc-modal-mount', SECRETS);
        check(`${tag} bấm vào dòng "Nhân viên Hai" (ô bộ phận) → khung của đúng người, dòng thời gian có trang xem (${p2w.tl.filter((x) => x[1].startsWith('Xem trang')).length}), đường dẫn rác không lộ`,
            pn?.title === 'Nhân viên Hai' && J(pn.tl) === J(p2w.tl) && p2w.tl.some((x) => x[1].startsWith('Xem trang')) && s3.hits.length === 0 && s3.xss === null,
            `${pn?.title} ${firstDiff(pn?.tl || [], p2w.tl)} ${J(s3)}`);
        await page.keyboard.press('Escape');
        await until(page, () => !document.querySelector('#bc-modal-mount.bc-show'), null, 5000, 'đóng khung');
        const ev0 = d.events.find((e) => d.people.some((p) => p.uid === e.uid));
        const pe = d.people.find((p) => p.uid === ev0.uid);
        await page.click('#hd-feed-list > li:first-child .bc-hd-pbtn');
        await until(page, () => document.querySelector('#bc-modal-mount.bc-show .bc-hd-panel'), null, 5000, 'khung chi tiết (dòng sự kiện)');
        check(`${tag} bấm tên ở dòng sự kiện đầu → khung của "${pe.employee_name}"`, (await readPanel(page))?.title === pe.employee_name);
        await page.keyboard.press('Escape');
        await until(page, () => !document.querySelector('#bc-modal-mount.bc-show'), null, 5000, 'đóng khung');
        const p6 = d.people.find((p) => p.employee_name === XSS_NAME);
        await page.click(`#hd-people-table .bc-hd-pbtn[data-hd-uid="${p6.uid}"]`);
        await until(page, () => document.querySelector('#bc-modal-mount.bc-show .bc-hd-panel'), null, 5000, 'khung chi tiết (tên có HTML)');
        check(`${tag} khung chi tiết người có tên chứa HTML: tiêu đề là chữ, không chạy mã`, (await readPanel(page))?.title === XSS_NAME
            && (await page.evaluate(() => window.__xss ?? null)) === null);
        await page.keyboard.press('Escape');
        await until(page, () => !document.querySelector('#bc-modal-mount.bc-show'), null, 5000, 'đóng khung');
        if (width < 600) {
            const bar = await page.evaluate(() => ['hd-prev', 'hd-date', 'hd-next', 'hd-today', 'hd-refresh'].map((id) => {
                const r = document.getElementById(id).getBoundingClientRect();
                return [Math.round(r.top), Math.round(r.height), Math.round(r.right)];
            }));
            check(`${tag} thanh ngày (◀ ngày ▶ Hôm nay ↻) nằm một hàng, nút cao ≥ 36px, không tràn màn`,
                bar.every((b) => Math.abs(b[0] - bar[0][0]) <= 3 && b[1] >= 36 && b[2] <= width), J(bar));
        }
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(page, tag, errors);
}

// ─── 2. Khối "Nhân viên trên ERPNext" của #/thoi-gian-thuc ──────────────────
let msgNormal = null;   // gói gửi sơ đồ 3D khi mảng mở (so với lúc mảng ẩn ở phần cuối)
async function liveScenario(role, base, width, extra) {
    const tag = `[thời gian thực · ${role} ${width}]`;
    const isAdmin = base === admin;
    const { page, rec, errors } = await open(width, base, '/thoi-gian-thuc');
    try {
        await liveReady(page);
        const h = (await post(page, base, LIVE)).j.message;
        check(`${tag} gọi get_live đúng 1 lần, không tham số`, sameArgs(rec.of(LIVE), [{}]), J(rec.of(LIVE)));
        const order = await page.evaluate(() => {
            const a = document.getElementById('lv-3d'), b = document.getElementById('lv-hd'), c = document.querySelector('.bc-lv-grid');
            return !!(a && b && c && (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) && (b.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING));
        });
        check(`${tag} khối nằm ngay dưới sơ đồ xưởng, trên "Hoạt động trong ngày"`, order);
        const L = await readLive(page);
        check(`${tag} tóm tắt: ${N(h.summary.online)} đang trực tuyến · ${N(h.summary.active)} người làm việc · ${N(h.summary.actions)} thao tác hôm nay = get_live`,
            J(L.sum) === J([N(h.summary.online), N(h.summary.active), N(h.summary.actions)])
            && L.sumText === `${N(h.summary.online)} đang trực tuyến · ${N(h.summary.active)} người làm việc hôm nay · ${N(h.summary.actions)} thao tác hôm nay`, J(L.sum) + L.sumText);
        const lw = livePeopleWant(h);
        check(`${tag} "Ai đang làm gì": ${lw.length} người đúng thứ tự (trực tuyến → vừa rời → ngoại tuyến), mỗi dòng = trạng thái, tên · bộ phận, đang làm / lần cuối + "x phút trước" theo giờ máy chủ, số thao tác`,
            J(L.people) === J(lw), firstDiff(L.people, lw));
        const by = Object.fromEntries(L.people.map((r) => [r[1], r[3]]));
        check(`${tag} chữ cụ thể: Một "Đang: Sửa · … · 6 phút trước", Ba "Lần cuối: Hoàn thành việc được giao · … · 40 phút trước", Năm "Đang trực tuyến · 4 phút trước", Bốn "Lần cuối: Đăng xuất · 2 giờ 15 phút trước"`,
            by['Nhân viên Một'] === `Đang: Sửa · Hoá đơn bán hàng ACC-SINV-2026-00012-1 · ${XSS_CUST} · 6 phút trước`
            && /^Lần cuối: Hoàn thành việc được giao · .* · 40 phút trước$/.test(by['Nhân viên Ba'] || '')
            && by['Nhân viên Năm'] === 'Đang trực tuyến · 4 phút trước' && by['Nhân viên Bốn'] === 'Lần cuối: Đăng xuất · 2 giờ 15 phút trước', J(by));
        const fw = liveFeedWant(h);
        check(`${tag} "Thao tác mới nhất": ${fw.length} dòng = events của get_live (giờ, tên, thao tác, ×N)`, fw.length === 20 && J(L.feed) === J(fw), firstDiff(L.feed, fw));
        check(`${tag} link "Xem chi tiết →" tới #/hoat-dong; ghi chú độ trễ (trực tuyến ~${h.meta.delay_minutes.online} phút, trang xem ~${h.meta.delay_minutes.views} phút, giờ cập nhật)`,
            J(L.more) === J(['#/hoat-dong', 'Xem chi tiết →'])
            && L.note === `Thao tác hiện ngay khi nhân viên lưu · trạng thái trực tuyến trễ tới khoảng ${N(h.meta.delay_minutes.online)} phút · trang đang xem trễ tới khoảng ${N(h.meta.delay_minutes.views)} phút · cập nhật ${h.meta.time}.`,
            J(L.more) + L.note);
        const s = await secCheck(page, '#lv-hd', SECRETS);
        check(`${tag} tên / khách có HTML là chữ, không email / bí mật trong khối`, s.xss === null && s.img === 0 && s.hits.length === 0 && s.xn && s.xc, J(s));
        const links = await appLinks(page, '#lv-hd');
        check(isAdmin ? `${tag} quản trị: số chứng từ là link ${DOC_LINK}` : `${tag} người xem: không có link /app/`,
            isAdmin ? links.some(([x, t]) => x === DOC_LINK && t === '_blank') : links.length === 0, J(links.slice(0, 4)));
        if (extra) await extra(page, rec, h, tag);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(page, tag, errors);
}
async function live3d(page, rec, h, tag) {
    const msg = await post3d(page, ZONES);
    msgNormal = msg;
    const z = msg?.zones || {};
    const last = (id) => (z[id]?.lists || []).at(-1);
    const want = (id) => ({ title: PEOPLE_LIST, empty: 'Không ai trong bộ phận đang trực tuyến', rows: ZONE_ROWS[id] });
    check(`${tag} 3D: khu đã có số (kế toán, kinh doanh, giám đốc, bảo vệ, đóng gói chính, đóng gói bột) giữ card của khu, thêm danh sách "${PEOPLE_LIST}" ở CUỐI = người của bộ phận trùng tên ("Giám đốc" ⊂ "Ban giám đốc", "Đóng gói" ⊂ "Phòng đóng gói chính")`,
        WITH_INFO.every((id) => J(last(id)) === J(want(id)) && z[id].title !== 'Nhân viên trên ERPNext'),
        J(WITH_INFO.map((id) => [id, z[id]?.title, last(id)])));
    const dept = h.by_department.find((x) => x.department === 'Đóng gói');
    const mini = (id) => ({ title: 'Nhân viên trên ERPNext', headline: `${N(dept.online)} trực tuyến`, level: dept.online ? 'ok' : 'idle', pin: false,
        scope: 'Nhân viên trên ERPNext', tiles: [{ label: 'Đang trực tuyến', value: `${N(dept.online)} người` }, { label: 'Thao tác hôm nay', value: N(dept.actions) }],
        lists: [want(id)], note: `Bộ phận Đóng gói · trạng thái trực tuyến trễ tới khoảng ${h.meta.delay_minutes.online} phút.` });
    check(`${tag} 3D: khu chưa có số nào ("Tổ đóng gói") → card tối giản của bộ phận "Đóng gói"`,
        J(z['hd-to-dong-goi']) === J(mini('hd-to-dong-goi')), J(z['hd-to-dong-goi']).slice(0, 500));
    check(`${tag} 3D: "Kho hàng" (một từ "hàng" — không khớp "Bán hàng"), "Phòng họp", "Phòng Chủ tịch HĐQT" không có danh sách nhân viên`,
        ['stock', 'meeting', 'chairman'].every((id) => !(z[id]?.lists || []).some((l) => l.title === PEOPLE_LIST))
        && !Object.values(z).some((x) => (x.lists || []).some((l) => l.title === PEOPLE_LIST && l.rows.some((r) => r[0] === XSS_NAME))), J(Object.keys(z)));
    // Bấm "Xem chi tiết →"
    await page.click('#lv-hd a.bc-hd-live-more');
    await until(page, () => location.hash === '#/hoat-dong' && document.getElementById('hd-kpis'), null, 15000, 'màn chi tiết');
    check(`${tag} bấm "Xem chi tiết →" → mở #/hoat-dong`, true);
}

// ─── Chạy ───────────────────────────────────────────────────────────────────
console.log(`Bề rộng: ${WIDTHS.join(', ')} · người xem ${viewer} · quản trị ${admin}`);
await setHidden(await (await ctxOf(1366)).newPage(), ['hoat-dong'], false).catch(() => {});
for (const [role, base] of [['người xem', viewer], ['quản trị', admin]]) {
    for (const w of WIDTHS) {
        if (on('main')) {
            console.log(`\n— #/hoat-dong · ${role} · ${w}px`);
            await mainScenario(role, base, w);
        }
        if (on('live')) {
            console.log(`\n— #/thoi-gian-thuc · ${role} · ${w}px`);
            await liveScenario(role, base, w, role === 'người xem' && w === WIDTHS[0] ? live3d : null);
        }
    }
}

// ── Đổi ngày ──
if (on('date')) {
    console.log('\n— Đổi ngày (◀ ▶ Hôm nay, ô chọn ngày)');
    const { page: P, rec, errors } = await open(1366, viewer, '/hoat-dong');
    const tag = '[đổi ngày]';
    try {
        const d0 = (await post(P, viewer, DAY)).j.message, m0 = d0.meta, today = m0.server_now.slice(0, 10), y = shiftDay(today, -1);
        await ready(P, BADGE_TODAY(m0));
        rec.clear();
        await P.click('#hd-prev');
        await ready(P, BADGE_DAY(y));
        const dy = (await post(P, viewer, DAY, { date: y })).j.message;
        let c = await ctlState(P);
        check(`${tag} ◀ → get_day {date:"${y}"} đúng 1 lần, URL #/hoat-dong?d=${y}, nhãn "${BADGE_DAY(y)}"`,
            sameArgs(rec.of(DAY), [{ date: y }]) && c.hash === `#/hoat-dong?d=${y}` && c.badge === BADGE_DAY(y) && c.v === y, `${J(rec.of(DAY))} ${J(c)}`);
        check(`${tag} ngày đã qua: ◀ ▶ "Hôm nay" đều mở; dòng "Ngày đã qua · đọc lúc ${dy.meta.time} hôm nay (${fd(today)})"`,
            !c.prev && !c.next && !c.today && c.stamp === `Ngày đã qua · đọc lúc ${dy.meta.time} hôm nay (${fd(today)})`, J(c));
        const kp = await readKpis(P), head = await readHead(P, '#hd-people-table'), pr = await readPeople(P), pw = peopleWant(dy, dy.people);
        check(`${tag} ngày ${fd(y)}: 7 ô số (không có "Đang trực tuyến") = summary của ngày đó; bảng: cột "Hoạt động cuối", không chấm trạng thái, ô = payload`,
            J(kp) === J(kpiWant(dy)) && kp.length === 7 && J(head) === J(HEAD_PAST) && J(pr) === J(pw) && pr.every((r) => r.dot === null),
            `${firstDiff(kp, kpiWant(dy))} ${J(head)} ${firstDiff(pr, pw)}`);
        const dh = await readHead(P, '#hd-dept-table');
        check(`${tag} ngày đã qua: bảng bộ phận không có cột "Trực tuyến"`, J(dh) === J(['Bộ phận', 'Người', 'Làm việc', 'Thao tác']), J(dh));
        const ch = await P.evaluate(() => window.Chart?.getChart(document.getElementById('hd-chart'))?.data.datasets[0].data);
        check(`${tag} biểu đồ ngày ${fd(y)} = hourly của ngày đó`, J(ch) === J(chartWant(dy).sets[0][3]), J(ch));
        rec.clear();
        await P.click('#hd-next');
        await ready(P, BADGE_TODAY(m0));
        c = await ctlState(P);
        check(`${tag} ▶ → về hôm nay: get_day không tham số, URL #/hoat-dong, ▶ + "Hôm nay" khoá lại`,
            sameArgs(rec.of(DAY), [{}]) && c.hash === '#/hoat-dong' && c.next && c.today && c.v === today, `${J(rec.of(DAY))} ${J(c)}`);
        rec.clear();
        const d20 = shiftDay(today, -7);
        await P.fill('#hd-date', d20);
        await ready(P, BADGE_DAY(d20));
        const dd = (await post(P, viewer, DAY, { date: d20 })).j.message;
        check(`${tag} ô chọn ngày → ${fd(d20)}: get_day {date:"${d20}"}, URL ?d=${d20}, ${dd.events.length} sự kiện = API`,
            sameArgs(rec.of(DAY), [{ date: d20 }]) && (await hashOf(P)) === `#/hoat-dong?d=${d20}` && (await readFeed(P)).rows.length === dd.events.length,
            `${J(rec.of(DAY))} ${await hashOf(P)}`);
        rec.clear();
        await P.click('#hd-today');
        await ready(P, BADGE_TODAY(m0));
        check(`${tag} "Hôm nay" → get_day không tham số, URL #/hoat-dong`, sameArgs(rec.of(DAY), [{}]) && (await hashOf(P)) === '#/hoat-dong', J(rec.of(DAY)));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}

// ── Mở bằng URL ?d= ──
if (on('url')) {
    console.log('\n— Mở bằng URL ?d=');
    const probe = await (await ctxOf(1366)).newPage();
    const d0 = (await post(probe, viewer, DAY)).j.message, m0 = d0.meta, today = m0.server_now.slice(0, 10);
    await probe.context().close();
    const empty = shiftDay(today, -2), future = shiftDay(today, 35), old = shiftDay(today, -118);
    const allow417 = (s) => /\b417\b/.test(s);
    // Ngày trống
    {
        const { page: P, rec, errors } = await open(1366, viewer, `/hoat-dong?d=${empty}`);
        const tag = `[URL ?d=${empty}]`;
        try {
            await ready(P, BADGE_DAY(empty));
            const de = (await post(P, viewer, DAY, { date: empty })).j.message;
            check(`${tag} ngày không có hoạt động: get_day {date}, ô số = 0, biểu đồ "Chưa có thao tác nào trong ngày", dòng sự kiện "Ngày này không có hoạt động nào", bảng vẫn đủ ${de.people.length} người`,
                sameArgs(rec.of(DAY), [{ date: empty }]) && de.summary.actions === 0 && J(await readKpis(P)) === J(kpiWant(de))
                && (await txt(P, '#hd-chart-wrap')).includes('Chưa có thao tác nào trong ngày') && (await txt(P, '#hd-feed-body')).includes('Ngày này không có hoạt động nào')
                && (await readPeople(P)).length === de.people.length, `${J(rec.of(DAY))} ${await txt(P, '#hd-chart-wrap')}`);
        } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
        await done(P, tag, errors);
    }
    // Tương lai / quá 90 ngày
    for (const [day, msg] of [[future, 'Chưa có hoạt động của ngày trong tương lai.'],
        [old, 'Chỉ xem được 90 ngày gần nhất (ERPNext tự dọn nhật ký đăng nhập / trang xem sau 90 ngày).']]) {
        const { page: P, rec, errors } = await open(1366, viewer, `/hoat-dong?d=${day}`, { allow: allow417 });
        const tag = `[URL ?d=${day}]`;
        try {
            await until(P, () => document.getElementById('hd-back-today'), null, 15000, 'thẻ lỗi');
            const body = await txt(P, '#hd-body'), c = await ctlState(P);
            check(`${tag} máy chủ từ chối (417): thẻ lỗi "Không tải được hoạt động nhân viên — ${msg}", nút "Về hôm nay", "Hôm nay" mở, không còn khung chờ`,
                body.includes('Không tải được hoạt động nhân viên') && body.includes(msg) && (await txt(P, '#hd-back-today')) === 'Về hôm nay' && !c.today
                && !(await P.$('#hd-body .bc-skeleton')) && sameArgs(rec.of(DAY), [{ date: day }]), `${body} ${J(c)}`);
            rec.clear();
            await P.click('#hd-back-today');
            await ready(P, BADGE_TODAY(m0));
            check(`${tag} bấm "Về hôm nay" → get_day không tham số, URL #/hoat-dong, đủ 8 ô số`,
                sameArgs(rec.of(DAY), [{}]) && (await hashOf(P)) === '#/hoat-dong' && (await readKpis(P)).length === 8, J(rec.of(DAY)));
        } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
        await done(P, tag, errors);
    }
    // Ngày nhỏ nhất
    {
        const { page: P, rec, errors } = await open(1366, viewer, `/hoat-dong?d=${m0.min_date}`);
        const tag = `[URL ?d=${m0.min_date} (ngày nhỏ nhất)]`;
        try {
            await ready(P, BADGE_DAY(m0.min_date));
            const c = await ctlState(P);
            check(`${tag} mở được, ◀ khoá (không lùi quá 90 ngày), ▶ mở`, c.prev && !c.next && c.v === m0.min_date && sameArgs(rec.of(DAY), [{ date: m0.min_date }]), J(c));
        } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
        await done(P, tag, errors);
    }
    // Sai dạng / ngày không có thật
    for (const q of ['xyz', '2026-02-30', `${today}x`]) {
        const { page: P, rec, errors } = await open(1366, viewer, `/hoat-dong?d=${encodeURIComponent(q)}`);
        const tag = `[URL ?d=${q}]`;
        try {
            await ready(P, BADGE_TODAY(m0));
            check(`${tag} ngày sai → xem hôm nay: get_day không tham số, URL sửa về #/hoat-dong`,
                sameArgs(rec.of(DAY), [{}]) && (await hashOf(P)) === '#/hoat-dong', `${J(rec.of(DAY))} ${await hashOf(P)}`);
        } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
        await done(P, tag, errors);
    }
}

// ── Làm mới ──
if (on('refresh')) {
    console.log('\n— ↻ của trang và ↻ của khung');
    const probe = await (await ctxOf(1366)).newPage();
    const m0 = (await post(probe, viewer, DAY)).j.message.meta, today = m0.server_now.slice(0, 10), y = shiftDay(today, -1);
    await probe.context().close();
    const { page: P, rec, errors } = await open(1366, viewer, `/hoat-dong?d=${y}`);
    const tag = '[làm mới]';
    try {
        await ready(P, BADGE_DAY(y));
        rec.clear();
        await P.click('#hd-refresh');
        await ready(P, BADGE_DAY(y));
        check(`${tag} ↻ của trang (ngày ${fd(y)}) → get_day {date:"${y}", refresh:1}`, sameArgs(rec.of(DAY), [{ date: y, refresh: '1' }]), J(rec.of(DAY)));
        rec.clear();
        await P.click('#bc-btn-refresh');
        await untilNode(() => rec.of(DAY).length >= 1);
        await ready(P, BADGE_DAY(y));
        check(`${tag} ↻ trên khung → get_day {date:"${y}", refresh:1}, vẫn ở ngày ${fd(y)} (URL giữ ?d=)`,
            sameArgs(rec.of(DAY), [{ date: y, refresh: '1' }]) && (await hashOf(P)) === `#/hoat-dong?d=${y}`, `${J(rec.of(DAY))} ${await hashOf(P)}`);
        await P.click('#hd-today');
        await ready(P, BADGE_TODAY(m0));
        rec.clear();
        await P.click('#hd-refresh');
        await ready(P, BADGE_TODAY(m0));
        check(`${tag} ↻ của trang (hôm nay) → get_day {refresh:1}`, sameArgs(rec.of(DAY), [{ refresh: '1' }]), J(rec.of(DAY)));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}

// ── Đi rồi về ──
if (on('back')) {
    console.log('\n— Lọc bộ phận, tìm tên, mở thêm sự kiện rồi đi và về');
    const { page: P, errors } = await open(1366, viewer, '/hoat-dong');
    const tag = '[đi rồi về]';
    try {
        const m0 = (await post(P, viewer, DAY)).j.message.meta;
        const dang = () => P.evaluate(() => [document.querySelector('#hd-chips [aria-pressed="true"]')?.getAttribute('data-hd-dept'), document.getElementById('hd-q')?.value,
            document.querySelectorAll('#hd-people-table tbody tr').length, document.querySelectorAll('#hd-feed-body li').length]);
        await ready(P, BADGE_TODAY(m0));
        const goc = await dang();
        await P.click('#hd-chips [data-hd-dept="Kinh doanh"]');
        await P.fill('#hd-q', 'nhan');
        await P.click('#hd-feed-more');
        const chon = await dang();
        const roi = async () => { await P.click('#bc-sidebar a[data-route="/thang"]'); await until(P, () => !!document.querySelector('#th-wrap canvas'), null, 20000, 'màn Theo tháng'); };
        const ve = {};
        for (const [ten, viec] of [['Quay lại', async () => { await roi(); await P.goBack(); }], ['tải lại trang', () => P.reload()],
            ['↻ trên khung', async () => { await P.evaluate(() => { document.getElementById('hd-kpis').remove(); }); await P.click('#bc-btn-refresh'); }]]) {
            await viec();
            await ready(P, BADGE_TODAY(m0));
            ve[ten] = await dang();
        }
        check(`${tag} Quay lại, tải lại trang, ↻: còn đúng bộ phận, chữ đang tìm, các sự kiện đã mở thêm`, J(goc.slice(0, 2)) === J(['', '']) && J(chon.slice(0, 2)) === J(['Kinh doanh', 'nhan'])
            && chon[2] < goc[2] && chon[3] > goc[3] && Object.values(ve).every((v) => J(v) === J(chon)), J([goc, chon, ve]));
        await P.fill('#hd-q', 'an');
        const yDoc = await P.evaluate(() => { scrollTo(0, (document.documentElement.scrollHeight - innerHeight) / 2); return Math.round(scrollY); });
        await roi();
        await P.goBack();
        await ready(P, BADGE_TODAY(m0));
        const choDoc = await until(P, (y) => Math.abs(scrollY - y) < 3, yDoc, 10000, 'chỗ đang đọc').then(() => true, () => false);
        check(`${tag} vừa gõ chữ khác vào ô tìm rồi cuộn xuống ${yDoc}px, đi và Quay lại: còn chữ vừa gõ, đúng chỗ đang đọc`, yDoc > 300 && choDoc && (await dang())[1] === 'an',
            J([yDoc, await P.evaluate(() => scrollY), await dang()]));
        // Tải lại trang, số đã hiện mà thư viện biểu đồ còn đang về (trang còn giữ chỗ): bấm gì cũng phải như lúc đã tải xong
        const dau = (s) => P.evaluate((x) => Math.round(document.querySelector(x).getBoundingClientRect().top), s);
        const yenTrang = () => P.evaluate(async () => { for (let y = -1, n = 0; n < 15; n = scrollY === y ? n + 1 : 0) { y = scrollY; await new Promise((r) => { requestAnimationFrame(r); }); } });
        const bam = async (nut, tren, moc) => {
            const kq = [];
            for (const cho of [false, true]) {
                await roi();
                await P.click('#bc-sidebar a[data-route="/hoat-dong"]');
                await ready(P, BADGE_TODAY(m0));
                await yenTrang();
                await P.evaluate(([s, t]) => { const e = [...document.querySelectorAll(s)].pop(); scrollBy(0, e.getBoundingClientRect().top - t); }, [nut, tren]);
                await sleep(100);
                let tha = () => {};
                if (cho) {
                    const giu = new Promise((r) => { tha = r; });
                    await P.route(/chart\.umd/, async (r) => { await giu; await r.fallback(); });
                    await P.reload();
                    await until(P, ([s, t]) => { const e = [...document.querySelectorAll(s)].pop(); return e && Math.abs(e.getBoundingClientRect().top - t) < 3 && document.querySelector('.bc-giu-cho'); }, [nut, tren], 20000, 'giữ đúng chỗ');
                }
                const truoc = await dau(moc);
                const [x, z] = await P.evaluate((s) => { const r = [...document.querySelectorAll(s)].pop().getBoundingClientRect(); return [r.left + Math.min(20, r.width / 2), r.top + r.height / 2]; }, nut);
                await P.mouse.click(x, z);
                await sleep(300);
                await yenTrang();
                kq.push([truoc, await dau(moc), await P.evaluate(() => document.querySelectorAll('#hd-feed-body li').length), await P.evaluate(() => !!document.querySelector('.bc-giu-cho'))]);
                tha();
                await until(P, () => !document.querySelector('.bc-giu-cho'), null, 5000, 'buông chỗ');
                await yenTrang();
                kq[kq.length - 1].push(await dau(moc));
                if (cho) await P.unroute(/chart\.umd/);
            }
            return kq;
        };
        const dongDuc = async (r) => { const j = await (await r.fetch()).json(); j.message.events = Array.from({ length: 4 }, () => j.message.events).flat(); await r.fulfill({ json: j }); };
        await P.route(/hoat_dong\.get_day/, dongDuc);   // hơn 100 sự kiện: bấm xong nút vẫn còn, nằm dưới 50 dòng vừa mở
        const them = await bam('#hd-feed-more', 500, '#hd-feed-body li:nth-child(50)');
        await P.unroute(/hoat_dong\.get_day/);
        check(`${tag} tải lại trang, biểu đồ chưa về đã bấm "Xem thêm": dòng cuối đang xem đứng yên, dòng mới hiện ngay dưới nó, như lúc đã tải xong`,
            them.every(([a, b, , , c]) => Math.abs(a - b) < 3 && Math.abs(a - c) < 3) && J(them.map((x) => x[3])) === J([false, true]) && them.every((x) => x[2] === 100), J(them));
        const phan = await bam('#hd-dept-table tbody tr', 300, '#hd-people');
        check(`${tag} … bấm một bộ phận ở bảng Theo bộ phận: trang trượt lên đầu bảng Nhân viên đã lọc, như lúc đã tải xong`,
            Math.abs(phan[0][1] - phan[1][1]) < 3 && Math.abs(phan[0][4] - phan[1][4]) < 3 && phan[1][0] < -100 && phan[1][1] >= 0 && phan[1][1] < 200 && J(phan.map((x) => x[3])) === J([false, true]), J(phan));
        await P.click('#hd-chips [data-hd-dept="Kinh doanh"]');
        await P.fill('#hd-q', 'nhan');
        const y = shiftDay(m0.server_now.slice(0, 10), -1);
        await P.click('#hd-prev');
        await ready(P, BADGE_DAY(y));
        await roi();
        await P.goBack();
        await ready(P, BADGE_DAY(y));
        const ngay = [await hashOf(P), (await dang()).slice(0, 2)];
        check(`${tag} đang xem ngày ${fd(y)}: Quay lại vẫn là ngày đó, vẫn đang lọc`, J(ngay) === J([`#/hoat-dong?d=${y}`, ['Kinh doanh', 'nhan']]), J(ngay));
        await P.click('#bc-sidebar a[data-route="/hoat-dong"]');
        await ready(P, BADGE_TODAY(m0));
        await P.click('#hd-prev');
        await ready(P, BADGE_DAY(y));
        await P.fill('#hd-q', 'an');
        const trung = [];
        for (const [buoc, chu] of [[-1, 'nhan'], [1, 'an']]) {
            await P.evaluate((n) => history.go(n), buoc);
            await until(P, (c) => document.getElementById('hd-q')?.value === c, chu, 4000, 'bộ lọc').catch(() => {});
            await ready(P, BADGE_DAY(y));
            trung.push([await hashOf(P), ...(await dang()).slice(0, 2)]);
        }
        check(`${tag} … bấm lại mục menu rồi lùi về đúng ngày đó (hai lần xem cùng địa chỉ), lọc khác đi: Quay lại, Tiến đều hiện đúng bộ lọc của lần đó`,
            J(trung) === J([[`#/hoat-dong?d=${y}`, 'Kinh doanh', 'nhan'], [`#/hoat-dong?d=${y}`, '', 'an']]), J(trung));
        await roi();
        await P.click('#bc-sidebar a[data-route="/hoat-dong"]');
        await ready(P, BADGE_TODAY(m0));
        check(`${tag} mở lại từ menu: hôm nay, không lọc gì`, J(await dang()) === J(goc), J([await dang(), goc]));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}

// ── Tự làm mới 60 giây (đồng hồ giả) ──
if (on('auto')) {
    console.log('\n— Tự làm mới 60 giây');
    const allow = (s) => /\b500\b/.test(s);
    const { page: P, rec, errors } = await open(1366, viewer, '/hoat-dong', { allow });
    const tag = '[tự làm mới]';
    try {
        // refresh=1: mốc so = DB lúc này (lượt ẩn mảng trước đó có thể đã thêm dòng Version mà cache theo phút chưa biết)
        const d0 = (await post(P, viewer, DAY, { refresh: 1 })).j.message, m0 = d0.meta;
        await ready(P, BADGE_TODAY(m0));
        await P.clock.pauseAt(new Date((await P.evaluate(() => Date.now())) + 200));
        await P.click('#hd-refresh');          // nhịp đếm về 60 từ lượt đọc này
        await ready(P, BADGE_TODAY(m0));
        await P.evaluate(() => { document.getElementById('hd-kpis').__mark = 1; });
        rec.clear();
        await P.clock.runFor(59_000);
        await sleep(400);
        check(`${tag} 59 giây sau lượt đọc: chưa gọi lại`, rec.of(DAY).length === 0, J(rec.of(DAY)));
        await P.clock.runFor(1_000);
        const got1 = await untilNode(() => rec.of(DAY).length >= 1);
        await until(P, () => !document.getElementById('hd-refresh').classList.contains('bc-hd-busy'), null, 5000, 'hết quay');
        await sleep(200);
        check(`${tag} giây thứ 60: tự gọi get_day đúng 1 lần, không refresh, không date`, got1 && sameArgs(rec.of(DAY), [{}]), J(rec.of(DAY)));
        check(`${tag} số không đổi → không vẽ lại (giữ nguyên khối ô số)`, (await P.evaluate(() => document.getElementById('hd-kpis')?.__mark)) === 1);
        // Số đổi → vẽ lại, giữ sắp xếp
        await P.click('#hd-people-table th[data-key="actions"]');
        const sorted0 = await P.evaluate(() => [document.querySelector('#hd-people-table th.bc-sorted')?.getAttribute('data-key'),
            document.querySelector('#hd-people-table th.bc-sorted .bc-sort-ico')?.textContent]);
        const top = [...d0.people].sort((a, b) => b.actions - a.actions)[0];
        await P.click('#hd-chips [data-hd-dept="Kinh doanh"]');
        const kdSort = await P.evaluate(() => [document.querySelector('#hd-people-table th.bc-sorted')?.getAttribute('data-key'),
            [...document.querySelectorAll('#hd-people-table tbody tr td:nth-child(5) .bc-hd-m')].map((x) => Number(x.textContent.trim().replace(/\./g, '')))]);
        await P.click('#hd-chips [data-hd-dept=""]');
        check(`${tag} đã sắp xếp theo "Thao tác" rồi lọc chip "Kinh doanh" → vẫn sắp xếp (giảm dần)`,
            kdSort[0] === 'actions' && kdSort[1].length > 1 && kdSort[1].every((v, i, a) => !i || a[i - 1] >= v)
            && (await P.evaluate(() => document.querySelector('#hd-people-table th.bc-sorted')?.getAttribute('data-key'))) === 'actions', J(kdSort));
        await P.route(`**/api/method/${DAY}`, async (route) => {
            const j = await (await route.fetch()).json();
            j.message.summary.actions += 100;
            await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(j) });
        });
        await P.focus('#hd-q');
        await P.keyboard.type('nhan');          // đang gõ ô tìm đúng lúc tự làm mới
        const typed = d0.people.filter((p) => p.employee_name.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().includes('nhan'));
        // … rồi cuộn xuống đọc: ô tìm ra khỏi màn hình, con trỏ còn ở trong ô
        const doc = await P.evaluate(() => { window.scrollBy(0, document.getElementById('hd-q').getBoundingClientRect().bottom + 40); return [Math.round(window.scrollY), document.getElementById('hd-q').getBoundingClientRect().bottom < 0]; });
        rec.clear();
        await P.clock.runFor(60_000);
        await untilNode(() => rec.of(DAY).length >= 1);
        await until(P, (v) => document.querySelectorAll('#hd-kpis .bc-stat-value')[2]?.textContent.trim() === v, N(d0.summary.actions + 100), 8000, 'số mới');
        const after = await P.evaluate(() => [document.querySelector('#hd-people-table th.bc-sorted')?.getAttribute('data-key'),
            document.querySelector('#hd-people-table th.bc-sorted .bc-sort-ico')?.textContent,
            document.querySelector('#hd-people-table tbody tr .bc-hd-pbtn')?.textContent]);
        check(`${tag} số đổi (thao tác ${N(d0.summary.actions)} → ${N(d0.summary.actions + 100)}) → vẽ lại ô số, bảng nhân viên giữ sắp xếp theo "Thao tác" ${sorted0[1]} (đầu bảng ${top.employee_name})`,
            sorted0[0] === 'actions' && J(after) === J([...sorted0, top.employee_name]), `${J(sorted0)} → ${J(after)}`);
        const foc = await P.evaluate(() => [document.activeElement?.id, document.getElementById('hd-q')?.value, document.getElementById('hd-q')?.selectionStart]), docSau = await P.evaluate(() => Math.round(window.scrollY));
        check(`${tag} đang gõ ô tìm lúc vẽ lại → giữ chữ đã gõ, tiêu điểm + con trỏ; bảng vẫn lọc (${typed.length} người); đã cuộn xuống đọc (${doc[0]}px) thì trang không bị kéo lên ô tìm`,
            J(foc) === J(['hd-q', 'nhan', 4]) && (await readPeople(P)).length === typed.length && doc[1] && Math.abs(docSau - doc[0]) <= 2, J([foc, doc, docSau]));
        await P.fill('#hd-q', '');
        await P.evaluate(() => document.activeElement?.blur());
        await P.unroute(`**/api/method/${DAY}`);
        // Khung chi tiết đang mở mà màn tự làm mới, số lại đổi: nút tên đã bấm không còn, thay bằng nút mới giống hệt. Một người có nhiều nút như thế (bảng
        // nhân viên, từng dòng sự kiện) nên phải về đúng chỗ đã bấm
        const veNut = [], TEN = '.bc-hd-pbtn', DONG = '#hd-people-table tbody tr:nth-child(2)', SU_KIEN = '#hd-feed-list > li:nth-child(6)';
        for (const [cho, o, them] of [[DONG, 'td:nth-child(2)', 0], [SU_KIEN, TEN, 100]]) {
            if (them) await P.route(`**/api/method/${DAY}`, async (route) => { const j = await (await route.fetch()).json(); j.message.summary.actions += them; await route.fulfill({ json: j }); });
            const y0 = await P.evaluate((s) => { const e = document.querySelector(s); e.scrollIntoView({ block: 'center' }); e.__cu = 1; return Math.round(window.scrollY); }, `${cho} ${TEN}`);
            await P.click(`${cho} ${o}`);
            await until(P, () => document.querySelector('#bc-modal-mount.bc-show .bc-hd-panel'), null, 5000, 'khung chi tiết');
            const trong = () => P.evaluate(() => !!document.activeElement.closest('.bc-modal-content')), luc = [await trong()];
            await P.clock.runFor(60_000);
            await until(P, (v) => document.querySelectorAll('#hd-kpis .bc-stat-value')[2]?.textContent.trim() === v, N(d0.summary.actions + them), 8000, 'số mới');
            luc.push(await trong());
            await P.keyboard.press('Escape');
            veNut.push([...luc, ...await P.evaluate(([s, y]) => { const e = document.querySelector(s); return [e.__cu === undefined, document.activeElement === e, Math.round(window.scrollY) === y]; }, [`${cho} ${TEN}`, y0])]);
        }
        await P.unroute(`**/api/method/${DAY}`);
        check(`${tag} đang mở khung chi tiết thì màn vẽ lại: tiêu điểm vẫn trong khung; đóng khung thì về nút tên mới ở đúng chỗ đã bấm (dòng của bảng, dòng sự kiện), trang đứng yên`,
            J(veNut) === J([1, 2].map(() => [true, true, true, true, true])), J(veNut));
        // Lỗi khi tự làm mới → giữ số, báo ở dòng cập nhật
        await P.route(`**/api/method/${DAY}`, fail500);
        rec.clear();
        await P.clock.runFor(60_000);
        await untilNode(() => rec.of(DAY).length >= 1);
        await until(P, () => /^Chưa làm mới được/.test(document.getElementById('hd-stamp')?.textContent || ''), null, 8000, 'dòng lỗi');
        check(`${tag} tự làm mới lỗi 500 → giữ số đang hiện, dòng cập nhật nói rõ số đang hiện là của lúc ${m0.time}`,
            (await txt(P, '#hd-stamp')) === `Chưa làm mới được, đang hiện số lúc ${m0.time}. Sẽ thử lại sau.` && (await readKpis(P)).length === 8 && (await readPeople(P)).length === d0.people.length,
            await txt(P, '#hd-stamp'));
        await P.unroute(`**/api/method/${DAY}`);
        // Tab ẩn
        await P.evaluate(() => {
            Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
            Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
            document.dispatchEvent(new Event('visibilitychange'));
        });
        rec.clear();
        await P.clock.runFor(130_000);
        await sleep(400);
        check(`${tag} tab ẩn: 130 giây không gọi get_day`, rec.of(DAY).length === 0, J(rec.of(DAY)));
        await P.evaluate(() => {
            Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });
            Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
            document.dispatchEvent(new Event('visibilitychange'));
        });
        await P.clock.runFor(61_000);
        await untilNode(() => rec.of(DAY).length >= 1);
        await sleep(300);
        check(`${tag} tab hiện lại → trong 61 giây gọi lại đúng 1 lần`, rec.of(DAY).length === 1, J(rec.of(DAY)));
        await until(P, () => !document.getElementById('hd-refresh').classList.contains('bc-hd-busy'), null, 5000, 'hết quay');
        // Ngày đã qua
        const y = shiftDay(m0.server_now.slice(0, 10), -1);
        await P.click('#hd-prev');
        await ready(P, BADGE_DAY(y));
        rec.clear();
        await P.clock.runFor(130_000);
        await sleep(400);
        check(`${tag} đang xem ngày đã qua: 130 giây không tự gọi get_day`, rec.of(DAY).length === 0, J(rec.of(DAY)));
        // Rời màn
        await P.click('#hd-today');
        await ready(P, BADGE_TODAY(m0));
        await P.evaluate(() => { location.hash = '#/thoi-gian-thuc'; });
        await until(P, () => location.hash === '#/thoi-gian-thuc' && !document.getElementById('hd-body'), null, 10000, 'màn khác');
        rec.clear();
        await P.clock.runFor(130_000);
        await sleep(400);
        check(`${tag} đã rời sang màn khác: không gọi get_day nữa`, rec.of(DAY).length === 0, J(rec.of(DAY)));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}

// ── Lỗi API / phản hồi muộn / Chart.js không tải được ──
if (on('errors')) console.log('\n— get_day lỗi 500, phản hồi cũ về muộn, Chart.js không tải được');
if (on('errors')) {
    const allow = (s) => /\b500\b/.test(s);
    const { page: P, rec, errors } = await open(1366, viewer, '/hoat-dong', { allow, before: (pg) => pg.route(`**/api/method/${DAY}`, fail500) });
    const tag = '[get_day lỗi 500]';
    try {
        await until(P, () => document.querySelector('#hd-body [data-thu-lai]'), null, 15000, 'thẻ lỗi');
        const body = await txt(P, '#hd-body');
        check(`${tag} thẻ lỗi "Không tải được hoạt động nhân viên" + lời máy chủ + nút "Thử lại", không còn khung chờ`,
            body.includes('Không tải được hoạt động nhân viên') && body.includes('Máy chủ hỏng thử') && (await txt(P, '#hd-body [data-thu-lai]')) === 'Thử lại'
            && !(await P.$('#hd-back-today')) && !(await P.$('#hd-body .bc-skeleton')), body);
        await P.unroute(`**/api/method/${DAY}`);
        const m0 = (await post(P, viewer, DAY)).j.message.meta;
        rec.clear();
        await P.click('#hd-body [data-thu-lai]');
        await ready(P, BADGE_TODAY(m0)).catch(() => null);   // không về được → mục dưới đỏ đúng nhãn
        check(`${tag} bấm "Thử lại" → get_day không tham số, hiện đủ 8 ô số`, sameArgs(rec.of(DAY), [{}]) && (await readKpis(P)).length === 8, J(rec.of(DAY)));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}
if (on('errors')) {
    const { page: P, errors } = await open(1366, viewer, '/hoat-dong');
    const tag = '[phản hồi cũ về muộn]';
    try {
        const d0 = (await post(P, viewer, DAY)).j.message, m0 = d0.meta, y = shiftDay(m0.server_now.slice(0, 10), -1);
        await ready(P, BADGE_TODAY(m0));
        let release;
        const gate = new Promise((r) => { release = r; });
        let held = 0;
        await P.route(`**/api/method/${DAY}`, async (route) => {
            if (!(route.request().postData() || '').includes('date=')) return route.continue();
            held += 1;
            const resp = await route.fetch();       // máy chủ trả số của ngày cũ NGAY…
            const b = await resp.body();
            await gate;                              // …đường truyền giao muộn
            await route.fulfill({ response: resp, body: b }).catch(() => {});
        });
        await P.click('#hd-prev');                   // ngày trước: đang bay (giữ lại)
        await until(P, () => !document.getElementById('hd-today').disabled, null, 5000, 'nút Hôm nay mở');
        await P.click('#hd-today');                  // hôm nay: về trước
        await ready(P, BADGE_TODAY(m0));
        release();
        await sleep(1200);
        const c = await ctlState(P);
        check(`${tag} ◀ (chậm) rồi "Hôm nay" (nhanh): phản hồi ngày ${fd(y)} về sau bị bỏ — vẫn 8 ô số của hôm nay, nhãn "Hôm nay · ${m0.time}", URL #/hoat-dong`,
            held === 1 && J(await readKpis(P)) === J(kpiWant(d0)) && c.badge === BADGE_TODAY(m0) && c.hash === '#/hoat-dong' && c.v === m0.server_now.slice(0, 10),
            `${held} ${J(c)}`);
        const p1 = d0.people[0];
        await P.click(`#hd-people-table .bc-hd-pbtn[data-hd-uid="${p1.uid}"]`);
        await until(P, () => document.querySelector('#bc-modal-mount.bc-show .bc-hd-panel'), null, 5000, 'khung chi tiết');
        const pn = await readPanel(P);
        check(`${tag} khung chi tiết mở sau đó vẫn là số hôm nay (dòng trạng thái "${STATUS[st(p1)]}")`, J(pn?.facts) === J(panelWant(d0, p1).facts), J(pn?.facts));
        await P.unroute(`**/api/method/${DAY}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}
if (on('errors')) {
    const allow = (s) => /chart\.umd|ERR_FAILED|Không tải được https/.test(s), CHART = /chart\.umd/;
    const { page: P, rec, errors } = await open(1366, viewer, '/hoat-dong', { allow, before: (pg) => pg.route(CHART, (r) => r.abort()) });
    const tag = '[Chart.js không tải được]';
    try {
        const d0 = (await post(P, viewer, DAY)).j.message;
        await until(P, () => /Không tải được biểu đồ/.test(document.getElementById('hd-body')?.textContent || ''), null, 20000, 'báo lỗi biểu đồ').catch(() => null);
        check(`${tag} chỉ khung biểu đồ báo "Không tải được biểu đồ"; ô số, bảng nhân viên, dòng sự kiện vẫn đủ`,
            (await txt(P, '#hd-chart-wrap')).includes('Không tải được biểu đồ') && J(await readKpis(P)) === J(kpiWant(d0))
            && (await readPeople(P)).length === d0.people.length && (await readFeed(P)).rows.length === 50, await txt(P, '#hd-chart-wrap'));
        // Đang lọc, đang tìm, màn đã tự làm mới một lần mà số không đổi, rồi mới bấm Thử lại ở khung biểu đồ
        await P.click('#hd-chips [data-hd-dept="Kinh doanh"]');
        await P.fill('#hd-q', 'a');
        const loc = () => P.evaluate(() => [document.querySelector('#hd-chips [aria-pressed="true"]')?.getAttribute('data-hd-dept'), document.getElementById('hd-q')?.value,
            document.querySelectorAll('#hd-people-table tbody tr').length]);
        const truoc = await loc(), lan = rec.of(DAY).length;
        await P.evaluate(() => { document.getElementById('hd-kpis').__mark = 1; });
        await P.clock.runFor(61_000);
        await untilNode(() => rec.of(DAY).length > lan);
        await until(P, () => !document.getElementById('hd-refresh').classList.contains('bc-hd-busy'), null, 5000, 'hết quay');
        await P.unroute(CHART);
        rec.clear();
        await P.click('#hd-chart-wrap [data-thu-lai]');
        const cot = () => P.evaluate(() => window.Chart?.getChart(document.getElementById('hd-chart'))?.data.datasets[0].data.reduce((a, b) => a + b, 0));
        await until(P, () => window.Chart?.getChart(document.getElementById('hd-chart')), null, 15000, 'biểu đồ').catch(() => null);
        check(`${tag} bấm "Thử lại" ở khung đó: biểu đồ hiện; bộ phận đang lọc, chữ đang tìm còn nguyên, không đọc lại số`,
            await cot() === d0.hourly.reduce((a, b) => a + b, 0) && await P.evaluate(() => document.getElementById('hd-kpis')?.__mark === 1)
            && truoc[0] === 'Kinh doanh' && truoc[1] === 'a' && truoc[2] > 0 && J(await loc()) === J(truoc) && !rec.of(DAY).length, J([truoc, await loc(), rec.of(DAY)]));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}

// ── Khối thời gian thực: lỗi / chậm / 403 ──
if (on('liveerr')) console.log('\n— Khối thời gian thực: get_live lỗi, get_snapshot lỗi, get_live chậm, 403');
if (on('liveerr')) {
    const allow = (s) => /\b500\b/.test(s);
    const { page: P, errors } = await open(1366, viewer, '/thoi-gian-thuc', { allow, before: (pg) => pg.route(`**/api/method/${LIVE}`, fail500) });
    const tag = '[get_live lỗi 500]';
    try {
        await until(P, () => document.querySelector('#lv-hd-people .bc-empty') && (document.getElementById('lv-sales')?.textContent || '—').trim() !== '—',
            null, 15000, 'thẻ lỗi khối');
        check(`${tag} khối báo "Không tải được hoạt động nhân viên" + "Lỗi tải hoạt động nhân viên — thử lại sau"; số thời gian thực vẫn hiện`,
            (await txt(P, '#lv-hd-people')).includes('Không tải được hoạt động nhân viên') && (await txt(P, '#lv-hd-note')) === 'Lỗi tải hoạt động nhân viên — thử lại sau'
            && (await P.$$('#lv-kpis .bc-lv-kpi')).length === 6, await txt(P, '#lv-hd'));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}
if (on('liveerr')) {
    const allow = (s) => /\b500\b/.test(s);
    const { page: P, errors } = await open(1366, viewer, '/thoi-gian-thuc', { allow, before: (pg) => pg.route(`**/api/method/${SNAP}`, fail500) });
    const tag = '[get_snapshot lỗi 500]';
    try {
        await until(P, () => document.querySelectorAll('#lv-hd .bc-hd-p').length > 0 && document.querySelector('#lv-kpis .bc-empty'), null, 15000, 'khối nhân viên');
        const h = (await post(P, viewer, LIVE)).j.message;
        check(`${tag} số thời gian thực báo lỗi, khối nhân viên vẫn đủ ${h.people.length} người + ${h.events.length} thao tác`,
            (await P.$$('#lv-hd .bc-hd-p')).length === h.people.length && (await P.$$('#lv-hd-feed li')).length === h.events.length);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}
if (on('liveerr')) {
    let release;
    const gate = new Promise((r) => { release = r; });
    const { page: P, errors } = await open(1366, viewer, '/thoi-gian-thuc', { before: (pg) => pg.route(`**/api/method/${LIVE}`, async (route) => {
        const resp = await route.fetch(); const b = await resp.body(); await gate; await route.fulfill({ response: resp, body: b }).catch(() => {});
    }) });
    const tag = '[get_live chậm]';
    try {
        await until(P, () => (document.getElementById('lv-sales')?.textContent || '—').trim() !== '—', null, 15000, 'số thời gian thực');
        check(`${tag} số thời gian thực hiện trước, khối nhân viên còn khung chờ`, !!(await P.$('#lv-hd-people .bc-skeleton')) && (await P.$$('#lv-hd .bc-hd-p')).length === 0);
        release();
        await liveReady(P);
        check(`${tag} get_live về → khối có người`, (await P.$$('#lv-hd .bc-hd-p')).length > 0);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}
if (on('liveerr')) {
    // Máy chủ chậm hơn nhịp 60 giây: lượt get_live trước còn treo thì nhịp kế gọi lượt mới. Lượt cũ lấy số NGAY nhưng giao
    // muộn (sau lượt mới) → phải bị bỏ, không đè số mới.
    let n = 0, release;
    const gate = new Promise((r) => { release = r; });
    const { page: P, errors } = await open(1366, viewer, '/thoi-gian-thuc', { before: (pg) => pg.route(`**/api/method/${LIVE}`, async (route) => {
        const k = ++n;
        const j = await (await route.fetch()).json();
        if (k >= 2) j.message.summary.online = k === 2 ? 900 : 901;
        if (k === 2) await gate;
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(j) }).catch(() => {});
    }) });
    const tag = '[get_live phản hồi cũ về muộn]';
    try {
        await liveReady(P);
        await P.clock.runFor(61_000);
        const two = await untilNode(() => n >= 2);
        await P.clock.runFor(60_000);
        const three = await untilNode(() => n >= 3);
        await until(P, () => document.getElementById('lv-hd-online')?.textContent.trim() === '901', null, 8000, 'số của lượt mới').catch(() => null);
        const mid = await txt(P, '#lv-hd-online');
        release();
        await sleep(1000);
        check(`${tag} lượt trước còn treo tới nhịp kế: lượt mới về trước → vẽ số mới; lượt cũ về sau → bị bỏ, không đè`,
            two && three && mid === '901' && (await txt(P, '#lv-hd-online')) === '901', `${n} lượt · ${mid} → ${await txt(P, '#lv-hd-online')}`);
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}
if (on('liveerr')) {
    const allow = (s) => /\b403\b/.test(s);
    const { page: P, rec, errors } = await open(1366, viewer, '/thoi-gian-thuc', { allow, before: (pg) => pg.route(`**/api/method/${LIVE}`, fail403) });
    const tag = '[get_live 403]';
    try {
        await until(P, () => !document.getElementById('lv-hd') && (document.getElementById('lv-sales')?.textContent || '—').trim() !== '—', null, 15000, 'bỏ khối');
        rec.clear();
        await P.clock.runFor(61_000);
        await untilNode(() => rec.of(SNAP).length >= 1);
        await sleep(500);
        check(`${tag} 403 → bỏ khối nhân viên; 61 giây sau vẫn làm mới số thời gian thực nhưng không gọi get_live nữa`,
            !(await P.$('#lv-hd')) && rec.of(SNAP).length >= 1 && rec.of(LIVE).length === 0, J(rec.log.map((x) => x.method)));
    } catch (e) { check(`${tag} kịch bản chạy hết`, false, e.message.split('\n').slice(0, 5).join(' / ')); }
    await done(P, tag, errors);
}

// ── Quản trị ẩn mảng hoat-dong ──
if (on('hidden')) {
    console.log('\n— Quản trị ẩn mảng hoat-dong');
    const allow = (s) => /\b403\b/.test(s);
    if (!msgNormal) {   // chạy riêng phần này: lấy gói 3D lúc mảng còn mở để so
        const X = await open(1366, viewer, '/thoi-gian-thuc');
        try { await liveReady(X.page); msgNormal = await post3d(X.page, ZONES); } catch { msgNormal = null; }
        await X.page.context().close();
    }
    const Lv = await open(1366, viewer, '/thoi-gian-thuc', { allow });
    const Hv = await open(1366, viewer, '/hoat-dong', { allow });
    const A = await open(1366, admin, '/thoi-gian-thuc');
    let V = null;
    try {
        await liveReady(Lv.page);
        const m0 = (await post(Hv.page, viewer, DAY)).j.message.meta;
        await ready(Hv.page, BADGE_TODAY(m0));
        await liveReady(A.page);
        const r = await setHidden(A.page, ['hoat-dong'], true);
        check('quản trị ẩn mảng hoat-dong', r.status() === 200, r.status());
        // Trang đang mở từ trước của người xem
        Lv.rec.clear();
        await Lv.page.clock.runFor(61_000);
        await until(Lv.page, () => !document.getElementById('lv-hd'), null, 10000, 'bỏ khối').catch(() => null);   // không thấy → mục dưới đỏ đúng nhãn
        Lv.rec.clear();
        await Lv.page.clock.runFor(61_000);
        await untilNode(() => Lv.rec.of(SNAP).length >= 1);
        await sleep(400);
        check('trang #/thoi-gian-thuc người xem mở từ trước: lượt làm mới kế tiếp get_live 403 → bỏ khối; sau đó không gọi get_live, số khác vẫn làm mới',
            !(await Lv.page.$('#lv-hd')) && Lv.rec.of(LIVE).length === 0 && Lv.rec.of(SNAP).length >= 1, J(Lv.rec.log.map((x) => x.method)));
        await Hv.page.clock.runFor(61_000);
        await until(Hv.page, () => document.getElementById('hd-back-today'), null, 10000, 'thẻ lỗi').catch(() => null);
        const hb = await txt(Hv.page, '#hd-body');
        check(`màn #/hoat-dong người xem mở từ trước: lượt tự làm mới 403 → thay số bằng thẻ lỗi "${HIDDEN_MSG}" (không giữ số của mảng đã ẩn)`,
            hb.includes(HIDDEN_MSG) && !(await Hv.page.$('#hd-kpis')), hb);
        // Người xem mở mới
        V = await open(1366, viewer, '/thoi-gian-thuc', { allow });
        await until(V.page, () => (document.getElementById('lv-sales')?.textContent || '—').trim() !== '—', null, 15000, 'số thời gian thực');
        await sleep(1200);
        check('người xem mở #/thoi-gian-thuc: không có khối nhân viên, không gọi get_live', !(await V.page.$('#lv-hd')) && V.rec.of(LIVE).length === 0,
            J(V.rec.log.map((x) => x.method)));
        const msg = await post3d(V.page, ZONES);
        const z = msg?.zones || {};
        const hasList = Object.values(z).some((x) => (x.lists || []).some((l) => l.title === PEOPLE_LIST));
        const n = msgNormal?.zones || {};
        const canon = (x) => J(Object.fromEntries(Object.entries({ ...x, lists: (x.lists || []).filter((l) => l.title !== PEOPLE_LIST) }).sort()));
        const sameBase = Object.keys(z).length > 0 && Object.keys(z).every((id) => n[id] && canon(n[id]) === canon(z[id]))
            && Object.keys(n).every((id) => (id in z) || n[id].title === 'Nhân viên trên ERPNext');
        check('sơ đồ 3D khi mảng ẩn: không khu nào có danh sách nhân viên, không card tối giản; số cũ của từng khu = lúc mảng mở bỏ danh sách nhân viên (danh sách chỉ được NỐI THÊM)',
            msg && !hasList && !('hd-to-dong-goi' in z) && WITH_INFO.every((id) => id in z) && msgNormal && sameBase, J(Object.keys(z)) + ' / ' + J(Object.keys(n)));
        check('người xem: menu không còn mục Hoạt động nhân viên', !(await V.page.$('a[data-route="/hoat-dong"]')) && !!(await V.page.$('a[data-route="/tet"]')));
        await V.page.evaluate(() => { location.hash = '#/hoat-dong'; });
        const toast = await until(V.page, () => !location.hash.startsWith('#/hoat-dong')
            && [...document.querySelectorAll('#bc-toast-mount .bc-toast')].map((t) => t.textContent).join(' '), null, 10000, 'thông báo');
        check(`người xem mở #/hoat-dong → bị đưa về trang đầu + thông báo "${HIDDEN_MSG}"`, String(toast).includes(HIDDEN_MSG) && !(await V.page.$('#hd-body')), toast);
        for (const [mth, a] of [[DAY, {}], [DAY, { date: shiftDay(m0.server_now.slice(0, 10), -1) }], [LIVE, {}]]) {
            const x = await post(V.page, viewer, mth, a);
            check(`người xem: ${mth}${Object.keys(a).length ? ` ${J(a)}` : ''} → 403 "${HIDDEN_MSG}"`,
                x.status === 403 && !x.j.message && serverMsgs(x.j).includes(HIDDEN_MSG), `${x.status} ${J(x.j).slice(0, 200)}`);
        }
        // Quản trị vẫn thấy
        await A.page.reload();
        await liveReady(A.page).catch(() => null);   // không có khối → mục dưới đỏ đúng nhãn
        const xa = await post(A.page, admin, DAY);
        check('quản trị: vẫn có khối trên #/thoi-gian-thuc, menu có dấu "đang ẩn", get_day 200',
            !!(await A.page.$('#lv-hd .bc-hd-p')) && !!(await A.page.$('#bc-sidebar a[data-route="/hoat-dong"] .bc-side-hidden')) && xa.status === 200, xa.status);
    } catch (e) {
        check('ẩn mảng: kịch bản chạy hết', false, e.message.split('\n').slice(0, 5).join(' / '));
    } finally {
        await setHidden(A.page, ['hoat-dong'], false).catch(() => {});
    }
    const W = await open(1366, viewer, '/thoi-gian-thuc');
    try {
        await liveReady(W.page);
        check('mở lại mảng → người xem có lại khối nhân viên + menu', !!(await W.page.$('#lv-hd .bc-hd-p')) && !!(await W.page.$('a[data-route="/hoat-dong"]')));
    } catch (e) { check('mở lại mảng: kịch bản chạy hết', false, e.message.split('\n').slice(0, 5).join(' / ')); }
    for (const x of [Lv, Hv, A, V, W]) if (x) await x.page.context().close().catch(() => {});
}

await browser.close();
console.log(`\nMáy ngoài bị chặn (không ra mạng): ${[...EXTERNAL].sort().join(', ') || '—'}`);
console.log(`\n${total - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);
