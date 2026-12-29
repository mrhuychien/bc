// Viết số tiền ở Dòng tiền và Báo cáo tài chính: số và đơn vị không bị tách ra hai dòng, rê chuột thấy đủ từng đồng.

import { fmtMoney, fmtMoneyFull, fmtNum } from './format.js';

/** Chữ thường, dùng trong câu và aria-label: "1,2 tỷ" */
export const chuTien = (v) => fmtMoney(v).replace(/ /g, '\u00a0');
export const tien = (v) => `<span title="${fmtMoneyFull(v)}">${chuTien(v)}</span>`;
/** Có dấu cộng khi dương. */
export const tienDau = (v) => `<span title="${fmtMoneyFull(v)}">${v > 0 ? '+' : ''}${chuTien(v)}</span>`;
/** Các mẩu của một dòng phụ, cách nhau bằng dấu chấm (CSS .bc-tc-mau thêm vào); mẩu nào cũng không gãy giữa chừng, dấu chấm không rơi ra đầu hay cuối dòng. */
export const mau = (...ds) => `<span class="bc-tc-mau"><span>${ds.filter(Boolean).map((x) => `<span>${x}</span>`).join(' ')}</span></span>`;

/** "Tăng 10%", "gấp 3 lần" của nay so với truoc; truoc bằng 0 hoặc khác dấu thì không nói được. */
export function hon(nay, truoc) {
    if (!(truoc > 0) || nay < 0) return '';
    const p = (nay - truoc) / truoc * 100;
    if (Math.abs(p) < 0.5) return 'bằng nhau';
    return p > 200 ? `gấp ${fmtNum(nay / truoc)} lần` : `${p > 0 ? 'tăng' : 'giảm'} ${fmtNum(Math.abs(p))}%`;
}
