// Kỳ xem của Dòng tiền và Báo cáo tài chính: MỘT chuỗi, nằm ở ?ky= trên đường dẫn và gửi nguyên lên máy chủ (period ở bc/api/_so_cai.py).
//   2026-12 tháng · 2026-q4 quý · nam-2026 năm tài chính bắt đầu trong năm 2026 · 2026-12-01_2026-12-27 từ ngày đến ngày
// Không đụng tới trang, không nhập tệp nào.

const p2 = (n) => String(n).padStart(2, '0');
const tuIso = (s) => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const raIso = (d) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
/** Từ ngày a đến ngày b là bao nhiêu ngày: hai ngày liền nhau thì 1. */
export const soNgay = (a, b) => Math.round((tuIso(b) - tuIso(a)) / 864e5);
export const congNgay = (s, n) => { const d = tuIso(s); return raIso(new Date(d.getFullYear(), d.getMonth(), d.getDate() + n)); };
/** Tháng cách tháng m năm y đúng n tháng → "2026-11" */
const cachThang = (y, m, n) => { const k = y * 12 + m - 1 + n; return `${Math.floor(k / 12)}-${p2((k % 12) + 1)}`; };
const thangDauNam = () => window.BC_CONTEXT?.fy?.startMonth || 5;

/** "2026-12-29" → "29/12/2026"; trùng năm `nam` thì "29/12". */
export function ngay(s, nam) {
    const [y, m, d] = s.split('-').map(Number);
    return `${d}/${m}${y === nam ? '' : `/${y}`}`;
}
/** {from, to} → "1/12 – 29/12/2026"; một ngày thì "28/12/2026". */
export const doan = ({ from, to }) => (from === to ? ngay(to) : `${ngay(from, Number(to.slice(0, 4)))} – ${ngay(to)}`);

const THU = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
/** "2026-12-29" → "Thứ Ba" */
export const thu = (s) => THU[tuIso(s).getDay()];
/** Dòng nhỏ dưới tên kỳ ở các sổ: từ ngày nào đến ngày nào. Kỳ từ ngày đến ngày thì tên kỳ đã nói rồi, chỉ ghi thứ mấy hay bao nhiêu ngày, trừ khi ngày cuối chưa tới. */
export const phuKy = (p) => (p.kind !== 'range' || p.running ? doan(p) : p.from === p.to ? thu(p.to) : `${soNgay(p.from, p.to) + 1} ngày`);

/** Chuỗi kỳ → {loai: thang | quy | nam | khoang, …}; không đúng dạng thì null. */
export function doc(ky) {
    const s = String(ky || '');
    let m = /^([1-9]\d{3})-(0[1-9]|1[0-2])$/.exec(s);
    if (m) return { loai: 'thang', y: Number(m[1]), m: Number(m[2]) };
    m = /^([1-9]\d{3})-q([1-4])$/.exec(s);
    if (m) return { loai: 'quy', y: Number(m[1]), q: Number(m[2]) };
    m = /^nam-([1-9]\d{3})$/.exec(s);
    if (m) return { loai: 'nam', y: Number(m[1]) };
    m = /^(\d{4}-\d\d-\d\d)_(\d{4}-\d\d-\d\d)$/.exec(s);
    return m ? { loai: 'khoang', from: m[1], to: m[2] } : null;
}

/** Ngày đầu của kỳ. */
export function dau(ky) {
    const k = doc(ky);
    if (k.loai === 'khoang') return k.from;
    return `${k.y}-${p2(k.loai === 'thang' ? k.m : k.loai === 'quy' ? k.q * 3 - 2 : thangDauNam())}-01`;
}

/** Kỳ trên đường dẫn có dùng được không: viết sai, ngày không có thật, từ ngày sau đến ngày, kỳ chưa tới thì không. nay: hôm nay. */
export function hop(ky, nay) {
    const k = doc(ky), coThat = (s) => raIso(tuIso(s)) === s;
    return !!k && (k.loai !== 'khoang' || (coThat(k.from) && coThat(k.to) && k.from <= k.to)) && dau(ky) <= nay;
}

