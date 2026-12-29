// Thanh chọn kỳ của Dòng tiền, Báo cáo tài chính và các trang trong của hai mảng đó: ‹ Tháng 12/2026 ▾ ›. Bấm chữ ở giữa thì mở hộp chọn: kỳ bấm nhanh, tháng,
// quý, từ ngày đến ngày, so với kỳ nào. Kỳ đang xem nằm ở ?ky= nên gửi được liên kết, Quay lại vẫn đúng kỳ, bấm vào trang trong thì mang theo.

import * as K from '../lib/ky.js';
import { escapeHtml, todayISO } from '../lib/format.js';
import { thuLai } from '../lib/loi.js';
import { doiDuong } from '../lib/vao-sau.js';
import { errorState } from './empty-state.js';
import { closeModal, showModal } from './modal.js';

const homNay = () => window.BC_CONTEXT?.fy?.toDate || todayISO();

/** Kỳ của màn lúc mở, theo đường dẫn; không có hay không dùng được thì tháng này. khoang: màn có xem được từ ngày đến ngày không.
 *  → {ky, tuChon: người xem đã chọn kỳ chưa, so: so với kỳ nào, d: số đang hiện}. Chưa chọn thì gọi máy chủ không kèm kỳ: "tháng này" là theo ngày của máy chủ. */
export function kyDau(query, khoang = true) {
    const dung = K.hop(query.ky, homNay()) && (khoang || K.doc(query.ky).loai !== 'khoang');
    return { ky: dung ? query.ky : homNay().slice(0, 7), tuChon: dung, so: query.so === 'year' ? 'year' : 'prev', d: null };
}
/** Phần ?ky=, &so= trên đường dẫn của màn. */
export const thamSo = (st) => [st.tuChon && `ky=${st.ky}`, st.so === 'year' && 'so=year'].filter(Boolean);

function thanhKy({ ky, phu, nay, dau }) {
    const sau = K.dau(K.buoc(ky, 1)) > nay, truoc = !!dau && K.dau(ky) <= dau;
    return `<div class="bc-tc-ky" role="group" aria-label="Kỳ xem">
        <button type="button" class="bc-tc-ky-nut" data-ky-buoc="-1" ${truoc ? 'disabled' : ''} aria-label="Kỳ trước: ${escapeHtml(K.nhan(K.buoc(ky, -1)))}">‹</button>
        <button type="button" class="bc-tc-ky-giua" data-ky-mo aria-haspopup="dialog">
            <span class="bc-tc-ky-chu">${escapeHtml(K.nhan(ky))}<span class="bc-tc-ky-mui" aria-hidden="true"> ▾</span></span>
            <span class="bc-tc-ky-phu">${phu || '&nbsp;'}</span></button>
        <button type="button" class="bc-tc-ky-nut" data-ky-buoc="1" ${sau ? 'disabled' : ''} aria-label="${sau ? 'Kỳ sau chưa tới' : `Kỳ sau: ${escapeHtml(K.nhan(K.buoc(ky, 1)))}`}">›</button>
    </div>`;
}

/**
 * Nối thanh kỳ với màn: đổi kỳ thì đổi đường dẫn và tải lại, câu trả lời tới muộn thì bỏ, hỏng thì báo ngay tại chỗ.
 * goc, than: khối của thanh kỳ và khối nội dung. st: kyDau(). url(): đường dẫn ứng với st. goi(): Promise của số liệu. ve(d, song): vẽ vào than, song() = lượt
 * này còn là lượt mới nhất. cho: khung chờ lần đầu. phu(d): dòng chữ nhỏ dưới tên kỳ. coSo: có chọn "so với". khoang: có từ ngày đến ngày. quen(): người xem chọn kỳ
 * khác, lọc khác thì quên những gì không còn đúng nữa (dòng đang mở, số dòng đã hiện thêm).
 * → {tai(): tải; doi({ky, so, …}): người xem đổi lựa chọn; veLai(): vẽ lại số đang có}
 */
export function manKy({ goc, than, st, isCurrent, url, goi, ve, cho, phu, coSo = false, khoang = true, quen = null }) {
    let luot = 0, hong = false;
    const nay = () => st.d?.meta.today || homNay();
    const veThanh = (chu) => {
        const nut = goc.contains(document.activeElement) ? document.activeElement : null;   // vẽ lại thì giữ con trỏ bàn phím ở đúng nút đó
        goc.innerHTML = thanhKy({ ky: st.ky, phu: chu, nay: nay(), dau: st.d?.meta.first_day });
        if (nut) (goc.querySelector(`[data-ky-buoc="${nut.dataset.kyBuoc}"]:enabled`) || goc.querySelector('[data-ky-mo]')).focus({ preventScroll: true });
    };
    const tai = async () => {
        const so = ++luot, song = () => isCurrent() && so === luot;
        veThanh('Đang tải…');
        const cham = setTimeout(() => { if (song()) goc.querySelector('.bc-tc-ky-phu').textContent = 'Đang đọc sổ cái, đợi thêm vài giây…'; }, 3000);
        if (st.d && !hong) than.classList.add('bc-tc-cho');
        else than.innerHTML = cho;
        hong = false;
        try {
            const d = await goi().finally(() => clearTimeout(cham));   // có số rồi thì thôi báo chậm, dù biểu đồ còn đợi thư viện
            if (!song()) return;
            st.d = d;
            st.ky = d.period.key;
            veThanh(phu(d));
            than.classList.remove('bc-tc-cho');
            await ve(d, song);
        } catch (e) {
            if (!song()) return;
            hong = true;
            veThanh('');
            than.classList.remove('bc-tc-cho');
            than.innerHTML = errorState(e);
            thuLai(than, tai);
        }
    };
    const doi = (x) => {
        Object.assign(st, x, x.ky ? { tuChon: true } : {});
        quen?.();
        doiDuong(url());
        return tai();
    };
    const veLai = () => {
        if (!st.d || hong || than.classList.contains('bc-tc-cho')) return null;   // đang tải thì lát nữa tự vẽ
        const so = luot;
        veThanh(phu(st.d));
        return ve(st.d, () => isCurrent() && so === luot);
    };
    goc.addEventListener('click', (e) => {
        const b = e.target.closest('[data-ky-buoc]');
        if (b) doi({ ky: K.buoc(st.ky, Number(b.dataset.kyBuoc)) });
        else if (e.target.closest('[data-ky-mo]')) moHop({ st, nay: nay(), dau: st.d?.meta.first_day, coSo, khoang, doi });
    });
    return { tai, doi, veLai };
}

