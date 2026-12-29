import * as router from './lib/router.js';
import * as api from './lib/api.js';
import { escapeHtml, daysBetween, todayISO } from './lib/format.js';
import { showToast } from './components/toast.js';
import { showModal, closeModal } from './components/modal.js';
import { errorState } from './components/empty-state.js';
import { NAV_GROUPS as REPORT_GROUPS, sectionOf } from './lib/nav.js';

// Dấu vết build — PHẢI khớp SHELL_BUILD trong www/bc.py. Gõ `BC.build` trong Console.
const BUILD = 'bc-p13-r1';
const CTX = window.BC_CONTEXT || {};
if (!window.BC_CONTEXT) console.error('[BC] window.BC_CONTEXT missing — kiểm tra www/bc.html');
console.log(`[BC] shell build=${BUILD} · assetVersion=${CTX.assetVersion || '?'}`);

// ─── Safari cũ: hai việc trình duyệt chưa làm được thì làm thay ở đây, các màn cứ viết như thường ───────────
// Dưới 14.5 chưa có scroll-margin-top: nhảy tới khối nào thì đầu khối đó nằm khuất sau thanh tiêu đề.
if (!('scrollMarginTop' in document.documentElement.style)) {
    const goc = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (...a) {
        goc.apply(this, a);
        const dau = this.getBoundingClientRect().top, thanh = document.querySelector('.bc-header').getBoundingClientRect().bottom;
        if (dau > -2 && dau < thanh) window.scrollBy(0, dau - thanh - 42);   // 42: chừa cho tiêu đề khối, như 2.6rem trong shell.css
    };
}
// Dưới 15.5 chưa hiểu preventScroll: trả con trỏ về nút nào là trang bị kéo theo về nút đó.
let hieuPreventScroll = false;
document.createElement('i').focus({ get preventScroll() { hieuPreventScroll = true; return true; } });
if (!hieuPreventScroll) {
    const goc = HTMLElement.prototype.focus;
    HTMLElement.prototype.focus = function (o) {
        const { scrollX: x, scrollY: y } = window;
        goc.call(this, o);
        if (o?.preventScroll) window.scrollTo(x, y);
    };
}

