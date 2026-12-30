// Viết số tiền ở Dòng tiền và Báo cáo tài chính: số và đơn vị không bị tách ra hai dòng, rê chuột thấy đủ từng đồng.

import { fmtMoney, fmtMoneyFull, fmtNum } from './format.js';

/** Chữ thường, dùng trong câu và aria-label: "1,2 tỷ" */
export const chuTien = (v) => fmtMoney(v).replace(/ /g, '\u00a0');
export const tien = (v) => `<span title="${fmtMoneyFull(v)}">${chuTien(v)}</span>`;
/** Có dấu cộng khi dương. */
export const tienDau = (v) => `<span title="${fmtMoneyFull(v)}">${v > 0 ? '+' : ''}${chuTien(v)}</span>`;
/** Các mẩu của một dòng phụ, cách nhau bằng dấu chấm (CSS .bc-tc-mau thêm vào); mẩu nào cũng không gãy giữa chừng, dấu chấm không rơi ra đầu hay cuối dòng. */
export const mau = (...ds) => `<span class="bc-tc-mau"><span>${ds.filter(Boolean).map((x) => `<span>${x}</span>`).join(' ')}</span></span>`;

/** Dòng cộng cả ngày những phiếu có tiền của nhân viên: không nêu ai, phiếu nào. */
export const NHAN_VIEN = 'Các phiếu có lương, tạm ứng của nhân viên';
/** Hộp cuối trang sổ và trang một khoản: diễn giải trên chứng từ không đọc vì có khi ghi tên người. Trang chỉ có phiếu của nhân viên thì không hiện: ở đó không có số chứng từ nào để đưa. */
export const HOI_THEM = `<details class="bc-card bc-tc-cach"><summary>Muốn biết rõ một khoản là gì</summary><ul>
    <li>Diễn giải kế toán gõ trên chứng từ không hiện ở đây vì có khi ghi tên nhân viên. Muốn biết một khoản cho việc gì thì đưa số chứng từ của khoản đó cho kế toán.</li>
    </ul></details>`;

/** "nay tăng 10%", "nay gấp 3,7 lần" so với truoc; đứng ngay sau số của kỳ trước nên phải có chữ "nay". truoc bằng 0 hoặc khác dấu thì không nói được. */
export function hon(nay, truoc) {
    if (!(truoc > 0) || nay < 0) return '';
    const p = (nay - truoc) / truoc * 100, lan = nay / truoc;
    if (Math.abs(p) < 0.5) return 'bằng nhau';
    return p > 200 ? `nay gấp ${lan < 9.95 ? String(Math.round(lan * 10) / 10).replace('.', ',') : fmtNum(lan)} lần` : `nay ${p > 0 ? 'tăng' : 'giảm'} ${fmtNum(Math.abs(p))}%`;
}
