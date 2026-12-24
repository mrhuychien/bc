# -*- coding: utf-8 -*-
"""Lịch sử bán hàng — chuẩn hoá tên và KHỚP bản ghi cũ (file bảng phân tích cũ) với bản ghi đang dùng.

Hàm THUẦN: không import frappe, không đụng CSDL — bên gọi (bc.api.ls_nap) đọc danh sách rồi đưa vào.

Vì sao so tên ở Python: MariaDB `utf8mb4_unicode_ci` coi "Lan" = "Lân" = "lan " trong `=`, `IN`, `DISTINCT`,
`GROUP BY`, `JOIN` — để SQL so tên thì hai khách khác nhau ở dấu sẽ bị gộp làm một. Ở đây mọi phép so là so
CHUỖI CHÍNH XÁC sau khi chuẩn hoá bằng một trong ba hàm:

- n1(s): NFC → gập hoa/thường (casefold) → bỏ khoảng trắng hai đầu, gộp khoảng trắng giữa thành một dấu cách.
- n2(s): n1 rồi bỏ dấu (đ → d).
- z(s):  n2 rồi gộp các chữ cái lặp liền nhau ("hang ttet" → "hang tet") — chỉ dùng để nhận nhóm hàng cũ gõ sai.

Luật khớp (đặc tả §4.1) — thà để trống còn hơn nối nhầm:

Một BƯỚC với hàm khoá k. Bản ghi cũ C "chạm" bản ghi đang dùng S trong bước khi C chưa được nối, k(C) khác rỗng và
k(C) là một trong các khoá của S — bất kể C có đạt (a), (b) hay không; mã giả cũng chạm (chúng không bao giờ được nối
nên luôn là "chưa nối"). C nối với S khi
  (a) đúng MỘT bản ghi đang dùng mang khoá k(C) — đếm trên MỌI bản ghi đang dùng (kể cả cái đã nối ở bước trước);
  (b) đúng MỘT bản ghi cũ mang khoá đó — đếm trên MỌI bản ghi cũ (kể cả cái đã nối ở bước trước, kể cả mã giả);
  (c) S chưa được nối và chưa bị TRANH ở bước trước;
  (d) trong bước này chỉ một bản ghi cũ chạm S. Hai bản ghi cũ trở lên chạm cùng S (tên và mã của một khách; hai
      mã cũ chung khoá) → S bị TRANH: bước này không ai được nối vào S, và S bị chặn ở MỌI bước sau.
Khoá rỗng không bao giờ khớp. Mỗi bước chỉ xét bản ghi cũ CHƯA nối; bước trước được ưu tiên.

- Khách: bước 1 khoá n1, bước 2 khoá n2. Khoá của khách đang dùng = {k(name), k(customer_name)}.
- Mã hàng: bước 1 n1(mã cũ) với n1(Item.name); bước 2 n2(mã cũ) với n2(Item.name); bước 3 n1(tên hàng cũ) với
  n1(Item.item_name). Mã giả (bọc trong ngoặc đơn, vd "(không rõ)") không bao giờ được nối, nhưng vẫn được ĐẾM
  ở điều kiện (b) và vẫn CHẠM ở điều kiện (d).

Ví dụ phải đúng: cũ "Lan" và cũ "Lân", đang dùng "Lân" → bước 1 nối cũ "Lân"; cũ "Lan" để trống (hai bản ghi cũ
cùng khoá không dấu, và "Lân" đã có chủ) — KHÔNG gộp hai khách cũ vào một khách đang dùng.
Cũ "Bánh Hà" và "Bánh Hà Nội", đang dùng name "Bánh Hà" + customer_name "Bánh Hà Nội" → bước 1 cả hai chạm cùng
khách → bị tranh, không ai được nối; bước 2 "Bánh Hà" (khoá không dấu riêng) cũng KHÔNG được nối vì khách đã bị tranh.

Liên kết ĐANG CÓ được giữ (chot_khach / chot_hang — bộ nạp và "Khớp lại" dùng hai hàm này): khách / mã hàng đổi tên hay
được gộp trên ERPNext thì Frappe tự sửa ô Link của dòng cũ theo, nhưng tên cũ không còn khớp với tên mới. Tính lại chỉ
theo tên là xoá lặng lẽ một liên kết đúng, tách số cũ và số mới của khách thành hai dòng. Vì vậy:
  1. Dòng SỬA TAY: giữ nguyên, kể cả để trống; kết quả tự khớp ở dòng đó bị bỏ qua hoàn toàn (không đẩy được dòng nào).
  2. Liên kết TỰ KHỚP đang có (đích còn): giữ, dù tên không còn khớp hay đã có thêm bản ghi trùng tên.
  3. Kết quả tự khớp MỚI — cùng dòng cũ mà khác đích, hoặc cùng đích mà khác dòng cũ với một liên kết đang có — chỉ thắng
     liên kết đó khi nó có bước và bước của kết quả mới SỚM hơn. Bước của liên kết đang có = bước đầu tiên mà khoá của
     dòng cũ là một trong các khoá của đích; không bước nào (đích đã đổi tên) → không có bước, không bao giờ thua. Phải
     thắng MỌI liên kết nó xung đột thì kết quả mới mới được dùng (các liên kết thua bị gỡ); không thì bỏ kết quả mới.
  4. Hai liên kết tự khớp đang có cùng một đích (hai khách đã được gộp trên ERPNext): giữ cả hai.
  5. Sau cùng, đích đã có dòng cũ gán tay thì mọi liên kết tự khớp khác tới đích đó bị bỏ (_bo_trung_tay).
  6. Mã giả không bao giờ có liên kết tự khớp, kể cả đang có.
Ví dụ: cũ "Lân" đang nối lỏng (không dấu) vào "Lan", rồi có khách mới đúng tên "Lân" → chuyển sang "Lân". Khách của dòng
cũ A đổi tên thành đúng tên của dòng cũ B chưa khớp → A giữ khách, B để trống.
"""