// ─── Views: 1 file = 1 route, chỉ tải khi mở màn đó ─────────────────────────
// Tệp này nạp từ /bc-assets/<phiên bản>/ (bc/asset_renderer.py) nên './views/x.js' và mọi import tương đối tự mang phiên bản.
// ?v= chỉ còn việc ở lượt trang nạp từ /assets/bc/bc/ (vừa kéo mã mới, máy chủ chưa khởi động lại).
const ASSET_V = encodeURIComponent(CTX.assetVersion || '');
const withV = (p) => (ASSET_V ? `${p}?v=${ASSET_V}` : p);
const ALL_VIEWS = {
    '/thoi-gian-thuc': () => import(withV('./views/thoi-gian-thuc.js')),
    '/hoat-dong': () => import(withV('./views/hoat-dong.js')),
    '/tro-ly': () => import(withV('./views/tro-ly.js')),
    '/tong-quan': () => import(withV('./views/tong-quan.js')),
    '/ngay': () => import(withV('./views/ngay.js')),
    '/thang': () => import(withV('./views/thang.js')),
    '/tet': () => import(withV('./views/tet.js')),
    '/tinh-thanh': () => import(withV('./views/tinh-thanh.js')),
    '/san-pham': () => import(withV('./views/san-pham.js')),
    '/lich-su': () => import(withV('./views/lich-su.js')),
    '/san-xuat': () => import(withV('./views/san-xuat.js')),
    '/sx-tet': () => import(withV('./views/sx-tet.js')),
    '/ton-kho': () => import(withV('./views/ton-kho.js')),
    '/han-dung': () => import(withV('./views/han-dung.js')),
    '/kiem-ke': () => import(withV('./views/kiem-ke.js')),
    '/nhap-tp': () => import(withV('./views/nhap-tp.js')),
    '/cong-no': () => import(withV('./views/cong-no.js')),
    '/phai-tra': () => import(withV('./views/phai-tra.js')),
    '/dong-tien': () => import(withV('./views/dong-tien.js')),
    '/bao-cao-tai-chinh': () => import(withV('./views/tai-chinh.js')),
    '/attp': () => import(withV('./views/attp.js')),
    '/van-chuyen': () => import(withV('./views/van-chuyen.js')),
    '/nhan-su': () => import(withV('./views/nhan-su.js')),
};
// Mảng báo cáo quản trị đang ẩn: người xem không có route / menu của mảng đó (máy chủ cũng chặn API —
// _guard("<mảng>")); quản trị vẫn mở được, menu có dấu "đang ẩn".
const IS_ADMIN = !!CTX.isSysManager;
let HIDDEN = new Set(CTX.hiddenSections || []);
const VIEW_MODULES = Object.fromEntries(Object.entries(ALL_VIEWS).filter(([r]) => IS_ADMIN || !HIDDEN.has(sectionOf(r))));
// Trang trong của một mảng: không có mục menu, đóng mở theo mảng đó, menu vẫn sáng ở mảng đó. Có đường dẫn riêng chứ không chỉ thêm ?tham số để
// lib/cho-cuon.js mở nó từ đầu trang, Quay lại thì về đúng chỗ đang đọc ở màn ngoài.
const TRANG_TRONG = {
    '/dong-tien/so': ['/dong-tien', 'Sổ tài khoản', () => import(withV('./views/so-tai-khoan.js'))],
    '/dong-tien/khoan': ['/dong-tien', 'Chi tiết khoản', () => import(withV('./views/khoan-tien.js'))],
    '/bao-cao-tai-chinh/so': ['/bao-cao-tai-chinh', 'Sổ tài khoản', () => import(withV('./views/so-tai-khoan.js'))],
};
for (const [r, [ngoai, , mo]] of Object.entries(TRANG_TRONG)) if (VIEW_MODULES[ngoai]) VIEW_MODULES[r] = mo;
// Màn quản trị chỉ đăng ký cho System Manager (server vẫn guard mọi method).
if (IS_ADMIN) {
    VIEW_MODULES['/chia-se'] = () => import(withV('./views/chia-se.js'));
    VIEW_MODULES['/an-sp'] = () => import(withV('./views/an-sp.js'));
    VIEW_MODULES['/an-mang'] = () => import(withV('./views/an-mang.js'));
    VIEW_MODULES['/ai'] = () => import(withV('./views/ai-quan-tri.js'));
    VIEW_MODULES['/nap-lich-su'] = () => import(withV('./views/nap-lich-su.js'));
}
// Hỏi đáp (#/hoi-dap) đi theo mảng Trợ lý AI (máy chủ: _guard("tro-ly")) — không phải mảng, không có mục menu, vào từ
// nút "Hỏi trợ lý" trên #/tro-ly. Mảng Trợ lý AI đang ẩn với người xem → route này chuyển về #/tro-ly (xử lý như màn ẩn).
const QA_ROUTE = '/hoi-dap';
if (VIEW_MODULES['/tro-ly']) VIEW_MODULES[QA_ROUTE] = () => import(withV('./views/hoi-dap.js'));