/** Kỳ liền trước (n = -1), liền sau (n = 1). Từ ngày đến ngày thì dời đúng bằng số ngày của nó. */
export function buoc(ky, n) {
    const k = doc(ky);
    if (k.loai === 'thang') return cachThang(k.y, k.m, n);
    if (k.loai === 'quy') { const [y, m] = cachThang(k.y, k.q * 3, n * 3).split('-'); return `${y}-q${Number(m) / 3}`; }
    if (k.loai === 'nam') return `nam-${k.y + n}`;
    const so = soNgay(k.from, k.to) + 1;
    return `${congNgay(k.from, n * so)}_${congNgay(k.to, n * so)}`;
}

/** Kỳ để mở Báo cáo tài chính, vốn không xem được từ ngày đến ngày: lúc đó lấy tháng của ngày cuối. */
export function kyTron(ky) {
    const k = doc(ky);
    return k.loai === 'khoang' ? k.to.slice(0, 7) : ky;
}

/** Tên kỳ: "Tháng 12/2026", "Quý 4/2026", "Năm tài chính 2026–2027", "1/12 – 27/12/2026" */
export function nhan(ky) {
    const k = doc(ky);
    if (k.loai === 'thang') return `Tháng ${k.m}/${k.y}`;
    if (k.loai === 'quy') return `Quý ${k.q}/${k.y}`;
    if (k.loai === 'nam') return thangDauNam() === 1 ? `Năm ${k.y}` : `Năm tài chính ${k.y}–${k.y + 1}`;
    return k.from === k.to ? `Ngày ${ngay(k.to)}` : doan(k);
}
/** Gọi kỳ đang xem: "tháng này", "quý này"… */
export const tenKy = (ky) => ({ thang: 'tháng', quy: 'quý', nam: 'năm', khoang: 'kỳ' }[doc(ky).loai]);
/** Gọi kỳ để so: so = prev là kỳ ngay trước, year là cùng kỳ năm trước. */
export function tenSo(ky, so) {
    const ten = tenKy(ky);
    return so !== 'year' ? `${ten} trước` : ten === 'năm' ? 'năm trước' : `cùng ${ten} năm trước`;
}

/** Gọi kỳ để so trong câu, theo câu trả lời của máy chủ: "tháng trước". Kỳ đang xem chưa hết thì kỳ để so cũng chỉ lấy ngần ấy ngày: "tháng trước tính đến 29/11";
 *  ngày 30/12 thì đã so với trọn tháng 11, chỉ gọi "tháng trước". */
export function kySo({ period, compare }) {
    const den = period.running && period.kind !== 'range' && congNgay(compare.to, 1) !== period.from ? ` tính đến ${ngay(compare.to, Number(period.to.slice(0, 4)))}` : '';
    return `${tenSo(period.key, compare.key)}${den}`;
}
export const hoa = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/** Các kỳ bấm nhanh; khoang: có kỳ từ ngày đến ngày không. */
export function nhanh(nay, khoang) {
    const [y, m] = nay.split('-').map(Number), thang = nay.slice(0, 7), nam = m >= thangDauNam() ? y : y - 1;
    return [[thang, 'Tháng này'], [buoc(thang, -1), 'Tháng trước'], [`${y}-q${Math.ceil(m / 3)}`, 'Quý này'],
        [`nam-${nam}`, thangDauNam() === 1 ? 'Năm nay' : 'Năm tài chính này'], ...(khoang ? [[`${cachThang(y, m, -11)}-01_${nay}`, '12 tháng qua']] : [])];
}

/** Đầu cột số, hai dòng ngắn: ["Tháng 12", "đến 29/12"]. a: {from, to}; khacNam: hai cột ở hai năm khác nhau thì ghi năm ở dòng trên. */
export function tenCot(ky, a, khacNam) {
    const { loai } = doc(ky), [y, m] = a.to.split('-').map(Number), den = `đến ${ngay(a.to, y)}`;
    if (loai === 'thang') return [khacNam ? `${m}/${y}` : `Tháng ${m}`, den];
    if (loai === 'quy') return [khacNam ? `Q${Math.ceil(m / 3)}/${y}` : `Quý ${Math.ceil(m / 3)}`, den];
    const d = Number(a.from.slice(0, 4));
    return [thangDauNam() === 1 ? `Năm ${d}` : `${d}–${String(d + 1).slice(2)}`, den];
}