const nutChon = (cls, thuocTinh, chu, dang, khoa = false) =>
    `<button type="button" class="${cls} ${dang ? 'bc-active' : ''}" aria-pressed="${dang}" ${thuocTinh} ${khoa ? 'disabled' : ''}>${escapeHtml(chu)}</button>`;

function moHop({ st, nay, dau, coSo, khoang, doi }) {
    const { ky, so } = st, k = K.doc(ky), namNay = Number(nay.slice(0, 4)), namDau = dau ? Number(dau.slice(0, 4)) : 0;
    let nam = Number((k.loai === 'khoang' ? k.to : K.dau(ky)).slice(0, 4));
    const luoi = () => {
        const o = (ma, chu) => nutChon('bc-tc-o', `data-ky="${ma}"`, chu, ma === ky, K.dau(ma) > nay || (!!dau && K.dau(K.buoc(ma, 1)) <= dau));
        return `<div class="bc-tc-nam">
                <button type="button" class="bc-tc-ky-nut" data-nam="-1" aria-label="Năm trước" ${nam <= namDau ? 'disabled' : ''}>‹</button>
                <b aria-live="polite">Năm ${nam}</b>
                <button type="button" class="bc-tc-ky-nut" data-nam="1" aria-label="Năm sau" ${nam >= namNay ? 'disabled' : ''}>›</button></div>
            <div class="bc-tc-luoi">${Array.from({ length: 12 }, (_, i) => o(`${nam}-${String(i + 1).padStart(2, '0')}`, `Tháng ${i + 1}`)).join('')}
                ${[1, 2, 3, 4].map((q) => o(`${nam}-q${q}`, `Quý ${q}`)).join('')}</div>`;
    };
    const [tu, den] = k.loai === 'khoang' ? [k.from, k.to] : [K.dau(ky), st.d?.period.to || nay];
    const el = showModal({ title: 'Chọn kỳ xem', body: `<div class="bc-tc-hop">
        <div class="bc-tc-chips">${K.nhanh(nay, khoang).map(([ma, ten]) => nutChon('bc-tc-chip', `data-ky="${ma}"`, ten, ma === ky)).join('')}</div>
        <div data-luoi>${luoi()}</div>
        ${khoang ? `<form class="bc-tc-khoang" novalidate>
            <div class="bc-tc-tu-den">
                <label>Từ ngày <input type="date" class="bc-input" name="tu" value="${tu}" max="${nay}"></label>
                <label>Đến ngày <input type="date" class="bc-input" name="den" value="${den}" max="${nay}"></label>
                <button class="bc-btn bc-btn-primary">Xem</button>
            </div>
            <div class="bc-tc-sai" role="alert" hidden></div>
        </form>` : ''}
        ${coSo ? `<div class="bc-tc-nho">So với</div><div class="bc-tc-chips">${[['prev', 'Kỳ ngay trước'], ['year', 'Cùng kỳ năm trước']].map(([ma, ten]) =>
            nutChon('bc-tc-chip', `data-so="${ma}"`, ten, ma === so)).join('')}</div>` : ''}
    </div>` });
    const chon = (x) => { closeModal(); doi(x); };
    el.addEventListener('click', (e) => {
        const n = e.target.closest('[data-nam]'), b = e.target.closest('[data-ky]'), s = e.target.closest('[data-so]');
        if (n) {
            nam += Number(n.dataset.nam);
            el.querySelector('[data-luoi]').innerHTML = luoi();
            (el.querySelector(`[data-nam="${n.dataset.nam}"]:enabled`) || el.querySelector('[data-nam]:enabled'))?.focus();
        } else if (b) chon({ ky: b.dataset.ky });
        else if (s) chon({ so: s.dataset.so });
    });
    el.querySelector('form')?.addEventListener('submit', (e) => {
        e.preventDefault();
        const f = e.target, a = f.tu, b = f.den, thieu = (x) => x.validity.badInput || !/^\d{4}-\d\d-\d\d$/.test(x.value), sai = f.querySelector('.bc-tc-sai');
        const loi = thieu(a) || thieu(b) ? 'Ngày chưa đủ hoặc không có thật.' : a.value > b.value ? 'Từ ngày phải trước đến ngày.' : a.value > nay ? 'Từ ngày chưa tới.' : '';
        sai.textContent = loi;
        sai.hidden = !loi;
        if (!loi) chon({ ky: `${a.value}_${b.value > nay ? nay : b.value}` });
        else (thieu(b) && !thieu(a) ? b : a).focus();
    });
}