// Nhóm điều hướng (danh mục ở lib/nav.js — dùng chung với màn Ẩn / hiện mảng).
const NAV_GROUPS = REPORT_GROUPS.map((g) => ({ ...g, items: g.items.slice() }));
if (IS_ADMIN) NAV_GROUPS.push({ title: 'Quản trị', admin: true, items: [
    { route: '/an-mang', label: 'Ẩn / hiện mảng', icon: 'fa-layer-group' },
    { route: '/ai', label: 'Cấu hình AI', icon: 'fa-robot' },
    { route: '/chia-se', label: 'Chia sẻ lãnh đạo', icon: 'fa-share-nodes' },
    { route: '/an-sp', label: 'Ẩn sản phẩm', icon: 'fa-eye-slash' },
    { route: '/nap-lich-su', label: 'Nạp số hệ thống cũ', icon: 'fa-file-import' },
] });
const ALL_ITEMS = NAV_GROUPS.flatMap((g) => g.items).filter((it) => VIEW_MODULES[it.route]);
const TITLES = Object.fromEntries(ALL_ITEMS.map((it) => [it.route, it.label]));
TITLES[QA_ROUTE] = 'Hỏi trợ lý';
TITLES['/bao-cao-tai-chinh'] = 'Tài chính';   // điện thoại không đủ chỗ cho "Báo cáo tài chính"
for (const [r, [, ten]] of Object.entries(TRANG_TRONG)) TITLES[r] = ten;
const REPORT_ROUTES = REPORT_GROUPS.flatMap((g) => g.items.map((it) => it.route)).filter((r) => VIEW_MODULES[r]);
// Thanh dưới (điện thoại): 4 màn ưu tiên còn mở, thiếu thì lấy màn báo cáo kế tiếp.
const BOTTOM = ['/thoi-gian-thuc', '/tong-quan', '/tet', '/sx-tet'].filter((r) => VIEW_MODULES[r]);
for (const r of REPORT_ROUTES) if (BOTTOM.length < 4 && !BOTTOM.includes(r)) BOTTOM.push(r);
// Trang đầu: Tổng quan nếu còn mở, không thì màn báo cáo đầu tiên còn mở (null = người xem không còn mảng nào).
const HOME = ['/tong-quan', ...REPORT_ROUTES].find((r) => VIEW_MODULES[r]) || null;

function hiddenMark(route) {
    return IS_ADMIN && HIDDEN.has(sectionOf(route))
        ? '<i class="fas fa-eye-slash bc-side-hidden" title="Đang ẩn với người xem" aria-label="Đang ẩn với người xem"></i>' : '';
}

// ─── Header: badge năm TC + đếm ngược Tết ──────────────────────────────────
function paintHeader() {
    const fy = document.getElementById('bc-fy-badge');
    if (fy) fy.textContent = CTX.fy ? `NTC ${CTX.fy.label}` : '';
    const tc = document.getElementById('bc-tet-count');
    if (tc) {
        const next = CTX.tet?.nextDate;
        const n = next ? daysBetween(todayISO(), next) : null;
        const wide = window.innerWidth >= 900;
        tc.textContent = n === null ? '' : (n === 0 ? '🧧 Mùng 1 Tết' : (wide ? `🧧 Tết còn ${n} ngày` : `🧧 ${n} ngày`));
        tc.hidden = n === null;
        if (next) tc.title = `Mùng 1 Tết: ${next}`;
    }
}

function setStatus(text) {
    const el = document.getElementById('bc-header-status');
    if (el) el.textContent = text;
}

// ─── Điều hướng: sidebar (desktop) + bottom-nav 5 ô (mobile) + sheet "Thêm" ─
function buildNav() {
    const side = document.getElementById('bc-sidebar');
    if (side) {
        side.innerHTML = NAV_GROUPS.map((g) => {
            const items = g.items.filter((it) => VIEW_MODULES[it.route]);
            if (!items.length && g.items.length) return '';  // cả nhóm đang ẩn với người xem
            return `<div class="bc-side-group"><div class="bc-side-title">${escapeHtml(g.title)}</div>
                ${items.length ? items.map((it) => `<a class="bc-side-link" href="#${it.route}" data-route="${it.route}">
                    <i class="fas ${it.icon}"></i><span class="bc-side-label">${escapeHtml(it.label)}</span>${hiddenMark(it.route)}</a>`).join('')
                : '<div class="bc-side-soon"><span>Sắp có</span><span>⏳</span></div>'}</div>`;
        }).join('');
    }
    const bottom = document.getElementById('bc-bottom-nav');
    if (bottom) {
        bottom.innerHTML = BOTTOM.map((r) => {
            const it = ALL_ITEMS.find((x) => x.route === r);
            return `<a href="#${r}" class="bc-nav-item" data-route="${r}"><i class="fas ${it.icon}"></i><span>${escapeHtml(it.label)}</span></a>`;
        }).join('') + '<button type="button" class="bc-nav-item" id="bc-nav-more" data-route="__more"><i class="fas fa-bars"></i><span>Thêm</span></button>';
        bottom.style.gridTemplateColumns = `repeat(${BOTTOM.length + 1}, 1fr)`;
        document.getElementById('bc-nav-more').addEventListener('click', openMoreSheet);
    }
}