from __future__ import annotations

import unicodedata
from collections import Counter


def _nfc_gap(s: str) -> str:
	"""NFC + casefold tới điểm bất động (casefold có thể tách ký tự — "ǰ" → "j" + dấu — nên chuẩn hoá lại NFC)."""
	s = unicodedata.normalize("NFC", s)
	for _lan in range(4):
		t = unicodedata.normalize("NFC", s.casefold())
		if t == s:
			break
		s = t
	return s


def n1(s) -> str:
	"""NFC, gập hoa/thường, bỏ khoảng trắng hai đầu, gộp khoảng trắng giữa (mọi loại khoảng trắng Unicode, kể cả
	dấu cách không ngắt). None → ""."""
	if s is None:
		return ""
	return " ".join(_nfc_gap(str(s)).split())


def n2(s) -> str:
	"""n1 rồi bỏ dấu: tách NFD, bỏ dấu kết hợp (Mn), đ → d. Kết quả ở dạng NFC, khoảng trắng đã gộp."""
	t = unicodedata.normalize("NFD", n1(s))
	t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn").replace("đ", "d")
	return " ".join(unicodedata.normalize("NFC", t).split())


def z(s) -> str:
	"""n2 rồi gộp CHỮ CÁI lặp liền nhau ("hàng ttết" → "hang tet"). Chữ số giữ nguyên ("100" khác "10")."""
	ra, truoc = [], ""
	for ch in n2(s):
		if ch == truoc and ch.isalpha():
			continue
		ra.append(ch)
		truoc = ch
	return "".join(ra)


def la_ma_gia(code) -> bool:
	"""Mã giả của hệ thống cũ: cả mã bọc trong ngoặc đơn, vd "(không rõ)" (bỏ qua khoảng trắng hai đầu)."""
	t = "" if code is None else str(code).strip()
	return len(t) >= 2 and t[0] == "(" and t[-1] == ")"


