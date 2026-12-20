// isTetDay: ngày Tết theo BC Settings (BC_CONTEXT.tetDates) đè thuật toán âm lịch. node lunar_check.mjs
import { readFileSync, writeFileSync } from 'fs';
import { tmpdir } from 'os';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';
const root = process.env.BC_APP_ROOT || join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const tmp = join(tmpdir(), `bc-lunar-${process.pid}.mjs`);  // .js của app không phải module với Node → chép ra .mjs
writeFileSync(tmp, readFileSync(join(root, 'bc/public/bc/lib/lunar.js')));
const { isTetDay, isTetHoliday, solarToLunar } = await import(tmp);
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
const install = readFileSync(join(root, 'bc/install.py'), 'utf8');
const body = (install.match(/^SEED_TET_DATES\s*=\s*\{([^}]*)\}/m) || [])[1] || '';
const seed = [...body.matchAll(/(\d{4})\s*:\s*\(\s*(\d{1,2})\s*,\s*(\d{1,2})\s*\)/g)].map((m) => m.slice(1).map(Number));
const so_nam = (body.match(/\d{4}\s*:/g) || []).length;
ok.push([`đọc được SEED_TET_DATES trong bc/install.py: ${seed.length} năm, đủ mọi mục, có 2030`,
    seed.length >= 8 && seed.length === so_nam && seed.some(([y]) => y === 2030)]);
for (const [y, m, d] of seed) {
    const l = solarToLunar(d, m, y);
    const dung = l.day === 1 && l.month === 1 && !l.leap && l.year === y;
    ok.push([`SEED_TET_DATES ${y}: ${pad(d)}/${pad(m)}/${y} là mùng 1 tháng Giêng âm lịch` +
        (dung ? '' : ` — lib/lunar.js ra ${l.day}/${l.month}${l.leap ? ' nhuận' : ''}/${l.year}`), dung]);
}
let bad = 0;
for (const [l, v] of ok) { console.log(v ? '  ✓' : '  ✗', l); if (!v) bad++; }
console.log(`${ok.length - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);
