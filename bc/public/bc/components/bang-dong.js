// Bảng của Báo cáo tài chính: khoản mục | kỳ này | kỳ để so | tăng, giảm. Bấm một dòng thì mở ra các tài khoản cộng lại thành nó, bấm tài khoản thì sang sổ
// của tài khoản đó; dòng chỉ gồm một tài khoản thì sang thẳng sổ. Điện thoại và máy tính cùng một bảng, cột .bc-tc-rong chỉ hiện ở màn rộng (shell.css).

import { escapeHtml, fmtMoneyFull, fmtNum } from '../lib/format.js';
import { bamThuong, boLanHai, dangBoiDen } from '../lib/vao-sau.js';

/** Đơn vị chung của cả bảng, theo số lớn nhất: cột nào cũng cộng dọc được. */
export function donVi(cacSo) {
    const lon = Math.max(0, ...cacSo.map((v) => Math.abs(v || 0)));
    return lon >= 1e8 ? { chia: 1e6, ten: 'triệu đồng' } : lon >= 1e5 ? { chia: 1e3, ten: 'nghìn đồng' } : { chia: 1, ten: 'đồng' };
}
const trong = (v) => v === null || v === undefined;

/** Một ô số, rê chuột thấy đủ từng đồng. doAm: tô đỏ khi âm; chỉ dùng cho dòng lãi, hao mòn hay hàng trả lại vốn là số trừ. */
export function so(v, dv, doAm) {
    if (trong(v)) return '<span class="bc-tc-mo">–</span>';
    if (Math.abs(v) < 0.5) return '<span class="bc-tc-mo">0</span>';
    const x = Math.round(v / dv.chia);
    return `<span title="${fmtMoneyFull(v)}"${x < 0 && doAm ? ' class="bc-tc-am"' : ''}>${fmtNum(x)}</span>`;
}
/** Chênh lệch có dấu. tot: tăng là tốt 1, tăng là xấu -1, không khen chê 0. */
function lech(nay, truoc, dv, tot = 0) {
    if (trong(truoc)) return '';
    const x = Math.round((nay - truoc) / dv.chia);
    return `<span class="${!x || !tot ? 'bc-tc-mo' : x * tot > 0 ? 'bc-up' : 'bc-down'}">${x > 0 ? '+' : ''}${fmtNum(x)}</span>`;
}
/** Tên dòng kèm mũi tên; mũi tên dính với chữ cuối nên không rơi một mình xuống dòng dưới. Chữ cuối quá dài thì để nó tự ngắt, không thì bảng rộng quá màn điện thoại. */
export function coMui(ten, mui) {
    const i = ten.lastIndexOf(' '), cuoi = ten.slice(i + 1), m = `<span class="bc-tc-mui" aria-hidden="true">${mui}</span>`;
    return cuoi.length > 14 ? escapeHtml(ten) + m : `${i < 0 ? '' : `${escapeHtml(ten.slice(0, i))} `}<span class="bc-tc-lien-chu">${escapeHtml(cuoi)}${m}</span>`;
}

/**
 * id: id của bảng trên trang. cot: [đầu cột kỳ này, đầu cột kỳ để so | null], mỗi đầu cột là [dòng trên, dòng dưới]; null thì bỏ hẳn cột.
 * dong: [{key, label, hint, op: undefined | '' | '+' | '-' | '=', tong, tot, am: tô đỏ khi âm, amount, prev,
 *   accounts: [{key | null, no, name, amount, prev, hint, am}]}].
 * dv: donVi(). mo: Set id các dòng đang mở. duong(tài khoản) → đường dẫn sổ, '' là không mở được. chia: số để ra cột "% doanh thu", 0 thì không có cột đó.
 */