def _khop(cu_theo_buoc, song_theo_buoc, cam=frozenset()) -> dict:
	"""Chạy lần lượt các bước. cu_theo_buoc[b][i] = khoá của bản ghi cũ i ở bước b ("" = không có khoá);
	song_theo_buoc[b][j] = tập khoá của bản ghi đang dùng j ở bước b; `cam` = vị trí bản ghi cũ không bao giờ
	được nối (vẫn được đếm ở (b) và vẫn chạm ở (d)). Trả {vị trí cũ: (chỉ số bản ghi đang dùng, bước nối)}, bước từ 0."""
	noi: dict[int, tuple] = {}
	chan: set[int] = set()  # (c) bản ghi đang dùng đã có chủ hoặc đã bị tranh ở một bước trước
	for b, (khoa_cu, khoa_song) in enumerate(zip(cu_theo_buoc, song_theo_buoc)):
		# (a) khoá → chỉ số bản ghi đang dùng DUY NHẤT mang khoá; -1 = hơn một bản ghi mang khoá
		chu: dict[str, int] = {}
		mang: dict[str, set] = {}  # khoá → mọi bản ghi đang dùng mang khoá đó
		for j, tap in enumerate(khoa_song):
			for k in tap:
				if k:
					chu[k] = j if chu.get(k, j) == j else -1
					mang.setdefault(k, set()).add(j)
		dem = Counter(k for k in khoa_cu if k)  # (b) đếm trên mọi bản ghi cũ
		cham = Counter()  # (d) bản ghi đang dùng → số bản ghi cũ CHƯA nối chạm nó trong bước này
		for i, k in enumerate(khoa_cu):
			if k and i not in noi:
				cham.update(mang.get(k, ()))
		moi: dict[int, tuple] = {}
		for i, k in enumerate(khoa_cu):
			if not k or i in noi or i in cam:
				continue
			j = chu.get(k, -1)
			if j < 0 or dem[k] != 1 or j in chan or cham[j] != 1:  # (a), (b), (c), (d)
				continue
			moi[i] = (j, b)
		noi.update(moi)
		chan.update(j for j, _b in moi.values())
		chan.update(j for j, n in cham.items() if n > 1)  # bị tranh → chặn ở mọi bước sau
	return noi


def _gom_song(song):
	"""[(name, nhãn)] → (danh sách name không trùng, {name: [nhãn…]}); bỏ dòng không có name."""
	ten, nhan = [], {}
	for r in song or ():
		name = r[0]
		if name is None or name == "":
			continue
		name = str(name)
		if name not in nhan:
			nhan[name] = []
			ten.append(name)
		nhan[name].append(r[1])
	return ten, nhan


def _khoa_khach(cu, song) -> tuple:
	"""Đầu vào của khop_khach → (name đang dùng, khoá dòng cũ theo bước, khoá đích theo bước, vị trí cấm nối)."""
	cu = list(cu or ())
	ten, nhan = _gom_song(song)
	cu_buoc, song_buoc = [], []
	for k in (n1, n2):
		cu_buoc.append([k(x) for x in cu])
		song_buoc.append([{k(t)} | {k(x) for x in nhan[t]} for t in ten])
	return ten, cu_buoc, song_buoc, frozenset()


def _khoa_hang(cu, song) -> tuple:
	"""Như _khoa_khach, cho đầu vào của khop_hang; vị trí cấm nối = các mã giả."""
	cu = [(r[0], r[1]) for r in (cu or ())]
	ten, nhan = _gom_song(song)
	cu_buoc = [[n1(ma) for ma, _ten in cu], [n2(ma) for ma, _ten in cu], [n1(t) for _ma, t in cu]]
	song_buoc = [[{n1(t)} for t in ten], [{n2(t)} for t in ten], [{n1(x) for x in nhan[t]} for t in ten]]
	return ten, cu_buoc, song_buoc, frozenset(i for i, (ma, _ten) in enumerate(cu) if la_ma_gia(ma))


def khop_khach(cu, song) -> dict:
	"""Khớp khách cũ với Customer đang dùng.

	cu   = tên khách cũ theo vị trí trong file: ["Khách A", …]
	song = (name, customer_name) của MỌI Customer: [("KH-0001", "Khách A"), …]
	→ {vị trí trong cu: Customer.name}; vị trí không khớp thì không có mặt.
	"""
	ten, cu_buoc, song_buoc, cam = _khoa_khach(cu, song)
	return {i: ten[j] for i, (j, _b) in sorted(_khop(cu_buoc, song_buoc, cam).items())}


def khop_hang(cu, song) -> dict:
	"""Khớp mã hàng cũ với Item đang dùng.

	cu   = (mã cũ, tên hàng cũ) theo vị trí trong file: [("MH01", "Bánh A"), …]
	song = (name, item_name) của MỌI Item: [("MH01", "Bánh A hộp mới"), …]
	→ {vị trí trong cu: Item.name}. Bước 1 và 2 so MÃ (n1, n2); bước 3 so TÊN HÀNG (n1). Mã giả không được nối.
	"""
	ten, cu_buoc, song_buoc, cam = _khoa_hang(cu, song)
	return {i: ten[j] for i, (j, _b) in sorted(_khop(cu_buoc, song_buoc, cam).items())}


