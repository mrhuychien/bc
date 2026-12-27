// Gọi whitelisted method bc.api.* — mọi method có _guard() phía server (quyền thật
// kiểm ở server). Dùng fetch POST /api/method (tương đương frappe.call, không bật
// hộp thoại msgprint của web template). Client KHÔNG cache: "Làm mới" bật cờ refresh
// → mọi call trong lượt render kế tiếp gửi refresh=1 để server bỏ cache.

import { loiMayChu } from './loi.js';

let refreshMode = false;
export function setRefresh(on) { refreshMode = !!on; }

let luot = { cho: 0, duoc: 0 };   // các lời gọi của lượt vẽ màn hiện tại
/** Sắp vẽ màn: thôi tính lời gọi của lượt trước, có cái rất lâu, có cái không bao giờ có câu trả lời. */
export const luotMoi = () => { luot = { cho: 0, duoc: 0 }; };
/** Còn lời gọi nào chưa có câu trả lời không. */
export const dangGoi = () => luot.cho > 0;
/** Đã có bao nhiêu lời gọi lấy được số. */
export const daDuoc = () => luot.duoc;

export async function call(method, args = {}) {
    const l = luot;
    l.cho++;
    try {
        const r = await goi(method, args);
        l.duoc++;
        return r;
    } finally { l.cho--; }
}

async function goi(method, args) {
    const body = new URLSearchParams();
    const payload = refreshMode ? { ...args, refresh: 1 } : args;
    for (const [k, v] of Object.entries(payload)) {
        if (v === undefined || v === null) continue;
        body.append(k, typeof v === 'object' ? JSON.stringify(v) : String(v));
    }
    let res, data;
    try {
        res = await fetch(`/api/method/${method}`, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Accept': 'application/json',
                'X-Frappe-CSRF-Token': window.BC_CONTEXT?.csrfToken || window.frappe?.csrf_token || '',
            },
            body,
        });
        data = await res.json();
    } catch { /* mất mạng, hoặc không phải JSON: trang đăng nhập wifi (mã 200), trang báo lỗi của nginx */ }
    if (!res || (res.ok && !data)) throw loiMayChu(0);
    if (!res.ok) throw loiMayChu(res.status, data);
    return data.message;
}

// hist: 1 = xin ghép số hệ thống cũ làm kỳ so sánh; máy chủ chỉ ghép khi "Dùng trong báo cáo" (màn Nạp số hệ thống
// cũ) đang bật và khi đó trả thêm meta.history. Tab mở từ trước không gửi hist nên vẫn nhận đúng payload cũ.
// Với provinces, itemGroups, topCustomers, hist: 1 còn xin cả cột năm trước (meta.compare), có số cũ hay không.
export const kd = {
    summary:      ()             => call('bc.api.kd.get_summary', { hist: 1 }),
    channels:     ()             => call('bc.api.kd.get_channels', { hist: 1 }),
    monthly:      ()             => call('bc.api.kd.get_monthly', { hist: 1 }),
    daily:        (year, month)  => call('bc.api.kd.get_daily', { year, month }),
    // Màn Theo ngày: báo cáo tháng theo kênh (channel rỗng = mọi kênh) — tổng, từng ngày, kênh, khách, luỹ kế.
    dailyReport:  (year, month, channel) => call('bc.api.kd.get_daily_report', { year, month, channel: channel || undefined }),
    orders:       (date)         => call('bc.api.kd.get_orders', { date }),
    provinces:    ()             => call('bc.api.kd.get_provinces', { hist: 1 }),
    itemGroups:   ()             => call('bc.api.kd.get_item_groups', { hist: 1 }),
    topCustomers: (limit = 8)    => call('bc.api.kd.get_top_customers', { limit, hist: 1 }),
    topProducts:  (group = 'all') => call('bc.api.kd.get_top_products', { group, hist: 1 }),
};

export const tet = {
    nppGrowth: () => call('bc.api.tet.get_npp_growth', { hist: 1 }),
    nppDetail: () => call('bc.api.tet.get_npp_detail', { hist: 1 }),
    mtDetail:  () => call('bc.api.tet.get_mt_detail', { hist: 1 }),
    items:     () => call('bc.api.tet.get_items', { hist: 1 }),
};

// Lịch sử bán hàng: số hệ thống cũ (theo tháng, đến hết mốc) ghép số hệ thống mới. channel rỗng = mọi kênh.
export const ls = {
    overview: (channel)              => call('bc.api.ls.get_overview', { channel: channel || undefined }),
    // dim: khach | hang | tinh
    matrix:   (dim, channel)         => call('bc.api.ls.get_matrix', { dim, channel: channel || undefined }),
    // Màn Theo ngày: số hệ thống cũ của cùng tháng năm trước / của chính tháng đang xem.
    monthRef: (year, month, channel) => call('bc.api.ls.get_month_ref', { year, month, channel: channel || undefined }),
};