function openMoreSheet() {
    const body = NAV_GROUPS.map((g) => {
        const items = g.items.filter((it) => VIEW_MODULES[it.route]);
        if (!items.length && g.items.length) return '';  // cả nhóm đang ẩn với người xem
        return `<div class="bc-menu-group-title">${escapeHtml(g.title)}</div>
            <div class="bc-menu-grid">${items.length ? items.map((it) => `<a class="bc-menu-tile" href="#${it.route}">
                <i class="fas ${it.icon}"></i>${escapeHtml(it.label)}${hiddenMark(it.route)}</a>`).join('')
            : '<div class="bc-menu-tile bc-disabled"><i class="fas fa-hourglass-half"></i>Sắp có</div>'}</div>`;
    }).join('');
    const el = showModal({ title: 'Tất cả báo cáo', body });
    el?.addEventListener('click', (e) => { if (e.target.closest('a')) closeModal(); });
    paintAiDot();
}

// ─── Chấm đỏ cạnh "Trợ lý AI": get_badge() MỘT lần sau buildNav (lỗi → bỏ qua); màn Trợ lý báo lại số mới ─
const AI_ROUTE = '/tro-ly';
let aiRed = false;
let aiAsked = false;
function paintAiDot() {
    const sel = `#bc-sidebar [data-route="${AI_ROUTE}"], #bc-bottom-nav [data-route="${AI_ROUTE}"], .bc-menu-tile[href="#${AI_ROUTE}"]`
        + (BOTTOM.includes(AI_ROUTE) ? '' : ', #bc-nav-more');
    document.querySelectorAll(sel).forEach((el) => {
        const dot = el.querySelector(':scope > .bc-ai-dot');
        if (aiRed && !dot) el.insertAdjacentHTML('beforeend', '<span class="bc-ai-dot" role="img" aria-label="Trợ lý AI có việc mức đỏ"></span>');
        if (!aiRed && dot) dot.remove();
    });
}
function askAiBadge() {
    if (aiAsked || !VIEW_MODULES[AI_ROUTE] || !ALL_ITEMS.some((it) => it.route === AI_ROUTE)) return;
    aiAsked = true;
    try {
        api.ai.badge().then((b) => { aiRed = Number(b?.do) > 0; paintAiDot(); }).catch(() => {});
    } catch { /* lib/api.js cũ (tab mở trước deploy) chưa có api.ai */ }
}
window.addEventListener('bc:ai-badge', (e) => { aiRed = Number(e.detail?.do) > 0; paintAiDot(); });

let currentRoute = null;
function highlight(path) {
    currentRoute = path;
    const muc = TRANG_TRONG[path]?.[0] || path, inBottom = BOTTOM.includes(muc);
    document.querySelectorAll('[data-route]').forEach((a) => {
        const on = a.dataset.route === muc || (a.dataset.route === '__more' && !inBottom);
        a.classList.toggle('bc-active', on);
    });
}

// ─── Render route ──────────────────────────────────────────────────────────
// View mới nạp trong tab mở từ bản cũ có thể đòi export mà lib/ cũ trong tab chưa có → SyntaxError lúc link
// (Chrome/Safari/Firefox đều là SyntaxError). Module map giữ bản hỏng tới khi tải lại trang → tự tải lại
// ĐÚNG 1 lần mỗi route (cờ sessionStorage theo route, như router self-heal), lần sau thì báo lỗi.
// Tệp của màn không tải được (mất mạng): lần đầu cho Thử lại; hỏng nữa thì phải tải lại trang, vì có trình duyệt nhớ luôn lần hỏng.
const taiHong = new Set();
async function importView(route) {
    const key = 'bc_modreload:' + route;
    try {
        const mod = await VIEW_MODULES[route]();
        try { sessionStorage.removeItem(key); } catch { /* private mode */ }
        taiHong.delete(route);
        return mod;
    } catch (e) {
        console.error(e);
        if (e instanceof SyntaxError) {
            let first = false;
            try { first = !sessionStorage.getItem(key); if (first) sessionStorage.setItem(key, '1'); else sessionStorage.removeItem(key); } catch { /* ignore */ }
            if (first) { location.reload(); return new Promise(() => {}); }
        }
        const hongNua = e instanceof SyntaxError || taiHong.has(route);
        taiHong.add(route);
        throw Object.assign(new Error(`Không tải được màn này. Kiểm tra mạng rồi ${hongNua ? 'tải lại trang' : 'thử lại'}.`), { viec: hongNua ? 'tai-trang' : 'thu-lai' });
    }
}