export function bangDong({ id, cot, dong, dv, mo, duong, chia = 0 }) {
    const o = (x, tot, am) => `<td class="bc-tc-nay">${so(x.amount, dv, am)}</td>
        ${chia ? `<td class="bc-tc-rong bc-tc-phu-so">${fmtNum(x.amount / chia * 100)}%</td>` : ''}
        ${cot[1] ? `<td class="bc-tc-truoc">${so(x.prev, dv, am)}</td><td class="bc-tc-lech">${lech(x.amount, x.prev, dv, tot)}</td>` : ''}`;
    const con = (t, cha) => {
        const url = duong(t), chu = `<span class="bc-tc-dau"></span><span class="bc-tc-ten">${url ? coMui(t.name, '›') : escapeHtml(t.name)}
            ${t.no || t.hint ? `<small>${escapeHtml([t.no, t.hint].filter(Boolean).join(', '))}</small>` : ''}</span>`;
        return `<tr class="${url ? 'bc-tc-bam' : ''}"><th scope="row">${url
            ? `<a class="bc-tc-nut" data-sau="${escapeHtml(`${id}-${cha}-${t.key}`)}" href="${url}">${chu}</a>` : `<span class="bc-tc-nut">${chu}</span>`}</th>${o(t, 0, t.am)}</tr>`;
    };
    const hang = (x) => {
        const tk = x.accounts || [], mot = tk.length === 1 && duong(tk[0]), nhieu = !!tk.length && !mot, idc = `${id}-${x.key}`, dang = nhieu && mo.has(idc);
        const dau = x.op === undefined ? '' : `<span class="bc-tc-dau" aria-hidden="true">${{ '-': '−', '+': '+', '=': '=' }[x.op] || ''}</span>`;
        const chu = `${dau}<span class="bc-tc-ten">${mot || nhieu ? coMui(x.label, mot ? '›' : dang ? '▴' : '▾') : escapeHtml(x.label)}
            ${x.hint ? `<small class="${chia ? 'bc-tc-hep' : ''}">${escapeHtml(x.hint)}</small>` : ''}</span>`;
        const ten = nhieu ? `<button type="button" class="bc-tc-nut" aria-expanded="${dang}" aria-controls="${idc}">${chu}</button>`
            : mot ? `<a class="bc-tc-nut" data-sau="${escapeHtml(`${id}-${x.key}-${tk[0].key}`)}" href="${mot}">${chu}</a>` : `<span class="bc-tc-nut">${chu}</span>`;
        const tong = x.op === '=' || x.tong;
        return `<tbody><tr class="${tong ? 'bc-tc-tong' : ''} ${mot || nhieu ? 'bc-tc-bam' : ''}"><th scope="row">${ten}</th>${o(x, x.tot, x.op === '=' || x.am)}</tr></tbody>
            ${nhieu ? `<tbody id="${idc}" class="bc-tc-con" ${dang ? '' : 'hidden'}>${tk.map((t) => con(t, x.key)).join('')}</tbody>` : ''}`;
    };
    const dauCot = ([a, b], cls) => `<th scope="col" class="${cls}">${escapeHtml(a)}<small>${escapeHtml(b)}</small></th>`;
    return `<table class="bc-tc-bang ${cot[1] ? '' : 'bc-tc-mot'}" id="${id}"><thead><tr><th scope="col">Khoản mục<small>${dv.ten}</small></th>${dauCot(cot[0], 'bc-tc-nay')}
        ${chia ? '<th scope="col" class="bc-tc-rong">% doanh thu<small>thuần</small></th>' : ''}
        ${cot[1] ? `${dauCot(cot[1], 'bc-tc-truoc')}<th scope="col" class="bc-tc-lech">Tăng, giảm</th>` : ''}</tr></thead>${dong.map(hang).join('')}</table>`;
}

/** Bấm chỗ nào của dòng cũng được: dòng có liên kết thì đi theo liên kết, dòng có nút thì mở / đóng phần con ngay tại chỗ, không vẽ lại cả bảng.
 *  Phần con: phần tử có id ghi ở aria-controls. mo: Set id đang mở. doi(): để màn nhớ mo. moRa(phần con, dòng): gọi trước khi mở. */
export function noiBang(goc, mo, doi, moRa = null) {
    goc.addEventListener('click', (e) => {
        const tr = e.target.closest('.bc-tc-bam');
        if (!tr) return;
        const nut = tr.querySelector('.bc-tc-nut'), trung = nut.contains(e.target);
        if (!trung && dangBoiDen(tr)) return;
        if (nut.tagName === 'A') {
            if (!trung && bamThuong(e)) { nut.click(); boLanHai(e); }
            else if (!trung) window.open(nut.href);   // Ctrl + bấm: thẻ mới, như bấm vào tên
            return;
        }
        const id = nut.getAttribute('aria-controls'), dang = nut.getAttribute('aria-expanded') !== 'true', phan = document.getElementById(id), mui = tr.querySelector('.bc-tc-mui');
        if (dang) moRa?.(phan, tr);
        nut.setAttribute('aria-expanded', dang);
        if (mui) mui.textContent = dang ? '▴' : '▾';
        phan.hidden = !dang;
        if (dang) mo.add(id); else mo.delete(id);
        doi();
    });
}