// Nạp số hệ thống cũ (CHỈ quản trị; mọi method là POST, máy chủ guard). Hai bước nạp file (kiểm tra / nạp) gửi
// multipart ngay trong views/nap-lich-su.js, không qua đây.
export const lsNap = {
    status:       ()            => call('bc.api.ls_nap.get_status'),
    setCutover:   (cutover)     => call('bc.api.ls_nap.set_cutover', { cutover }),
    setInReports: (on)          => call('bc.api.ls_nap.set_in_reports', { on: on ? 1 : 0 }),
    // kind: tet | traditional | other | '' (= trở về mặc định)
    setKind:      (group, kind) => call('bc.api.ls_nap.set_kind', { old_group: group, kind: kind || '' }),
    rematch:      ()            => call('bc.api.ls_nap.rematch'),
    clear:        ()            => call('bc.api.ls_nap.clear'),
};

export const sx = {
    items:        (from_date, to_date) => call('bc.api.sx.get_items', { from_date, to_date }),
    dailySummary: (year, month)        => call('bc.api.sx.get_daily_summary', { year, month }),
    dailyDetail:  (date)               => call('bc.api.sx.get_daily_detail', { date }),
};

// Báo cáo sản xuất: số hộp QC ghi theo ngày ở phần Ghi hộp của app sx (refresh = 1 → máy chủ bỏ cache).
export const sxHop = {
    overview: (thang, refresh) => call('bc.api.sx_hop.get_overview', { thang, refresh: refresh ? 1 : undefined }),
    // since = meta.generated_at của overview đang hiện: bản cache của ngày cũ hơn thì máy chủ tính lại.
    day:      (date, refresh, since) => call('bc.api.sx_hop.get_day', { date, refresh: refresh ? 1 : undefined, since: since || undefined }),
    // Ghi hộp so với nhập kho của tháng (lech = nhập kho − ghi hộp) + tồn đọng đến hôm nay.
    compare:  (thang, refresh) => call('bc.api.sx_hop.get_compare', { thang, refresh: refresh ? 1 : undefined }),
};

export const attp = {
    overview: ()      => call('bc.api.attp.get_overview'),
    report:   (thang) => call('bc.api.attp.get_report', { thang }),
};

export const vc = {
    overview: (thang) => call('bc.api.vc.get_overview', { thang }),
};

export const ns = {
    overview: () => call('bc.api.ns.get_overview'),
};

export const kho = {
    ton:    ()      => call('bc.api.kho_ton.get_overview'),
    trend:  ()      => call('bc.api.kho_ton.get_trend'),
    han:    ()      => call('bc.api.kho_han.get_overview'),
    kiemKe: (thang) => call('bc.api.kho_kk.get_overview', { thang }),
    nhapTp: (thang) => call('bc.api.kho_nhap.get_overview', { thang }),
};

export const ai = {
    feed:      (closed)                              => call('bc.api.ai.get_feed', { closed: closed ? 1 : undefined }),
    badge:     ()                                    => call('bc.api.ai.get_badge'),
    admin:     ()                                    => call('bc.api.ai.get_admin'),
    runNow:    ()                                    => call('bc.api.ai.run_now'),
    runBrief:  (kind)                                => call('bc.api.ai.run_brief', { kind }),
    setStatus: (insight, status, mute_days, note)    => call('bc.api.ai.set_status', { insight, status, mute_days, note }),
    setRule:   (rule_key, disabled, threshold, threshold_red) => call('bc.api.ai.set_rule', { rule_key, disabled, threshold, threshold_red }),
    test:      (provider)                            => call('bc.api.ai.test_connection', { provider }),
    // Hỏi đáp (P3): ask là POST có lời từ chối (417) — lịch sử là ≤ 3 lượt {q, a} của phiên trình duyệt (gửi JSON)
    qa:        ()                                    => call('bc.api.ai.get_qa'),
    ask:       (question, history)                   => call('bc.api.ai.ask', { question, history }),
    answer:    (id)                                  => call('bc.api.ai.get_answer', { id }),
};

export const common = {
    contextMeta: () => call('bc.api.common.get_context_meta'),
};

export const share = {
    list:          ()                                  => call('bc.api.share.list_leaders'),
    create:        (full_name, mobile, email, label)  => call('bc.api.share.create_leader', { full_name, mobile, email, label }),
    grantExisting: (user, label)                       => call('bc.api.share.grant_existing', { user, label }),
    issue:         (user, label)                       => call('bc.api.share.issue_link', { user, label }),
    revoke:        (link)                              => call('bc.api.share.revoke_link', { link }),
    setEnabled:    (user, enabled)                     => call('bc.api.share.set_enabled', { user, enabled: enabled ? 1 : 0 }),
};

export const sections = {
    get: ()               => call('bc.api.sections.get_hidden'),
    set: (keys, hidden)   => call('bc.api.sections.set_hidden', { sections: keys, hidden: hidden ? 1 : 0 }),
};

export const hidden = {
    list:   ()                 => call('bc.api.hidden.list_hidden'),
    search: (q)                => call('bc.api.hidden.search_items', { q }),
    hide:   (item_code, note)  => call('bc.api.hidden.hide_item', { item_code, note }),
    unhide: (item_code)        => call('bc.api.hidden.unhide_item', { item_code }),
};
