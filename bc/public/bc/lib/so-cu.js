// Số hệ thống cũ trong các báo cáo đang có (Tổng quan, Theo tháng, Hàng Tết, Sản phẩm, luỹ kế năm ở Thời gian thực). Máy chủ ghép số
// (bc/api/_ls_kd.py), màn chỉ đọc hai khoá của payload: meta.history (mốc + chất lượng từng kỳ) và meta.closed (cặp so sánh trên các
// tháng đã trọn). Không có meta.history — chưa nạp, quản trị đã tắt, hay kỳ đang xem không chạm số cũ — thì mọi hàm ở đây trả giá trị
// "không có gì" và màn vẽ y như chưa từng có số cũ.
//
// Luật hiển thị: hệ thống cũ chỉ có số theo tháng, nên kỳ dừng giữa tháng là số ƯỚC TÍNH. Số ước tính luôn có dấu ≈, luôn rút gọn
// (không hiện tới từng đồng) và không bao giờ mang màu tăng / giảm; tăng trưởng khi đó là của cặp đủ tháng. Kỳ có tháng mà không hệ
// thống nào có đủ số (quản trị đặt mốc sớm quá, hay trước tháng hệ thống cũ bán đều) cũng không đem so: ghi rõ thiếu tháng nào.

import { fmtMoney, growthClass, growthText } from './format.js';

const KHONG = { used: false, q: 'exact', est: [] };

/** Lối sang màn Lịch sử bán hàng; mảng đó đang ẩn với người xem thì chỉ để chữ. */
export function linkLichSu(tab, chu) {
    const ctx = window.BC_CONTEXT || {};
    return ctx.isSysManager || !(ctx.hiddenSections || []).includes('lich-su')
        ? `<a href="#/lich-su${tab ? `?t=${tab}` : ''}">${chu}</a>` : chu;
}

export const thangNam = (ym) => `${ym.slice(5, 7)}/${ym.slice(0, 4)}`;   // "2026-04" → "04/2026"
/** Kỳ `khoa` của payload: {used: có chạm số cũ, q, est: các tháng ước tính}. */
export const cuaSo = (meta, khoa) => meta?.history?.ref?.[khoa] || KHONG;
/** Có kỳ nào trong các kỳ nêu tên là số ước tính. */
export const laUoc = (meta, ...khoa) => khoa.some((k) => cuaSo(meta, k).q === 'est');
/** Các tháng ("YYYY-MM", tăng dần) của những kỳ nêu tên mà không hệ thống nào có đủ số. */
export const thangThieu = (meta, ...khoa) => [...new Set(khoa.flatMap((k) => cuaSo(meta, k).gap || []))].sort();
/** Có kỳ nào không đem so thẳng được: ước tính, hoặc thiếu số tháng nào đó → tăng trưởng lấy cặp đủ tháng (meta.closed). */
export const khongSo = (meta, ...khoa) => laUoc(meta, ...khoa) || thangThieu(meta, ...khoa).length > 0;
export const tienUoc = (v) => (v ? `<span title="Số ước tính">≈ ${fmtMoney(v)}</span>` : '0');

/** Dòng tăng trưởng [nhãn, giá trị] của một thẻ số ở Tổng quan khi hai kỳ (current, same_period) không so thẳng được; v = tăng trưởng
 *  của cặp đủ tháng; giamTot như statCard: số giảm mới là tốt (hàng trả về) → tăng tô đỏ. */
export function dongTangTruong(meta, v, giamTot = false) {
    return meta.closed ? [`Tăng trưởng (${meta.closed.label})`, `<span class="${growthClass(giamTot && v ? -v : v)}">${growthText(v)}</span>`]
        : ['Tăng trưởng', `<span class="bc-muted">— (${thangThieu(meta, 'current', 'same_period').length ? 'thiếu số' : 'chưa đủ tháng'})</span>`];
}

