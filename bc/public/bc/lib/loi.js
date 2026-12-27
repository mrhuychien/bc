// Lỗi của máy chủ, của mạng, của trình duyệt → câu tiếng Việt người xem hiểu được, kèm nút làm được việc tiếp theo.
// Không nhập mô-đun nào: tab mở từ trước lần cập nhật chạy tệp này cạnh lib/api.js và components/ bản cũ.

export const HET_PHIEN = 'Phiên đăng nhập đã hết. Tải lại trang để vào lại.';
export const CHUA_CAP_NHAT = 'Máy chủ chưa cập nhật xong phần này. Thử lại sau ít phút.';
const MANG = 'Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.';
const MAY_CHU = 'Máy chủ gặp lỗi. Thử lại sau ít phút.';
const TU_CHOI = 'Máy chủ từ chối yêu cầu này. Tải lại trang rồi thử lại.';
const TRANG = 'Trang gặp lỗi khi hiện số liệu. Tải lại trang rồi xem lại.';
const tiengViet = (chu) => /[\u00c0-\u1ef9]/.test(chu);   // có dấu: câu do app soạn cho người xem

/** ma: mã trả lời, 0 = không có câu trả lời nào đọc được. chu: câu máy chủ gửi cho người xem, có thể trống. → [câu, việc]. */
function xet(ma, chu) {
    if (!ma) return [MANG, 'thu-lai'];
    const neuHam = chu.includes('bc.api.');   // câu của Frappe theo ngôn ngữ của người xem, chỉ tên hàm là không đổi
    // 403 nêu tên hàm: máy chủ coi là khách vãng lai, tức đã hết phiên. 400: mã của phiên cũ, người xem vừa đăng nhập lại ở thẻ khác.
    if (ma === 401 || ma === 400 || (ma === 403 && neuHam)) return [HET_PHIEN, 'tai-trang'];
    if (neuHam) return [CHUA_CAP_NHAT, 'thu-lai'];   // máy chủ chưa có hàm này
    const ban = ma >= 500 || ma === 429;
    if (tiengViet(chu)) return [chu, ban ? 'thu-lai' : ''];
    if (ma === 403) return [TU_CHOI, 'tai-trang'];
    return [chu && !ban ? `Máy chủ báo lỗi: ${chu}` : MAY_CHU, 'thu-lai'];
}

function cauMayChu(ma, data) {
    try {
        const dau = JSON.parse(data._server_messages).map((m) => { try { return JSON.parse(m).message; } catch { return m; } }).filter(Boolean)[0];
        if (dau) return String(dau).replace(/<[^>]+>/g, '');
    } catch { /* không kèm câu nào */ }
    // "module.Lớp: câu". Từ 500 là lời của Python, không phải câu cho người xem.
    return ma < 500 ? String(data?.exception || '').split(':').slice(1).join(':').trim() : '';
}

/** Câu trả lời hỏng của máy chủ → Error có message là câu đã đổi; viec: 'thu-lai', 'tai-trang', hoặc '' khi làm lại cũng vậy. */
export function loiMayChu(ma, data) {
    const [cau, viec] = xet(ma, cauMayChu(ma, data));
    return Object.assign(new Error(cau), { status: ma, excType: data?.exc_type, viec });
}

/** Lỗi bắt được ở màn → { cau, viec }. */
export function doiLoi(err) {
    const chu = String(err?.message ?? err ?? '');
    const ra = (cau, viec) => ({ cau, viec });
    if (err?.viec !== undefined) return ra(chu, err.viec);
    // Hai dòng dưới: lỗi nguyên bản của lib/api.js cũ, trong tab mở từ trước.
    if (err?.status) return ra(...xet(err.status, err.status >= 500 || /^Lỗi máy chủ \(\d+\)$/.test(chu) ? '' : chu));
    if (err instanceof TypeError && /fetch|load failed|network|connection/i.test(chu)) return ra(...xet(0));
    if (err instanceof Error && !tiengViet(chu)) { console.error(err); return ra(TRANG, 'tai-trang'); }   // lỗi trong mã của màn, của thư viện
    return ra(chu, '');
}

export const nutLoi = (viec) => ({
    'thu-lai': '<button type="button" class="bc-btn bc-mt-2" data-thu-lai>Thử lại</button>',
    'tai-trang': '<button type="button" class="bc-btn bc-btn-primary bc-mt-2" data-tai-trang>Tải lại trang</button>',
}[viec] || '');

/** Câu có bảo tải lại trang không: chỗ hiện câu mà không vẽ khối lỗi (câu báo nổi, lời báo cạnh nút) thì kèm luôn nút đó. */
export const baoTaiTrang = (cau) => /tải lại trang/i.test(cau);

/** goc: khối vừa vẽ câu lỗi. Nút Thử lại ở đó chỉ chạy lam, giữ tháng đang chọn và các khối khác; không gọi hàm này thì Thử lại vẽ lại cả màn.
 *  Bấm rồi thì nút chờ tới khi lam vẽ lại khối (hỏng nữa thì khối mới có nút mới): bấm dồn không thành nhiều lượt chạy chồng nhau. */
export function thuLai(goc, lam) {
    const nut = goc?.querySelector('[data-thu-lai]');
    nut?.addEventListener('click', (e) => {
        e.preventDefault();
        nut.disabled = true;
        nut.textContent = 'Đang tải…';
        const xong = window.BC.router.giuCho?.();   // Quay lại đúng lúc hỏng thì trang còn ngắn: tải được là về chỗ đang xem
        Promise.resolve().then(lam).finally(xong);
    });
}

document.addEventListener('click', (e) => {
    if (e.defaultPrevented) return;
    if (e.target.closest('[data-tai-trang]')) {
        try { sessionStorage.setItem('bc_ve_man', location.hash); } catch { /* private mode */ }   // trang đăng nhập làm mất phần sau dấu #
        location.reload();
    } else if (e.target.closest('[data-thu-lai]')) window.BC.router.reload();
});
