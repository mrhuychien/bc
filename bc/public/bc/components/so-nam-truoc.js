// "So với năm trước" của ba bảng doanh số bán ra — Tỉnh thành, và Ngành hàng, Top khách hàng ở Tổng quan: các cột kỳ so + dòng tổng cho
// dataTable, ghi chú nguồn số. Máy chủ (hist = 1; bc/api/_ls_kd.py › _so_sanh) trả ở mỗi dòng same_period / last_year / growth, tổng ba kỳ ở
// meta.compare; kỳ nào nằm ở hệ thống cũ thì kèm meta.history, meta.closed và theo luật hiển thị của lib/so-cu.js: số ước tính có ≈,
// rút gọn, không màu; tăng trưởng khi đó là của cặp tháng đã trọn, hai số của cặp ghi nhỏ ngay dưới phần trăm (phần trăm không tính từ hai
// cột bên cạnh, có khi trái chiều với chúng).

import { fmtMoney, fmtNum, growthClass, growthText } from '../lib/format.js';
import * as cu from '../lib/so-cu.js';

/** Có số năm trước nào để đem so không. Không có (năm đầu dùng phần mềm, chưa nạp số cũ) hay payload chưa có kỳ so (máy chủ cũ, tab mở từ
 *  trước) → màn vẽ như khi chưa có tính năng này. */
export const coNamTruoc = (meta) => !!(meta?.compare && (meta.compare.same_period || meta.compare.last_year));

/** Hai kỳ không so thẳng được → cặp đủ tháng (meta.closed) nếu có. */
const capTron = (meta) => (cu.khongSo(meta, 'current', 'same_period') ? meta.closed : null) || null;

/** Cột cho dataTable. k, nhan: khoá và nhãn của số năm nay.
 *  → {nay: cột năm nay, so: [cùng kỳ, tăng trưởng, cả năm ngoái], tong: {khoá cột: ô của dòng tổng}, cls: lớp của khung bảng}.
 *  Bảng có thêm cột số nào khác thì cột đó mang cls 'bc-hep-an': điện thoại chỉ đủ chỗ cho bốn cột (shell.css › .bc-bang-so). */
export function cotNamTruoc(meta, k, nhan) {
    const c = capTron(meta), kt = c ? 'growth_closed' : 'growth';
    const so = (v) => `<span class="bc-so-du">${fmtNum(v)}</span><span class="bc-so-gon" hidden>${fmtMoney(v)}</span>`;
    const tien = (v) => fmtMoney(v).replace(/ /g, '&nbsp;');
    const tang = (v, nay, truoc) => `<span class="${growthClass(v)}">${growthText(v)}</span>${
        c && (nay || truoc) ? `<div class="bc-muted cu-nho">${tien(nay)} / ${tien(truoc)}</div>` : ''}`;
    const tong = { [kt]: c ? tang(c.growth, c.current, c.same_period) : tang(meta.compare.growth) };
    const cot = (ky, key, label) => {
        const uoc = cu.laUoc(meta, ky);
        tong[key] = uoc ? cu.tienUoc(meta.compare[ky]) : so(meta.compare[ky]);
        return { key, label: `${uoc ? '≈ ' : ''}${label}`, render: (r) => (uoc ? `<span class="bc-muted">${cu.tienUoc(r[key])}</span>` : so(r[key])) };
    };
    return {
        nay: cot('current', k, nhan),
        so: [cot('same_period', 'same_period', 'Cùng kỳ'),
            { key: kt, label: c ? `Tăng trưởng (${c.label})` : 'Tăng trưởng', trongCuoi: true, render: (r) => tang(r[kt], r.cur_closed, r.sp_closed) },
            cot('last_year', 'last_year', 'Cả năm ngoái')],
        tong, cls: 'bc-bang-so',
    };
}

/** Tăng trưởng của một dòng kèm nhãn: ["Tăng trưởng (hết T11)", 12.3 | null]. */
export function tangCuaDong(meta, r) {
    const c = capTron(meta);
    return c ? [`Tăng trưởng (${c.label})`, r.growth_closed] : ['Tăng trưởng', r.growth];
}

/** Câu đứng ngay trên bảng khi phần trăm không tính từ hai cột bên cạnh: tính trên những tháng nào, hay vì sao chưa có. Hai kỳ so thẳng
 *  được → ''. */
export function cauTangTruong(meta) {
    if (!cu.khongSo(meta, 'current', 'same_period')) return '';
    const c = meta.closed;
    if (c) return `Tăng trưởng so ${c.months} tháng đã trọn, đến hết tháng ${Number(c.to.slice(5, 7))}; dưới phần trăm là năm nay / cùng kỳ của các tháng đó.`;
    return cu.thangThieu(meta, 'current', 'same_period').length ? 'Chưa tính tăng trưởng vì kỳ đem so có tháng thiếu số.'
        : 'Chưa tính tăng trưởng vì chưa có tháng nào trọn để so.';
}

/** Tỷ trọng (%) của một dòng ở hai vế của tăng trưởng: [năm nay, cùng kỳ, "hết T11" khi là cặp đủ tháng]; hai kỳ không so được, hay
 *  một vế là 0 → null. */
export function tyTrongHaiKy(meta, r, k) {
    const c = capTron(meta), q = c || meta.compare;
    if ((!c && cu.khongSo(meta, 'current', 'same_period')) || !q.current || !q.same_period) return null;
    const [nay, truoc] = c ? [r.cur_closed, r.sp_closed] : [r[k], r.same_period];
    return [nay / q.current * 100, truoc / q.same_period * 100, c ? c.label : ''];
}

/** Kỳ nào nằm ở hệ thống cũ, vì sao có dấu ≈, thiếu số tháng nào, tăng trưởng lấy từ đâu. Không kỳ nào chạm số cũ → ''. */
export function ghiChuSoCu(meta) {
    if (!meta?.history) return '';
    const fy = meta.fy, uoc = cu.cauUoc(meta, ['current', 'same_period'], ['last_year']);
    const nguon = cu.cauNguon(meta, [['current', 'Năm nay', fy.to_date], ['same_period', 'Cùng kỳ', fy.sp_end], ['last_year', 'Cả năm ngoái', fy.ly_end]]);
    return uoc ? `<div class="bc-alert bc-mt-3">${uoc} ${nguon}</div>` : `<div class="bc-note">${nguon}</div>`;
}