let renderSeq = 0;
async function renderRoute(route, query) {
    const seq = ++renderSeq;
    const view = document.getElementById('bc-view');
    view.innerHTML = '<div class="bc-skeleton" style="height:120px;margin-bottom:12px"></div><div class="bc-skeleton" style="height:260px"></div>';
    closeModal();   // bấm Quay lại lúc đang mở hộp thoại: hộp thuộc về màn đang rời. Màn đó phải đi trước, kẻo tiêu điểm về một nút sắp mất
    document.getElementById('bc-header-title').textContent = TITLES[route] || 'Báo cáo';
    document.title = `${TITLES[route] || 'Báo cáo'} · BC`;
    highlight(route);
    setStatus('Đang tải…');
    const t0 = performance.now();
    try {
        const mod = await importView(route);
        if (seq !== renderSeq) return;  // đã chuyển màn khác trong lúc nạp module → không vẽ đè màn mới
        if (typeof mod.render !== 'function') throw new Error(`View ${route} thiếu render()`);
        await mod.render({ container: view, query, isCurrent: () => seq === renderSeq });
        if (seq === renderSeq) setStatus(`Hoàn thành – ${((performance.now() - t0) / 1000).toFixed(2)} s`);
    } catch (err) {
        console.error(err);
        if (seq !== renderSeq) return;
        setStatus('Lỗi tải dữ liệu');
        view.innerHTML = errorState(err, 'Lỗi tải trang');
    } finally {
        if (seq === renderSeq) api.setRefresh(false);
    }
}

// Hai màn công nợ tự giữ chỗ cuộn cùng trang bảng, dòng đang mở (components/cong-no-ct.js).
const GIU_CHO_RIENG = ['/cong-no', '/phai-tra'];
Object.keys(VIEW_MODULES).forEach((r) => {
    router.add(r, ({ query }) => renderRoute(r, query), GIU_CHO_RIENG.includes(r) ? 'bcCn' : '');
    try { sessionStorage.removeItem('bc_hidden_reload:' + r); } catch { /* private mode */ }
});
// Người xem mở đường dẫn mảng đang ẩn → về trang đầu. Tab mở TỪ TRƯỚC khi quản trị mở lại mảng thì danh sách
// trong tab đã cũ: hỏi máy chủ, mảng đã mở thì tải lại trang ĐÚNG 1 lần (cờ sessionStorage chống lặp).
// Máy chủ chậm, trong lúc chờ họ đã sang màn khác thì thôi: không báo, không chuyển, không tải lại màn họ đang xem.
Object.keys(ALL_VIEWS).filter((r) => !VIEW_MODULES[r]).forEach((r) => router.add(r, async () => {
    const flag = 'bc_hidden_reload:' + r, daRoi = () => router.currentRoute().path !== r;
    try {
        const meta = await api.common.contextMeta();
        if (daRoi()) return;
        if (!(meta?.hiddenSections || []).includes(sectionOf(r)) && !sessionStorage.getItem(flag)) {
            sessionStorage.setItem(flag, '1');
            location.reload();
            return;
        }
        sessionStorage.removeItem(flag);
    } catch { /* mạng lỗi / sessionStorage bị chặn → coi như vẫn ẩn */ }
    if (daRoi()) return;
    showToast('Mảng báo cáo này đang được quản trị ẩn.', 'info');
    router.navigate(HOME || '/', true);
}));
if (!VIEW_MODULES[QA_ROUTE]) router.add(QA_ROUTE, () => router.navigate('/tro-ly', true));
for (const [r, [ngoai]] of Object.entries(TRANG_TRONG)) if (!VIEW_MODULES[r]) router.add(r, () => router.navigate(ngoai, true));   // màn ngoài đang ẩn: xử lý ở đó
router.add('/', () => {
    if (HOME) { router.navigate(HOME, true); return; }
    document.getElementById('bc-header-title').textContent = 'Báo cáo';
    setStatus('');
    document.getElementById('bc-view').innerHTML = `<div class="bc-empty"><div class="bc-empty-icon">🔒</div>
        <div class="bc-empty-title">Chưa có mảng báo cáo nào được mở cho bạn</div>
        <div class="bc-text-sm">Liên hệ quản trị để được xem báo cáo.</div></div>`;
});