def chot_khach(cu, song, dang) -> list:
	"""Liên kết của từng dòng khách cũ sau khi khớp lại mà vẫn GIỮ liên kết đang có (docstring module).

	cu, song như khop_khach; dang = {vị trí trong cu: (Customer.name | None, sửa tay 0|1)} — chỉ gồm liên kết còn hiệu lực
	(đích còn tồn tại, đúng từng ký tự) và dòng sửa tay để trống (None, 1).
	→ [(Customer.name | None, sửa tay 0|1)] theo vị trí trong cu."""
	return _chot(*_khoa_khach(cu, song), dang)


def chot_hang(cu, song, dang) -> list:
	"""Như chot_khach, cho mã hàng: cu, song như khop_hang; dang = {vị trí trong cu: (Item.name | None, sửa tay 0|1)}."""
	return _chot(*_khoa_hang(cu, song), dang)


def _chot(ten, cu_buoc, song_buoc, cam, dang) -> list:
	"""Sáu luật giữ liên kết đang có (docstring module). Xét kết quả tự khớp mới từ bước SỚM tới bước muộn, so với các
	liên kết CÒN LẠI: liên kết đã thua một kết quả sớm hơn thì không còn là "đang có" — nên bấm "Khớp lại" lần nữa không
	đổi thêm gì, và kết quả không phụ thuộc thứ tự các dòng."""
	so = {t: j for j, t in enumerate(ten)}
	tay = {i: lk or None for i, (lk, sua_tay) in dang.items() if sua_tay}
	noi = {i: lk for i, (lk, sua_tay) in dang.items() if lk and not sua_tay and i not in cam}
	toi: dict[str, set] = {}  # đích → các dòng cũ đang tự khớp vào nó
	for i, lk in noi.items():
		toi.setdefault(lk, set()).add(i)
	dich_tay = {lk for lk in tay.values() if lk}

	def buoc(i) -> int | None:
		"""Bước của liên kết đang có ở dòng i; đích không mang khoá nào của dòng cũ (đã đổi tên) → None."""
		j = so.get(noi[i])
		if j is None:
			return None
		return next((b for b, khoa in enumerate(cu_buoc) if khoa[i] and khoa[i] in song_buoc[b][j]), None)

	moi = sorted((b, i, ten[j]) for i, (j, b) in _khop(cu_buoc, song_buoc, cam).items() if i not in tay)
	for b, i, dich in moi:
		if noi.get(i) == dich:
			continue  # chính liên kết đang có — không phải kết quả mới (luật 4: dòng kia cùng đích cũng được giữ)
		vuong = toi.get(dich, set()) | ({i} if i in noi else set())
		if dich in dich_tay:
			continue  # liên kết sửa tay không bao giờ thua
		if any(cua_no is None or cua_no <= b for cua_no in map(buoc, vuong)):
			continue  # không thắng mọi liên kết đang có mà nó xung đột
		for x in vuong:
			toi[noi.pop(x)].discard(x)
		noi[i] = dich
		toi.setdefault(dich, set()).add(i)
	return _bo_trung_tay([(tay[i], 1) if i in tay else (noi.get(i), 0) for i in range(len(cu_buoc[0]))])


def _bo_trung_tay(ra: list) -> list:
	"""Máy không bao giờ tự gộp một dòng cũ vào bản ghi đang dùng đã có dòng cũ khác gán TAY vào (manual 1): mọi liên kết
	TỰ KHỚP (manual 0) khác tới nó bị bỏ — dòng đó thành "chưa khớp" (hiện riêng, không âm thầm cộng nhầm vào khách / mã
	kia). Các liên kết tay tới cùng một bản ghi đều giữ: gộp nhiều dòng cũ vào một bản ghi là việc của người sửa tay. So
	tên bản ghi đích đúng từng ký tự (tên lấy từ chính bảng đích nên đã đúng dạng lưu)."""
	dich_tay = {lk for lk, tay in ra if tay and lk}
	return [(None, 0) if not tay and lk in dich_tay else (lk, tay) for lk, tay in ra]
