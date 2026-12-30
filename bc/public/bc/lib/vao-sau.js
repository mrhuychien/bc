// Bấm vào trang trong (sổ một tài khoản, chi tiết một khoản) rồi quay ra. Trang trong có dòng "‹ Dòng tiền" ở đầu: vào từ màn ngoài thì bấm nó là Quay lại,
// về đúng chỗ đang đọc; mở từ liên kết người khác gửi thì chưa có gì để quay lại, nó mở màn ngoài ở cùng kỳ.

import { daChon, nhoChon } from './nho-chon.js';

export const bamThuong = (e) => !(e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey);   // bấm kèm phím là mở thẻ mới: để trình duyệt lo
/** Vừa kéo chuột bôi đen chữ trong khối này để chép một con số: không phải bấm. */
export function dangBoiDen(el) {
    const s = window.getSelection();
    return !!s && !s.isCollapsed && el.contains(s.anchorNode);
}

/** Người xem mở được mảng này không (mã mảng: lib/nav.js); quản trị thì luôn mở được, kể cả đang ẩn. */
export function moDuoc(mang) {
    const c = window.BC_CONTEXT || {};
    return !!c.isSysManager || !(c.hiddenSections || []).includes(mang);
}

/** Đổi địa chỉ của màn đang xem mà không vẽ lại màn, không thêm mục lịch sử. */
export function doiDuong(url) {
    if (location.hash === url) return;
    try { history.replaceState(history.state, '', url); } catch { /* Safari: quá 100 lần trong 30 giây */ }
}

/** Vừa bấm là thứ nằm dưới con trỏ đổi ngay (sang trang khác, mở hộp, đóng hộp): bấm đúp thì lần thứ hai không được trúng thứ vừa hiện ra ở đúng chỗ đó.
 *  con: thứ ấy còn đó không (mở hộp, bấm Esc rồi bấm mở lại ngay thì là bấm thật). */
export function boLanHai(e, con = () => true) {
    if (!e.detail) return;   // bấm bằng bàn phím
    const bo = (x) => {
        if (!con() || x.timeStamp - e.timeStamp >= 500 || Math.hypot(x.clientX - e.clientX, x.clientY - e.clientY) >= 30) return;
        x.preventDefault();
        x.stopPropagation();
    };
    document.addEventListener('click', bo, true);
    setTimeout(() => document.removeEventListener('click', bo, true), 3000);   // máy chậm: lần bấm thứ hai có khi đợi vẽ xong màn mới tới lượt
}

/** Ở màn ngoài. goc: khối chứa các liên kết a[data-sau], data-sau là tên riêng của từng liên kết. */
export function noiVaoSau(goc) {
    goc.addEventListener('click', (e) => {
        const a = e.target.closest('a[href^="#"]');
        if (!a || !bamThuong(e)) return;
        boLanHai(e);
        if (a.dataset.sau === undefined) return;   // sang mảng khác, không phải trang trong: để trình duyệt tự đi
        e.preventDefault();
        nhoChon('vua', a.dataset.sau);
        location.hash = a.getAttribute('href').slice(1);
        try { history.replaceState({ ...history.state, bcTu: true }, ''); } catch { /* như trên */ }
    });
}
/** Ở màn ngoài, khi vừa vẽ xong: con trỏ bàn phím về dòng đã bấm lúc nãy. */
export function veDongVua(goc) {
    const vua = daChon('vua');
    if (vua === undefined) return;
    nhoChon('vua', undefined);
    [...goc.querySelectorAll('a[data-sau]')].find((a) => a.dataset.sau === vua)?.focus({ preventScroll: true });
}
/** Ở trang trong. a: dòng "‹ …" ở đầu trang. */
export function noiQuayRa(a) {
    a.addEventListener('click', (e) => {
        if (!bamThuong(e)) return;
        boLanHai(e);   // ở màn ngoài, đúng chỗ đó thường là nút ‹ đổi kỳ
        if (!history.state?.bcTu) return;   // mở từ liên kết: để trình duyệt đi theo href
        e.preventDefault();
        history.back();
    });
}