// Màn Ẩn / hiện mảng (quản trị) đổi danh sách → cập nhật dấu "đang ẩn" trên menu ngay.
window.addEventListener('bc:hidden-sections', (e) => {
    HIDDEN = new Set(e.detail || []);
    CTX.hiddenSections = [...HIDDEN];
    buildNav();
    paintAiDot();
    if (currentRoute) highlight(currentRoute);
});

// ─── Làm mới: tải lại mốc thời gian + view hiện tại với refresh=1 ──────────
document.getElementById('bc-btn-refresh')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    btn.classList.add('bc-spin');
    api.setRefresh(true);
    try {
        const meta = await api.common.contextMeta();
        // Quản trị vừa đổi mảng ẩn → tải lại trang để menu / route đúng danh sách mới.
        const same = (a, b) => JSON.stringify([...(a || [])].sort()) === JSON.stringify([...(b || [])].sort());
        if (meta && !same(meta.hiddenSections, [...HIDDEN])) {
            try { sessionStorage.setItem('bc_refresh_once', '1'); } catch { /* private mode */ }  // tải lại vẫn lấy số mới
            location.reload();
            return;
        }
        if (meta) { Object.assign(CTX, meta); paintHeader(); }
        await router.reload();
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        btn.classList.remove('bc-spin');
        api.setRefresh(false);
    }
});

// ─── Tài khoản ─────────────────────────────────────────────────────────────
(function setupAccount() {
    const btn = document.getElementById('bc-btn-account');
    if (!btn) return;
    const menu = document.createElement('div');
    menu.className = 'bc-acct-menu';
    menu.hidden = true;
    menu.innerHTML = `<div class="bc-acct-name">${escapeHtml(CTX.fullName || CTX.user || '')}</div>
        <div class="bc-acct-sub">${escapeHtml(CTX.user || '')}</div>
        ${CTX.isSysManager ? '<a class="bc-acct-link" href="/app/bc-settings" target="_blank" rel="noopener"><i class="fas fa-gear"></i> BC Settings</a>' : ''}
        <button type="button" class="bc-acct-logout"><i class="fas fa-right-from-bracket"></i> Đăng xuất</button>`;
    document.body.appendChild(menu);
    btn.addEventListener('click', (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; });
    document.addEventListener('click', (e) => { if (!menu.hidden && !menu.contains(e.target)) menu.hidden = true; });
    // Đăng xuất hẳn trên thiết bị này: xoá cả cookie nhớ đăng nhập (bc_key) của link chia sẻ.
    menu.querySelector('.bc-acct-logout').addEventListener('click', () => { location.href = '/api/method/bc.api.share.logout'; });
})();

paintHeader();
buildNav();
askAiBadge();
// Làm mới vừa tải lại trang (danh sách mảng ẩn đổi) → lượt dựng đầu vẫn gửi refresh=1 như người dùng đã bấm.
try { if (sessionStorage.getItem('bc_refresh_once')) { sessionStorage.removeItem('bc_refresh_once'); api.setRefresh(true); } } catch { /* */ }
// Vừa đăng nhập lại (lib/loi.js): trang đăng nhập trả về /bc trơ, mở lại màn đang xem lúc hết phiên.
try {
    const ve = sessionStorage.getItem('bc_ve_man');
    sessionStorage.removeItem('bc_ve_man');
    if (ve && !location.hash) history.replaceState(null, '', ve);
} catch { /* private mode */ }
router.start();
window.BC = { router, api, showToast, build: BUILD };
