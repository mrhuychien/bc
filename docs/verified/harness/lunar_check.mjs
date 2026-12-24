// isTetDay: ngày Tết theo BC Settings (BC_CONTEXT.tetDates) đè thuật toán âm lịch. node lunar_check.mjs
import { readFileSync, unlinkSync, writeFileSync } from 'fs';
import { tmpdir } from 'os';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';
const root = process.env.BC_APP_ROOT || join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const tmp = join(tmpdir(), `bc-lunar-${process.pid}.mjs`);  // .js của app không phải module với Node → chép ra .mjs
writeFileSync(tmp, readFileSync(join(root, 'bc/public/bc/lib/lunar.js')));
const { isTetDay, isTetHoliday, solarToLunar } = await import(tmp);
unlinkSync(tmp);  // đã nạp xong, không để lại file tạm
const D = { '2027': '2027-02-07' };
const ok = [
    ['BC 2027: 07/02 là mùng 1', isTetDay(7, 2, 2027, D) === true],
    ['BC 2027: 09/02 là mùng 3', isTetDay(9, 2, 2027, D) === true],
    ['BC 2027: 06/02 không phải (BC đè thuật toán)', isTetDay(6, 2, 2027, D) === false],
    ['BC 2027: 10/02 không phải', isTetDay(10, 2, 2027, D) === false],
    ['Năm chưa khai → thuật toán (17/02/2026)', isTetDay(17, 2, 2026, D) === isTetHoliday(17, 2, 2026) && isTetHoliday(17, 2, 2026)],
];
// Bảng ngày Tết mặc định (bc/install.py SEED_TET_DATES — giá trị khởi tạo BC Settings › Ngày Tết): từng năm phải là mùng 1
// tháng Giêng âm lịch VIỆT NAM (UTC+7) do solarToLunar tính. Vd 2030 là 02/02 — lịch Trung Quốc (UTC+8) ra 03/02.
const pad = (n) => String(n).padStart(2, '0');
// Bỏ chú thích `#` trước khi đọc: dòng bị comment trong literal không còn là mục của bảng (test_seed_tet.py đọc dict
// thật bằng AST), và `}` trong chú thích không được cắt ngang literal.
const install = readFileSync(join(root, 'bc/install.py'), 'utf8').replace(/#[^\n]*/g, '');
const body = (install.match(/^SEED_TET_DATES\s*=\s*\{([^}]*)\}/m) || [])[1] || '';
const seed = [...body.matchAll(/(\d{4})\s*:\s*\(\s*(\d{1,2})\s*,\s*(\d{1,2})\s*\)/g)].map((m) => m.slice(1).map(Number));
const so_nam = (body.match(/\d{4}\s*:/g) || []).length;
ok.push([`đọc được SEED_TET_DATES trong bc/install.py (bỏ chú thích #): ${seed.length} năm = ${so_nam} khoá "YYYY:", có 2030`,
    seed.length >= 8 && seed.length === so_nam && seed.some(([y]) => y === 2030)]);
// Các năm liền một dãy theo đúng thứ tự viết (tăng dần, không hở, không trùng: Python lặng lẽ gộp khoá trùng) từ 2023
// tới ít nhất 2045: bc không có ngày Tết dự phòng, năm thiếu trong BC Settings làm báo cáo Tết ném "Chưa khai báo ngày
// Tết …" (mùa Tết cần cả năm đang xét lẫn năm trước); seed_settings() chỉ thêm được năm có trong bảng này.
const nam = seed.map(([y]) => y);
const lech = nam.filter((y, i) => i > 0 && y !== nam[i - 1] + 1);
ok.push([`các năm liền một dãy, tăng dần, không trùng, không hở: ${nam[0]}–${nam[nam.length - 1]}` +
    (lech.length ? ` — lệch dãy ở ${lech.join(', ')}` : ''), nam.length > 0 && !lech.length]);
ok.push([`bắt đầu từ 2023 (đang là ${nam[0]})`, nam[0] === 2023]);
ok.push([`kéo tới ít nhất 2045 (đang tới ${nam[nam.length - 1]})`, nam.length > 0 && nam[nam.length - 1] >= 2045]);
for (const [y, m, d] of seed) {
    const l = solarToLunar(d, m, y);
    const dung = l.day === 1 && l.month === 1 && !l.leap && l.year === y;
    ok.push([`SEED_TET_DATES ${y}: ${pad(d)}/${pad(m)}/${y} là mùng 1 tháng Giêng âm lịch` +
        (dung ? '' : ` — lib/lunar.js ra ${l.day}/${l.month}${l.leap ? ' nhuận' : ''}/${l.year}`), dung]);
}
// Bảng Tết dựng sẵn cho các năm CŨ hơn (bc/api/_ls.py TET_CU — số hệ thống cũ, khi BC Settings không khai năm đó;
// từ năm đầu của SEED_TET_DATES thì _ls.py dùng bảng trên): cùng phép kiểm từng năm, các năm liền một dãy và kết thúc
// ĐÚNG năm liền trước năm đầu của SEED_TET_DATES (không hở, không chồng lên nhau).
const lsSrc = readFileSync(join(root, 'bc/api/_ls.py'), 'utf8').replace(/#[^\n]*/g, '');
const lsBody = (lsSrc.match(/^TET_CU\s*=\s*\{([^}]*)\}/m) || [])[1] || '';
const cu = [...lsBody.matchAll(/(\d{4})\s*:\s*\(\s*(\d{1,2})\s*,\s*(\d{1,2})\s*\)/g)].map((m) => m.slice(1).map(Number));
const soNamCu = (lsBody.match(/\d{4}\s*:/g) || []).length;
ok.push([`đọc được TET_CU trong bc/api/_ls.py (bỏ chú thích #): ${cu.length} năm = ${soNamCu} khoá "YYYY:"`,
    cu.length >= 1 && cu.length === soNamCu]);
const namCu = cu.map(([y]) => y);
const lechCu = namCu.filter((y, i) => i > 0 && y !== namCu[i - 1] + 1);
ok.push([`TET_CU: các năm liền một dãy, tăng dần, không trùng, không hở: ${namCu[0]}–${namCu[namCu.length - 1]}` +
    (lechCu.length ? ` — lệch dãy ở ${lechCu.join(', ')}` : ''), namCu.length > 0 && !lechCu.length]);
ok.push([`TET_CU kết thúc đúng năm liền trước năm đầu của SEED_TET_DATES (${nam[0] - 1}; đang là ` +
    `${namCu[namCu.length - 1]})`, namCu.length > 0 && nam.length > 0 && namCu[namCu.length - 1] === nam[0] - 1]);
for (const [y, m, d] of cu) {
    const l = solarToLunar(d, m, y);
    const dung = l.day === 1 && l.month === 1 && !l.leap && l.year === y;
    ok.push([`TET_CU ${y}: ${pad(d)}/${pad(m)}/${y} là mùng 1 tháng Giêng âm lịch` +
        (dung ? '' : ` — lib/lunar.js ra ${l.day}/${l.month}${l.leap ? ' nhuận' : ''}/${l.year}`), dung]);
}
let bad = 0;
for (const [l, v] of ok) { console.log(v ? '  ✓' : '  ✗', l); if (!v) bad++; }
console.log(`${ok.length - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);