/** Một tháng ước tính được tính thế nào. Tháng có mùng 1 Tết của số Hàng Tết chia theo mùng 1, không theo số ngày của tháng. */
function cachTinh({ month, days, of, tet_day: tet }) {
    const thang = `tháng ${thangNam(month)}`;
    if (!tet) return `${thang} được tính ${days}/${of} số cả tháng`;
    return days < tet ? `${thang} được tính ${days}/${tet} số bán đến mùng 1 Tết`
        : `${thang} được tính đủ số bán đến mùng 1 Tết và ${days - tet}/${of - tet} số trả về sau đó`;
}

/** Các tháng ước tính của những kỳ nêu tên, không lặp: "tháng 12/2025 được tính 19/31 số cả tháng". Không có → ''. */
export function thangUoc(meta, ...khoa) {
    return [...new Map(khoa.flatMap((k) => cuaSo(meta, k).est.map((x) => [x.month, cachTinh(x)]))).values()].join(', ');
}

/** ["2026-03", "2026-04", "2026-09"] → "03/2026 – 04/2026, 09/2026". */
function gopThang(ds) {
    const doan = [];
    ds.forEach((t) => {
        const cuoi = doan[doan.length - 1], [y, m] = (cuoi?.[1] || '').split('-').map(Number);
        if (cuoi && t === (m === 12 ? `${y + 1}-01` : `${y}-${String(m + 1).padStart(2, '0')}`)) cuoi[1] = t;
        else doan.push([t, t]);
    });
    return doan.map(([a, b]) => (a === b ? thangNam(a) : `${thangNam(a)} – ${thangNam(b)}`)).join(', ');
}

/** Tên các tháng thiếu số của những kỳ nêu tên: "03/2026 – 04/2026"; không thiếu → ''. */
export const chuThieu = (meta, ...khoa) => gopThang(thangThieu(meta, ...khoa));

/** Vì sao có dấu ≈, thiếu số tháng nào, và tăng trưởng lấy từ đâu. so: các kỳ đem so; them: các kỳ chỉ để xem (vd cả năm ngoái).
 *  Mọi kỳ đều là số đúng, đủ tháng → ''. */
export function cauUoc(meta, so, them = []) {
    const thang = thangUoc(meta, ...so, ...them), thieu = chuThieu(meta, ...so, ...them), c = meta?.closed;
    return [
        thang ? `Số có dấu ≈ là <b>ước tính</b>: hệ thống cũ chỉ có số theo tháng nên ${thang}.` : '',
        thieu ? `<b>Thiếu số tháng ${thieu}</b>: không hệ thống nào có đủ, nên kỳ nào có tháng đó thì thấp hơn thực tế.` : '',
        !khongSo(meta, ...so) ? '' : c ? `Tăng trưởng tính đến hết tháng ${Number(c.to.slice(5, 7))} (${c.months} tháng đã trọn)${
            thang ? ', không dùng số ước tính' : ''}.` : thangThieu(meta, ...so).length ? 'Kỳ đem so có tháng thiếu số nên không tính tăng trưởng.'
            : 'Chưa đủ tháng trọn để so nên chưa có tăng trưởng.',
    ].filter(Boolean).join(' ');
}

/** Nguồn số của một kỳ có chạm số cũ, kết thúc ở ngày `den`. */
function nguon(meta, den) {
    const moc = meta.history.cutover;
    return String(den).slice(0, 7) <= moc ? 'số hệ thống cũ' : `số hệ thống cũ đến hết ${thangNam(moc)}, sau đó là số trên ERPNext`;
}

/** ds: [[khoá kỳ, tên, ngày cuối]] → "Cùng kỳ, Cả năm ngoái: số hệ thống cũ." Kỳ không chạm số cũ thì bỏ, kỳ cùng nguồn thì gộp. */
export function cauNguon(meta, ds) {
    const gop = new Map();
    ds.filter(([k]) => cuaSo(meta, k).used).forEach(([, ten, den]) => {
        const n = nguon(meta, den);
        gop.set(n, [...(gop.get(n) || []), ten]);
    });
    return [...gop].map(([n, ten]) => `${ten.join(', ')}: ${n}.`).join(' ');
}
