// Lựa chọn của người xem ở từng màn: tháng, thẻ, ngày đang mở, chữ đang tìm, trang và cách sắp xếp của bảng. Cất theo mục lịch sử, trong
// history.state.bcChon của đúng mục đó: Quay lại, Tiến, Làm mới, tải lại trang thì còn nguyên như lúc rời đi; mở từ menu là mục mới, chưa có gì.
//
// Tệp này không nhập gì của tệp khác: tab mở từ trước lần cập nhật giữ các mô-đun cũ mà vẫn xin tệp này khi mở một màn.

const CHO = 500;         // Safari chỉ cho ghi lịch sử chừng 100 lần trong 30 giây: gõ từng chữ, lật trang liên tiếp thì gộp thành một lần ghi
const KHOA = 'bc_chon';
const muc = docMuc();    // số của mục (history.state.bcCho, lib/cho-cuon.js đặt) → {tên: giá trị}. Đây là bản đang dùng, history.state chép theo sau
let hen = 0;             // lần chép sắp tới; 0: không còn gì phải chép

function docMuc() {
    try { return new Map(JSON.parse(sessionStorage.getItem(KHOA) || '[]')); } catch { return new Map(); }
}

const so = () => history.state?.bcCho;

function dat(id, chon) {
    muc.delete(id);   // mục vừa dùng xuống cuối sổ: đầy thì bỏ mục lâu không dùng nhất, history.state của mục đó vẫn còn
    muc.set(id, chon);
    if (muc.size > 100) muc.delete(muc.keys().next().value);
}

function cuaMuc() {
    const id = so();
    if (!id) return {};   // Safari vừa từ chối ghi số của mục này: thôi không nhớ
    if (!muc.has(id)) dat(id, { ...history.state.bcChon });
    return muc.get(id);
}

function chep() {
    clearTimeout(hen);
    hen = 0;
    const chon = muc.get(so());
    if (!chon || JSON.stringify(chon) === JSON.stringify(history.state.bcChon || {})) return;
    try { history.replaceState({ ...history.state, bcChon: chon }, ''); } catch { /* quá 100 lần trong 30 giây: còn bản ở `muc` */ }
}
function henChep() {
    clearTimeout(hen);
    hen = setTimeout(chep, CHO);
}
// Chép nốt trước khi rời đi: bấm một liên kết, ẩn trang. Bấm nút Quay lại của trình duyệt thì không có gì báo trước: khi nào về lại mục đó thì chép.
const chepNot = () => { if (hen) chep(); };
document.addEventListener('click', (e) => { if (e.target.closest?.('a[href]')) chepNot(); }, true);
document.addEventListener('visibilitychange', () => { if (document.hidden) chepNot(); });
window.addEventListener('popstate', henChep);
// Trang đang đóng, đang tải lại thì trình duyệt không nhận thay đổi của history.state nữa: gửi qua sessionStorage cho lần tải sau. Trang đã hiện ra thì chép
// vào history.state rồi bỏ bản gửi đi, kẻo nhân đôi thẻ, hay trang bị sập, thì lần tải đó lại nhận một bản cũ.
window.addEventListener('pagehide', () => { try { sessionStorage.setItem(KHOA, JSON.stringify([...muc])); } catch { /* bị chặn: chỉ mất lựa chọn của nửa giây cuối */ } });
window.addEventListener('pageshow', () => { henChep(); try { sessionStorage.removeItem(KHOA); } catch { /* bị chặn thì cũng chưa cất gì */ } });

/** Người xem đã chọn gì ở mục lịch sử này; chưa chọn (vừa mở từ menu) thì undefined. */
export const daChon = (ten) => cuaMuc()[ten];

/** Nhớ một lựa chọn của mục lịch sử đang xem; undefined: quên đi. Gọi theo từng phím gõ cũng được. */
export function nhoChon(ten, giaTri) {
    const chon = cuaMuc();
    if (JSON.stringify(chon[ten]) === JSON.stringify(giaTri)) return;
    if (giaTri === undefined) delete chon[ten];
    else chon[ten] = giaTri;
    henChep();
}

/** Lựa chọn mà màn vốn giữ từ lần mở trước (tháng, thẻ con): mục đã có thì theo mục, mục mới thì vẫn là `dang`, và nhớ luôn: lần mở sau mà chọn khác đi thì
 *  Quay lại mục này vẫn thấy như cũ. */
export function giuChon(ten, dang) {
    const cu = daChon(ten);
    if (cu !== undefined) return cu;
    nhoChon(ten, dang);
    return dang;
}

/** Như trên với các mục `ten` trong `state` của màn. Gọi lúc bắt đầu vẽ màn. */
export const layChon = (state, ...ten) => ten.forEach((t) => { state[t] = giuChon(t, state[t]); });
/** Người xem đổi một mục trong `state` của màn. */
export function doiChon(state, ten, giaTri) {
    state[ten] = giaTri;
    nhoChon(ten, giaTri);
}

/** lib/cho-cuon.js gọi khi có mục mới `sang`: nhận các lựa chọn của mục `tu`, không có `tu` thì bắt đầu trống. */
export function mangTheo(sang, tu) {
    dat(sang, { ...muc.get(tu) });
    henChep();
}
