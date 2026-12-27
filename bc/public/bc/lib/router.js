// Hash-based router with named routes, params, and query string support.
// Routes match the form: '/path/:param/...' against location.hash.

import { chuaVe, conNo, vao } from './cho-cuon.js';
import { parseQuery } from './format.js';

const routes = [];     // { regex: RegExp, paramNames: string[], handler, tuLo: tên phần history.state mà màn tự giữ chỗ cuộn (lib/cho-cuon.js) }
let currentPath = null;
let onBeforeNavigate = null;

function compile(pattern) {
    const paramNames = [];
    const regexStr = pattern
        .replace(/\//g, '\\/')
        .replace(/:([^/]+)/g, (_, name) => { paramNames.push(name); return '([^/?]+)'; });
    return { regex: new RegExp(`^${regexStr}$`), paramNames };
}

export function add(pattern, handler, tuLo = '') {
    const { regex, paramNames } = compile(pattern);
    routes.push({ regex, paramNames, handler, tuLo });
}

export function setBeforeNavigate(fn) {
    onBeforeNavigate = fn;
}

export function navigate(path, replace = false) {
    const target = path.startsWith('#') ? path : `#${path}`;
    if (replace) location.replace(target);
    else location.hash = target.slice(1);
}

function parseHash() {
    const raw = location.hash.slice(1) || '/';
    const [path, qs = ''] = raw.split('?');
    return { path: path || '/', query: parseQuery(qs) };
}

async function dispatch(veLai = false) {
    const { path, query } = parseHash();
    const cungMan = path === currentPath;
    currentPath = path;

    for (const { regex, paramNames, handler, tuLo } of routes) {
        const m = path.match(regex);
        if (!m) continue;
        const params = {};
        paramNames.forEach((name, i) => { params[name] = decodeURIComponent(m[i + 1]); });
        if (onBeforeNavigate) {
            try { await onBeforeNavigate({ path, params, query }); } catch (e) { console.error(e); }
        }
        const veXong = vao({ cungMan, veLai, tuLo });
        try {
            await handler({ path, params, query });
        } catch (err) {
            console.error('Route handler error:', err);
        }
        veXong();
        return;
    }
    // No match → nhiều khả năng shell đang chạy BẢN CŨ (route mới thêm sau khi
    // trang được tải — deploy giữa phiên). Reload 1 lần để nạp shell mới; nếu
    // sau reload vẫn không match (route thật sự không tồn tại) → về '/'.
    const flag = 'bc_reload:' + path;
    try {
        if (!sessionStorage.getItem(flag)) {
            sessionStorage.setItem(flag, '1');
            vao({ cungMan, veLai });   // màn mới: tải lại xong thì mở từ đầu trang
            location.reload();
            return;
        }
        sessionStorage.removeItem(flag);
    } catch (e) { /* sessionStorage bị chặn → bỏ qua */ }
    navigate('/', true);
}

export function start() {
    window.addEventListener('hashchange', () => dispatch());
    // Bấm lại mục menu của màn đang xem rồi chọn lại đúng thẻ, đúng ngày đó: hai mục lịch sử trùng địa chỉ, mà bộ lọc của hai lần xem khác nhau.
    window.addEventListener('popstate', () => setTimeout(() => { if (chuaVe()) dispatch(); }, 50));
    // Chỉ dispatch MỘT lần lúc khởi động: module script chạy khi readyState='interactive' rồi
    // DOMContentLoaded mới bắn — đăng ký cả hai sẽ dựng view 2 lần (gọi API 2 lần, dựng 3D 2 lần).
    if (document.readyState === 'loading') window.addEventListener('DOMContentLoaded', () => dispatch(), { once: true });
    else dispatch();
}

/** Re-dispatch route hiện tại (dùng cho nút Làm mới, Thử lại). */
export function reload() {
    return dispatch(true);
}

/** Màn tự tải lại một khối (lib/loi.js, thuLai). Quay lại đúng lúc hỏng thì trang còn ngắn, tải được là về chỗ đọc dở; đang ở đúng chỗ thì không đụng tới.
 *  Trả về hàm để gọi khi khối đó xong. */
export const giuCho = () => (conNo() ? vao({ veLai: true, motKhoi: true }) : undefined);

export function currentRoute() { return parseHash(); }
