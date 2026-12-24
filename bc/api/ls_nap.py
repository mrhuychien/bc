# -*- coding: utf-8 -*-
"""bc.api.ls_nap — nạp số bán hàng của hệ thống cũ (file "bảng phân tích cũ" .html / .json) vào ba bảng
BC Sales History*, và các nút quản trị của màn #/nap-lich-su (CHỈ System Manager; đặc tả §5.3).

Method whitelisted — đều POST, dòng đầu là _admin_guard() (trước cả khi đọc file tải lên):
  preview()                     đọc ô "file" của request multipart, kiểm, KHÔNG ghi gì → bản tóm tắt để xem trước
  commit(sha256, cutover=None, state=None)
                                gửi lại ĐÚNG file đó (so SHA-256 với lần kiểm), khi trạng thái vẫn như lần kiểm
                                (state) → thay toàn bộ số cũ, MỘT giao dịch
  get_status(refresh=0)         mọi thứ màn quản trị hiện, đọc lại từ DB
  set_cutover(cutover) · set_in_reports(on) · set_kind(old_group, kind) · rematch() · clear()
Không whitelisted: load_file(path, cutover=None) cho
  bench --site <site> execute bc.api.ls_nap.load_file --kwargs "{'path': '/…/file.html'}"

MỘT giao dịch: đường request không bao giờ tự commit, không dùng lệnh khiến MariaDB tự commit (DDL, xoá-nhanh cả
bảng) — chỉ DELETE / INSERT / UPDATE theo khoá chính. Lỗi ở bước nào cũng kết thúc bằng exception → request
rollback → số cũ, liên kết, cài đặt còn nguyên. Chỉ load_file (chạy ngoài request) tự commit / rollback.

Riêng tư khi lỗi: tên khách, mã hàng … trong file không bao giờ ra ngoài qua thông báo hay Error Log. Lỗi của file
(LoiFile) và từ chối có chủ ý (_TuChoi) mang thông báo viết sẵn, không trích dữ liệu. Lỗi khác: Error Log chỉ gồm
tên loại lỗi + các khung file:dòng (không str(lỗi), không biến cục bộ), defer_insert=True (v16: đẩy qua Redis, ghi
sau — rollback của request không nuốt mất), rồi frappe.throw một thông báo chung, gọi NGOÀI khối except (lỗi gốc
không bám theo traceback / Sentry / message_log).

So khớp tên (đặc tả §4.1) làm bằng Python trên chuỗi y hệt (bc.api._ls_khop): collation utf8mb4_unicode_ci của
MariaDB coi "Lan" = "Lân". SQL chỉ so cột name / Link; mọi lệnh ghi nhắm khoá chính.

Khoá, đọc tươi. Sáu lệnh ghi (commit / load_file, rematch, clear, set_cutover, set_in_reports, set_kind) mở đầu bằng
_vao_ghi(): câu ĐẦU TIÊN chạm DB là khoá BC Settings (get_singles_dict(…, for_update=True)) — hai lượt ghi cùng lúc thì
lượt sau chờ; chỉ sau đó mới đọc gì khác (kể cả Sales Invoice). Mọi câu đọc ba bảng BC Sales History* sau khoá mà kết
quả dẫn tới ghi / từ chối / số trả về là đọc KHOÁ (LOCK IN SHARE MODE): ở REPEATABLE READ, đọc thường ra ẢNH CHỤP lấy
từ câu đọc thường đầu tiên của giao dịch (trên site thật: lúc request bắt đầu đọc phiên đăng nhập) — request đã chờ khoá
trong lúc lượt khác commit thì ảnh chụp đó cũ: dòng đã bị xoá vẫn hiện, liên kết sửa tay mới lưu chưa thấy. Đọc khoá
luôn ra bản đã commit mới nhất và giữ nó tới hết request. Câu đọc khoá có LEFT JOIN sang Customer / Item theo khoá chính
(liên kết đang có khi nạp, hai câu của "Khớp lại") cũng khoá chia sẻ đúng các bản ghi được trỏ tới — không cả bảng.
Còn lại, bảng của ERPNext (Customer, Item, Sales Invoice) đọc thường: không lệnh nào của bc ghi chúng, khoá chia sẻ cả
bảng sẽ chặn người dùng ERPNext (tạo khách, duyệt hoá đơn) suốt lượt nạp; ảnh chụp cũ ở đó chỉ làm một liên kết tự khớp
thiếu / treo ("Khớp lại" sửa, liên kết treo hiện là chưa khớp) hoặc mốc GỢI Ý lệch — đều hiện ra cho quản trị thấy,
không làm sai số đã nạp.
get_status không ghi gì, chỉ HỎI đúng khoá đó, chia sẻ và không chờ (_dang_ghi), để trang nạp biết còn lượt ghi nào chưa
xong hay không (`busy`) trước khi kết luận về một lượt nạp mất phản hồi.
Chờ khoá quá lâu (1205), deadlock (1213), bản ghi đổi sau ảnh chụp khi MariaDB bật innodb_snapshot_isolation (1020):
Frappe v16 đổi thành frappe.QueryTimeoutError / QueryDeadlockError (frappe/database/database.py, Database.sql) → thông
báo "Đang có một lượt nạp / chỉnh … khác chạy", không Error Log; request rollback nên không gì được ghi.

Log truy vấn: Frappe ghi MỌI câu truy vấn KÈM GIÁ TRỊ (tên khách, mã hàng của file) khi site_config có "logging": 2
(Database._log_query: `if conf.logging == 2: frappe.log(…)`) → preview / commit / load_file từ chối khi đó. Site bật
developer_mode cũng ghi câu lỗi ProgrammingError kèm giá trị (Database.sql) — đừng nạp file thật trên site như vậy.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import traceback
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import now

from bc.api import _ls
from bc.api._common import CHANNEL_LABELS, OPENING_FILTER, SI_AMOUNT, clear_cache, is_admin, pct
from bc.api._ls_doc import LoiFile, giai_ma, tach_raw, thang_dau_deu
from bc.api._ls_khop import chot_hang, chot_khach, la_ma_gia
from bc.api._provinces import resolve

DT = _ls.SETTINGS
GH_TEP = 24 * 1024 * 1024         # preview / commit: v16 chặn thân request ở max_file_size hoặc 25 MB (cả phần bọc
                                  # multipart) — file thật khoảng 2–3 MB
GH_TEP_LENH = 256 * 1024 * 1024   # load_file (bench, không qua HTTP)
LO = 500                          # số dòng mỗi câu INSERT
TOP = 30                          # dài tối đa của hai danh sách "chưa khớp"
CUA_SO = 24                       # số tháng (đến hết mốc) để tính tỷ lệ đã khớp
_SHA = re.compile(r"[0-9a-f]{64}")
MIGRATE = "Chưa chạy bench migrate cho BC Settings / BC Sales History — chưa nạp / chỉnh được số hệ thống cũ."

_CHUNG = ("name", "creation", "modified", "modified_by", "owner", "docstatus", "idx")
_COT_SO = _CHUNG + ("period", "customer", "item", "sales", "returns", "qty", "cartons")
_COT_KHACH = _CHUNG + ("customer_name", "old_group", "old_province", "province", "customer", "manual")
_COT_HANG = _CHUNG + ("item_code", "item_name", "old_group", "boxes_per_carton", "item", "manual")

# Mốc commit() sẽ dùng, và vì sao (preview trả kèm để màn quản trị nói rõ)
_LY_DO = {
	"chon": "Mốc quản trị chọn khi nạp.",
	"giu": "Giữ mốc quản trị đã chọn (vẫn là một tháng có số trong file mới).",
	"goi_y": "Mốc gợi ý: tháng cuối hệ thống cũ còn bán đều (bán ra và số dòng đều ≥ 10 % trung vị các tháng), trước"
		" tháng hệ thống mới bắt đầu bán đều.",
	"khong_co": "Không tìm được mốc phù hợp — nạp xong phải chọn mốc thì số cũ mới dùng được.",
}
MOC_SOM = ("Mốc phải từ tháng hệ thống cũ bắt đầu bán đều trở đi: trước tháng đó chỉ có vài dòng lẻ, không dùng làm số"
	" bán hàng được.")
# Đang có lượt ghi khác giữ khoá (chờ quá lâu / deadlock / bản ghi đổi sau ảnh chụp)
BAN = "Đang có một lượt nạp / chỉnh số hệ thống cũ khác chạy — thử lại sau ít phút. Chưa thay đổi gì."
DA_DOI = ("Số cũ, mốc hoặc liên kết đã thay đổi sau lần kiểm tra — bấm \"Kiểm tra file\" lại rồi hãy nạp. Chưa nạp"
	" gì.")
LOG_2 = ("Máy chủ đang ghi log MỌI câu truy vấn kèm giá trị (site_config: \"logging\": 2) — tên khách, mã hàng của file"
	" sẽ lọt vào log. Nhờ người quản trị máy chủ tắt (bỏ \"logging\" hoặc đặt 0 / 1) rồi nạp lại. Chưa thay đổi gì.")
_DOC_KHOA = " LOCK IN SHARE MODE"  # đọc khoá: bản đã commit mới nhất (xem docstring module)
_LOI_KHOA = ("QueryTimeoutError", "QueryDeadlockError")  # lỗi khoá 1205 / 1213 / 1020, nhận theo tên lớp của Frappe


# ─── Quyền, an toàn khi lỗi ──────────────────────────────────────────────────
def _admin_guard():
	"""Chỉ System Manager. Gọi ở DÒNG ĐẦU mọi method — trước cả khi đọc file tải lên."""
	if not is_admin():
		frappe.throw(_("Chỉ quản trị (System Manager) được nạp / chỉnh số hệ thống cũ."), frappe.PermissionError)


class _TuChoi(Exception):
	"""Từ chối có chủ ý. Thông báo viết sẵn, KHÔNG chứa gì lấy từ file hay từ bảng — trả thẳng cho người dùng."""


def _buoc(ten: str, *a):
	"""Mốc giữa các bước của lõi. Chạy thật: không làm gì. Bộ thử thay hàm này để giả lỗi đúng ở bước `ten`
	("doc" sau khi đọc file, "khoa" sau khi khoá, "xoa" sau ba lệnh DELETE, "chen" sau mỗi mẻ INSERT bảng số,
	"doi_chieu" trước khi đọc lại, "cai_dat" sau khi ghi mốc, trước ls_info) rồi kiểm giao dịch được hoàn tác."""


def _chay(viec, *a):
	"""viec(*a) → (kết quả, None), hoặc (None, thông báo KHÔNG chứa dữ liệu) khi có lỗi."""
	tb = getattr(frappe.local, "message_log", None)
	so_tb = len(tb) if isinstance(tb, list) else None
	loi = None
	try:
		return viec(*a), None
	except (LoiFile, _TuChoi) as e:  # thông báo viết sẵn, chỉ nêu khoá / vị trí
		loi = str(e)
	except Exception as e:  # noqa: BLE001
		loi = e
	# Đã ra khỏi khối except: lỗi gốc không còn là "lỗi đang xử lý" — không gì bám theo được nữa.
	if so_tb is not None:
		del tb[so_tb:]  # frappe.throw bên trong (nếu có) đã ghi message_log — có thể kèm tên
	return None, (loi if isinstance(loi, str) else _loi_la(loi))


def _loi_la(e: BaseException) -> str:
	ten = type(e).__name__
	if ten in _LOI_KHOA:  # chờ khoá quá lâu / deadlock / 1020 (xem docstring module)
		return BAN
	_ghi_loi(e)
	return (f"Có lỗi ngoài dự kiến ({ten}) — chưa thay đổi gì. Chi tiết kỹ thuật (không kèm dữ liệu) đã ghi vào"
		" Error Log, tiêu đề \"bc ls_nap\".")


def _ghi_loi(e: BaseException) -> None:
	"""Error Log chỉ gồm tên loại lỗi + các khung file:dòng hàm — không str(lỗi), không biến cục bộ."""
	khung = [f"{os.path.basename(fr.f_code.co_filename)}:{dong} {fr.f_code.co_name}"
		for fr, dong in traceback.walk_tb(e.__traceback__)]
	try:
		frappe.log_error(title=f"bc ls_nap: {type(e).__name__}", message="\n".join([type(e).__name__, *khung]),
			defer_insert=True)
	except Exception:  # noqa: BLE001  (không ghi được log thì thôi — đừng che lỗi chính)
		pass


def _an_toan(viec, *a):
	"""Chạy lõi của một method whitelisted; lỗi → frappe.throw thông báo không chứa dữ liệu (request rollback)."""
	ket_qua, loi = _chay(viec, *a)
	if loi is not None:
		frappe.throw(loi, title=_("Số hệ thống cũ"))
	return ket_qua


def _san_sang():
	"""Meta guard (như sections.set_hidden): ba DocType + bốn field ls_* phải có trước khi đọc / ghi."""
	if not _ls.ready():
		raise _TuChoi(MIGRATE)


def _vao_ghi() -> dict:
	"""Mở đầu MỌI lệnh ghi: khoá BC Settings (SELECT … FOR UPDATE trên tabSingles) TRƯỚC mọi câu đọc khác, rồi mới kiểm
	đã migrate. Trả mọi ô của BC Settings đọc dưới khoá (giá trị thô, bản mới nhất)."""
	cu = frappe.db.get_singles_dict(DT, for_update=True)  # hai lượt nạp / chỉnh cùng lúc thì chờ nhau
	_buoc("khoa")
	_san_sang()
	return cu


def _chan_log() -> None:
	"""preview / commit / load_file: từ chối khi Frappe đang ghi log mọi câu truy vấn kèm giá trị (conf.logging == 2,
	frappe/database/database.py Database._log_query) — tên khách / mã hàng của file sẽ nằm trong log."""
	if frappe.conf.get("logging") == 2:
		raise _TuChoi(LOG_2)


# ─── Method whitelisted ─────────────────────────────────────────────────────
@frappe.whitelist(methods=["POST"])
def preview():
	"""Kiểm file tải lên (ô "file"), KHÔNG ghi gì. Trả:

	{sha256, state,                             # gửi lại cho commit(): đúng file này, đúng trạng thái này (_dau_vet)
	 file: {rows, customers, items, months, first, last},
	 totals: {sales, returns, net, qty, cartons},                       # cả file: Bán ra · Trả về · Thực bán · hộp
	 years: [{fy, label, start, end, sales, returns, net, qty}],        # năm TC của bc
	 regular_from,                              # tháng hệ thống cũ bắt đầu bán đều (_dau_deu): số cũ chỉ dùng từ đó
	 early: {first, last, sales, returns, net} | null,                  # số lẻ TRƯỚC tháng đó (không vào báo cáo)
	 suggested,                                 # mốc gợi ý §3.1 (đã chặn trước tháng hệ thống mới bắt đầu bán đều)
	 suggested_file,                            # gợi ý của riêng file (chưa chặn)
	 cutover: {value, why: chon|giu|goi_y|khong_co, note, by: admin|auto|null},   # mốc commit() sẽ dùng nếu
	                                            # không chọn mốc, và ls_info.cutover_by commit() sẽ ghi
	 late: {first, last, sales, returns, net} | null,                   # đuôi SAU mốc đó (không vào báo cáo)
	 live_first,                                # tháng hệ thống mới bắt đầu bán đều (_thang_moi_dau) | null
	 overlap: [{month, live_sales}],            # tháng từ regular_from đến mốc đó có cả số cũ lẫn số mới
	 loaded: {rows, customers, items, first, last, at, sha, cutover, cutover_by} | null,   # đang có trong hệ thống
	 same_file,                                 # file này chính là file đang nạp
	 manual: {customers: {kept, lost}, items: {kept, lost},             # liên kết sửa tay giữ được / mất
	          kinds: {kept: [nhóm hàng cũ], lost: [nhóm hàng cũ]}}}      # loại hàng đặt tay (ls_kind_map) giữ / mất
	Mốc khi không chọn: mốc QUẢN TRỊ đã đặt (cutover_by = admin) được giữ nếu file mới có số tháng đó (và tháng đó không
	trước regular_from); mốc lần nạp trước tự đặt theo gợi ý (auto) thì lấy gợi ý của file mới; không có gợi ý → không có
	mốc (khong_co).
	Từ chối khi máy chủ đang ghi log truy vấn kèm giá trị (site_config "logging": 2)."""
	_admin_guard()
	return _an_toan(_xem_truoc)


@frappe.whitelist(methods=["POST"])
def commit(sha256, cutover=None, state=None):
	"""Nạp lại ĐÚNG file đã kiểm (sha256 = mã preview() trả) — thay toàn bộ số cũ trong một giao dịch. cutover:
	tháng có số trong file, từ tháng hệ thống cũ bắt đầu bán đều trở đi (ghi cutover_by = admin); bỏ trống → như preview()
	báo: giữ mốc quản trị đã đặt nếu file mới có tháng đó, không thì mốc gợi ý (cutover_by = auto), không có gợi ý → để
	trống. Loại hàng đặt tay (ls_kind_map) của nhóm hàng cũ không còn trong file mới bị bỏ (ghi Version). Từ chối khi
	site_config có "logging": 2. Số cũ có mốc lần đầu thì các báo cáo dùng luôn (_bat_lan_dau).
	state: dấu vết trạng thái preview() trả (_dau_vet) — từ lần kiểm đó số cũ, mốc, loại hàng hay liên kết đã đổi (lượt
	nạp / chỉnh khác xong trước, cả khi xong trong lúc request này chờ khoá) thì điều người dùng vừa đồng ý không còn đúng
	→ từ chối, không ghi gì. Bỏ trống (gọi từ script) → không so.

	{ok, sha256, rows, customers, items, months, first, last, cutover, cutover_why, cutover_by, suggested,
	 linked: {customers, items}, manual: {customers, items}, in_reports, at}"""
	_admin_guard()
	return _an_toan(_nap_yeu_cau, sha256, cutover, state)


@frappe.whitelist(methods=["POST"])
def get_status(refresh=0):
	"""Trạng thái cho màn quản trị, mọi số đọc lại từ DB (luôn tươi — `refresh` chỉ để hợp lib/api.js):

	{ready, busy: có lượt nạp / chỉnh khác đang ghi, hoặc vừa ghi xong mà các số dưới đây chưa thấy (_dang_ghi),
	 state: dấu vết trạng thái (_dau_vet, so được với state của preview) | null,
	 available, in_reports, cutover, cutover_by: admin|auto|null, info,
	 months, totals: {sales, returns, net, qty}, years: [{fy, label, start, end, sales, returns, net, qty}],  # cả file
	 regular_from: tháng đầu số cũ được dùng (_ls.dau_dung) | null, early: số lẻ trước tháng đó, như late,
	 late: {first, last, sales, returns, net} | null, live_first, overlap: [{month, live_sales}],
	 match: {customers: {total, linked, manual, share}, items: {total, linked, manual, share},
	         unlinked_customers: [{name, customer, net}], unlinked_items: [{name, item_code, item_name, qty}]},
	 groups: [{old_group, channel, channel_label, customers, share}],
	 kinds: [{old_group, kind, default_kind, overridden, items, unlinked, share}]}

	share, net, qty của match, groups, kinds chỉ tính trên phần được dùng (từ regular_from). Chưa migrate → ready false,
	mọi thứ khác trống (không ném lỗi)."""
	_admin_guard()
	return _an_toan(_trang_thai)


@frappe.whitelist(methods=["POST"])
def set_cutover(cutover):
	"""Đổi mốc dùng số cũ — phải là một tháng đã nạp, từ tháng hệ thống cũ bắt đầu bán đều trở đi; mốc thành mốc quản trị
	đặt (ls_info.cutover_by = admin: nạp lại file vẫn có tháng đó thì giữ). Mốc đầu tiên thì các báo cáo dùng số cũ luôn
	(_bat_lan_dau). {cutover, changed, cutover_by}"""
	_admin_guard()
	return _an_toan(_dat_moc, cutover)


@frappe.whitelist(methods=["POST"])
def set_in_reports(on):
	"""Bật (1 / true) / tắt (0 / false) số cũ trong các báo cáo hiện tại. Bật khi chưa có số cũ dùng được → từ chối.
	{in_reports, changed}"""
	_admin_guard()
	return _an_toan(_dat_dung, on)


@frappe.whitelist(methods=["POST"])
def set_kind(old_group, kind):
	"""Đặt loại hàng (tet | traditional | other; "" = trở về mặc định) cho mã cũ CHƯA nối của một nhóm hàng cũ đã nạp.
	"" còn gỡ được ghi đè của nhóm KHÔNG còn trong số đã nạp (vẫn nằm trong ls_kind_map).
	{old_group, kind, default_kind, overridden, changed}"""
	_admin_guard()
	return _an_toan(_dat_loai, old_group, kind)


@frappe.whitelist(methods=["POST"])
def rematch():
	"""Tìm liên kết cho các dòng manual = 0 theo tên khách, mã và tên hàng — liên kết đang có được GIỮ, kể cả khi khách /
	mã đã đổi tên hay được gộp (luật ở bc.api._ls_khop); gỡ liên kết treo (bản ghi đích đã xoá), tính lại tỉnh. Chỉ trả
	số đếm: {customers: {total, linked, manual, changed, dangling}, items: {…}}"""
	_admin_guard()
	return _an_toan(_khop_lai)


@frappe.whitelist(methods=["POST"])
def clear():
	"""Xoá cả ba bảng số cũ, đặt lại bốn ô ls_* của BC Settings. {rows, customers, items} = số dòng đã xoá."""
	_admin_guard()
	return _an_toan(_xoa_het)


def load_file(path, cutover=None):
	"""KHÔNG whitelisted — cho bench execute (xem docstring module). Cùng lõi với commit(); tự commit, xoá cache.
	Lỗi → rollback rồi SystemExit("bc ls_nap: <thông báo không chứa dữ liệu>"). Chỉ trả số đếm.
	Từ chối khi site_config có "logging": 2 (mọi câu truy vấn kèm giá trị vào log). Đừng chạy trên site bật
	developer_mode: câu lỗi ProgrammingError được ghi log kèm giá trị (tên khách, mã hàng)."""
	ket_qua, loi = _chay(_nap_tep, path, cutover)
	if loi is not None:
		frappe.db.rollback()
		raise SystemExit("bc ls_nap: " + loi)
	frappe.db.commit()
	clear_cache()
	return {k: ket_qua[k] for k in ("rows", "customers", "items", "months", "cutover", "linked", "manual")}


# ─── Đọc file ────────────────────────────────────────────────────────────────
def _tep_tai_len() -> bytes:
	"""Nội dung ô "file" của request multipart (frappe.request.files) — tối đa GH_TEP byte."""
	req = frappe.request
	files = getattr(req, "files", None) if req else None
	tep = files.get("file") if files is not None else None
	if not tep:  # FileStorage không tên (ô file để trống) cũng là "không có"
		raise _TuChoi("Chưa có file: gửi file .html / .json của bảng phân tích cũ trong ô \"file\".")
	data = tep.stream.read(GH_TEP + 1)
	if len(data) > GH_TEP:
		raise _TuChoi(f"File lớn hơn {GH_TEP // (1024 * 1024)} MB — không phải file của bảng phân tích cũ"
			" (file thật khoảng 2–3 MB).")
	return data


def _doc(data: bytes) -> dict:
	"""Bytes của file → dữ liệu đã kiểm (bc.api._ls_doc.giai_ma). Chưa ghi gì."""
	try:
		text = data.decode("utf-8-sig")
	except UnicodeDecodeError:
		raise _TuChoi("File không đọc được theo mã UTF-8 — không phải file của bảng phân tích cũ (hoặc đã bị lưu lại"
			" bằng mã khác).") from None
	f = giai_ma(tach_raw(text))
	_buoc("doc", f)
	return f


def _thang_co_dong(f: dict) -> list:
	"""Các tháng của file có ít nhất một dòng số, tăng dần."""
	return [x["month"] for x in f["by_month"] if x["rows"]]


def _dau_deu(f: dict) -> str:
	"""Tháng hệ thống cũ BẮT ĐẦU bán đều (thang_dau_deu) → ls_info.regular_from: số cũ chỉ được dùng từ tháng này (_ls.
	dau_dung), các dòng trước đó là số lẻ. Không có tháng bán đều nào → tháng đầu có dòng."""
	return thang_dau_deu(f["by_month"]) or _thang_co_dong(f)[0]


# ─── preview ─────────────────────────────────────────────────────────────────
def _xem_truoc() -> dict:
	_chan_log()
	_san_sang()
	data = _tep_tai_len()
	sha = hashlib.sha256(data).hexdigest()
	f = _doc(data)
	c = _ls.cfg()
	# Cùng giá trị thô commit() đọc dưới khoá → cùng mốc, cùng cutover_by, cùng loại hàng bị bỏ (nếu không ai chen giữa)
	tho = frappe.db.get_singles_dict(DT)
	ai_dat = _ai_dat(tho.get("ls_info"), c["cutover"])
	thang, tu, moi = _thang_co_dong(f), _dau_deu(f), _ban_moi()
	dung = [t for t in thang if t >= tu]
	live_first = _thang_moi_dau(moi)
	goi_y = _goi_y(dung, f["suggested_cutover"], live_first)
	moc, ly_do, boi = _chon_moc(dung, None, c["cutover"], ai_dat, goi_y)
	so_thang = [(x["month"], x["sales"], x["returns"], x["qty"]) for x in f["by_month"] if x["rows"]]
	t = f["totals"]
	dang_co = _dang_co(c, ai_dat)
	giu_loai, mat_loai = _loai_giu_mat(_ls.parse_kind_map(tho.get("ls_kind_map")), f["items"])
	return {
		"sha256": sha,
		"state": _dau_vet(tho),
		"file": {"rows": t["rows"], "customers": len(f["customers"]), "items": len(f["items"]),
			"months": len(thang), "first": thang[0], "last": thang[-1]},
		"totals": {k: t[k] for k in ("sales", "returns", "net", "qty", "cartons")},
		"years": _theo_nam(so_thang, _ls.fy_start_month()),
		"regular_from": tu,
		"early": _truoc_deu(so_thang, tu),
		"suggested": goi_y,
		"suggested_file": f["suggested_cutover"],
		"cutover": {"value": moc, "why": ly_do, "note": _LY_DO[ly_do], "by": boi},
		"late": _sau_moc(so_thang, moc),
		"live_first": live_first,
		"overlap": _trung(dung, moc, moi),
		"loaded": dang_co,
		"same_file": bool(dang_co and dang_co["sha"] == sha[:16]),
		"manual": {
			"customers": _giu_mat(_ls.CUSTOMERS, "customer_name", "customer", "Customer",
				{x["name"] for x in f["customers"]}),
			"items": _giu_mat(_ls.ITEMS, "item_code", "item", "Item", {x["code"] for x in f["items"]}),
			"kinds": {"kept": giu_loai, "lost": mat_loai},
		},
	}


def _dang_co(c: dict, ai_dat: str | None) -> dict | None:
	"""Số cũ đang có trong hệ thống (đếm lại từ DB) + thông tin lần nạp cuối; chưa có gì → None."""
	n, dau, cuoi = frappe.db.sql(f"SELECT COUNT(*), MIN(period), MAX(period) FROM `tab{_ls.FACT}`")[0]
	if not n:
		return None
	info = c["info"] or {}
	return {"rows": n, "customers": _dem(_ls.CUSTOMERS), "items": _dem(_ls.ITEMS), "first": _ls.month_of(dau),
		"last": _ls.month_of(cuoi), "at": info.get("at"), "sha": info.get("sha"), "cutover": c["cutover"],
		"cutover_by": ai_dat}


def _loai_giu_mat(km: dict, hang: list) -> tuple:
	"""Loại hàng đặt tay (ls_kind_map đã làm sạch) khi nạp file có các mã `hang`: ([nhóm giữ], [nhóm mất]) — nhóm
	hàng cũ so Y HỆT trong Python với nhóm của các mã trong file; hai danh sách xếp theo chữ."""
	nhom = {x["group"] for x in hang}
	return sorted(g for g in km if g in nhom), sorted(g for g in km if g not in nhom)


def _giu_mat(bang: str, cot_khoa: str, cot_lk: str, dich: str, khoa_file: set) -> dict:
	"""Liên kết sửa tay hiện có: bao nhiêu được áp lại khi nạp file này (đúng tên / mã cũ, đích còn) / bao nhiêu mất."""
	dang, tong = _lien_ket(bang, cot_khoa, cot_lk, dich)
	giu = sum(1 for k, (_lk, tay) in dang.items() if tay and k in khoa_file)
	return {"kept": giu, "lost": tong - giu}


def _dau_vet(o: dict, khoa: bool = False) -> str:
	"""Dấu vết của trạng thái mà kết quả kiểm tra một file nói tới (số cũ đang có, mốc, loại hàng đặt tay, liên kết):
	băm ba ô thô ls_cutover, ls_kind_map, ls_info trong `o` (BC Settings; ls_info có giờ và mã file của lần nạp cuối) với
	số dòng, lần sửa cuối của hai bảng khách, mã hàng cũ → 16 ký tự hex. Lượt nạp, xoá, đổi mốc / loại hàng, "Khớp lại"
	hay sửa trên Desk mà có đổi gì thì dấu vết đổi theo. khoa=True (commit, sau _vao_ghi): đọc KHOÁ — bản đã commit mới
	nhất."""
	phan = [o.get(k) or "" for k in ("ls_cutover", "ls_kind_map", "ls_info")]
	for bang in (_ls.CUSTOMERS, _ls.ITEMS):
		n, luc = frappe.db.sql(f"SELECT COUNT(*), MAX(modified) FROM `tab{bang}`" + (_DOC_KHOA if khoa else ""))[0]
		phan += [n, str(luc or "")]
	return hashlib.sha256(json.dumps(phan, ensure_ascii=False).encode()).hexdigest()[:16]


# ─── commit / load_file: lõi nạp ─────────────────────────────────────────────
def _nap_yeu_cau(sha256, cutover, state) -> dict:
	_chan_log()
	ma = str(sha256 or "").strip().lower()
	if not _SHA.fullmatch(ma):
		raise _TuChoi("Thiếu mã kiểm tra của file (sha256) — bấm \"Kiểm tra file\" trước khi nạp.")
	cu = _vao_ghi()
	if state not in (None, "") and str(state).strip() != _dau_vet(cu, khoa=True):
		raise _TuChoi(DA_DOI)
	data = _tep_tai_len()
	if hashlib.sha256(data).hexdigest() != ma:
		raise _TuChoi("File gửi lên khác file đã kiểm tra (mã SHA-256 không khớp) — chưa nạp gì; kiểm tra lại file.")
	return _nap(cu, _doc(data), ma, cutover)


def _nap_tep(path, cutover) -> dict:
	_chan_log()
	cu = _vao_ghi()
	try:
		with open(path, "rb") as fh:
			data = fh.read(GH_TEP_LENH + 1)
	except (OSError, TypeError, ValueError):
		raise _TuChoi("Không mở được file — kiểm lại đường dẫn và quyền đọc.") from None
	if len(data) > GH_TEP_LENH:
		raise _TuChoi(f"File lớn hơn {GH_TEP_LENH // (1024 * 1024)} MB — không phải file của bảng phân tích cũ.")
	return _nap(cu, _doc(data), hashlib.sha256(data).hexdigest(), cutover)


def _nap(cu: dict, f: dict, sha: str, cutover=None) -> dict:
	"""LÕI nạp (commit và load_file dùng chung). `cu` = BC Settings đọc dưới khoá (_vao_ghi đã chạy — bên gọi khoá
	TRƯỚC khi đọc bất cứ gì khác); `f` = file đã đọc + kiểm (giai_ma), chưa ghi gì. Thứ tự: tháng hệ thống cũ bắt đầu bán
	đều → kiểm mốc chọn → tháng hệ thống mới bắt đầu bán đều (Sales Invoice, SAU khoá) → mốc + cutover_by → đọc KHOÁ mọi
	liên kết đang có + bản ghi đang dùng → tính liên kết (đang có thì áp lại theo đúng tên / mã cũ: sửa tay kể cả để
	trống, tự khớp kể cả khi khách / mã đã đổi tên; còn lại tự khớp §4.1 — _ls_khop.chot_khach / chot_hang) và tỉnh →
	DELETE ba bảng → INSERT từng mẻ 500 dòng → đọc lại (đọc khoá) COUNT / SUM so với file (lệch → huỷ) → ls_cutover và
	ls_kind_map (bỏ nhóm hàng cũ không còn trong file) + MỘT Version khi đổi → ls_info → xoá cache ngay và sau commit.
	ls_in_reports: bật khi số cũ có mốc lần đầu (_bat_lan_dau), còn lại giữ nguyên. Liên kết và tỉnh được tính TRƯỚC khi
	ghi nên mỗi dòng chỉ một lệnh INSERT, không UPDATE lại. Các tháng trước tháng bắt đầu bán đều vẫn được nạp (đối
	chiếu với file), chỉ không được dùng, không được làm mốc."""
	thang, tu = _thang_co_dong(f), _dau_deu(f)
	dung = [t for t in thang if t >= tu]
	chon = _moc_chon(cutover, thang, tu)
	live_first = _thang_moi_dau(_ban_moi())
	goi_y = _goi_y(dung, f["suggested_cutover"], live_first)
	hien_tai = _ls.norm_cutover(cu.get("ls_cutover"))
	moc, ly_do, boi = _chon_moc(dung, chon, hien_tai, _ai_dat(cu.get("ls_info"), hien_tai), goi_y)

	khach, hang = f["customers"], f["items"]
	ten_khach = [x["name"] for x in khach]
	ma_hang = [(x["code"], x["name"]) for x in hang]
	dang_k, _tay = _lien_ket(_ls.CUSTOMERS, "customer_name", "customer", "Customer", khoa=True)
	dang_h, _tay = _lien_ket(_ls.ITEMS, "item_code", "item", "Item", khoa=True)
	lk_k = chot_khach(ten_khach, frappe.db.sql("SELECT name, customer_name FROM `tabCustomer`"),
		{i: dang_k[t] for i, t in enumerate(ten_khach) if t in dang_k})
	lk_h = chot_hang(ma_hang, frappe.db.sql("SELECT name, item_name FROM `tabItem`"),
		{i: dang_h[m] for i, (m, _t) in enumerate(ma_hang) if m in dang_h})
	tinh = [resolve(x["province"], None, x["name"]) for x in khach]

	for bang in (_ls.FACT, _ls.CUSTOMERS, _ls.ITEMS):
		frappe.db.sql(f"DELETE FROM `tab{bang}`")
	_buoc("xoa")

	luc, user = now(), frappe.session.user
	ten_k = [f"LSK-{i:05d}" for i in range(1, len(khach) + 1)]
	ten_h = [f"LSM-{i:05d}" for i in range(1, len(hang) + 1)]
	ky = [t + "-01" for t in f["months"]]
	_chen(_ls.CUSTOMERS, _COT_KHACH, khach, lambda i, x: (ten_k[i], luc, luc, user, user, 0, 0, x["name"], x["group"],
		x["province"], tinh[i], lk_k[i][0], lk_k[i][1]))
	_chen(_ls.ITEMS, _COT_HANG, hang, lambda i, x: (ten_h[i], luc, luc, user, user, 0, 0, x["code"], x["name"],
		x["group"], x["per_carton"], lk_h[i][0], lk_h[i][1]))
	_chen(_ls.FACT, _COT_SO, f["facts"], lambda i, r: (f"LS-{i + 1:07d}", luc, luc, user, user, 0, 0, ky[r[0]],
		ten_k[r[1]], ten_h[r[2]], r[3], r[4], r[5], r[6]), buoc="chen")

	_buoc("doi_chieu")
	_doi_chieu(f)

	doi = []
	moc_cu, moc_moi = cu.get("ls_cutover") or "", moc or ""
	if moc_moi != moc_cu:
		frappe.db.set_single_value(DT, "ls_cutover", moc_moi)
		doi.append(["ls_cutover", moc_cu, moc_moi])
	bat = _bat_lan_dau(cu, moc)
	doi += bat
	# Loại hàng đặt tay cho nhóm hàng cũ không còn trong file mới: bỏ (nhóm đó không còn mã nào để áp)
	km_text = cu.get("ls_kind_map") or ""
	km = _ls.parse_kind_map(km_text)
	giu_loai, mat_loai = _loai_giu_mat(km, hang)
	if mat_loai:
		km_moi = {g: km[g] for g in giu_loai}
		text = json.dumps(km_moi, ensure_ascii=False, sort_keys=True) if km_moi else ""
		frappe.db.set_single_value(DT, "ls_kind_map", text)
		doi.append(["ls_kind_map", km_text, text])
	if doi:
		_version(doi)
	_buoc("cai_dat")
	info = {"at": luc, "rows": f["totals"]["rows"], "customers": len(khach), "items": len(hang), "first": thang[0],
		"last": thang[-1], "sha": sha[:16], "suggested": goi_y, "regular_from": tu}
	if moc:
		info["cutover_by"] = boi
	frappe.db.set_single_value(DT, "ls_info", json.dumps(info, ensure_ascii=False, sort_keys=True))
	clear_cache()
	frappe.db.after_commit.add(clear_cache)  # request khác chen giữa lúc xoá và lúc commit vẫn có thể ghi cache cũ
	return {
		"ok": True, "sha256": sha, "rows": f["totals"]["rows"], "customers": len(khach), "items": len(hang),
		"months": len(thang), "first": thang[0], "last": thang[-1], "cutover": moc, "cutover_why": ly_do,
		"cutover_by": boi, "suggested": goi_y,
		"linked": {"customers": sum(1 for lk, _m in lk_k if lk), "items": sum(1 for lk, _m in lk_h if lk)},
		"manual": {"customers": sum(m for _lk, m in lk_k), "items": sum(m for _lk, m in lk_h)},
		"in_reports": bool(moc) and (bool(bat) or _ls.is_on(cu.get("ls_in_reports"))), "at": luc,
	}


def _lien_ket(bang: str, cot_khoa: str, cot_lk: str, dich: str, khoa: bool = False) -> tuple:
	"""Liên kết đang có của một bảng chiều → ({tên / mã cũ: (tên bản ghi đích | None, sửa tay 0|1)}, số dòng sửa tay).
	Dòng sửa tay để trống giữ là (None, 1): "đã xem, không có bản ghi tương ứng". Liên kết treo (đích đã bị xoá) và dòng
	tự khớp còn trống không có mặt — bên gọi tìm lại từ đầu cho chúng. Đích tra bằng LEFT JOIN trên khoá chính rồi so
	lại đúng từng ký tự (_ls.dich_that), như mọi nơi đọc liên kết.
	khoa=True (lượt nạp, sau _vao_ghi): đọc KHOÁ — thấy cả liên kết vừa lưu trên Desk sau ảnh chụp của request."""
	rows = frappe.db.sql(f"""SELECT d.`{cot_khoa}`, d.`{cot_lk}`, d.manual, s.name FROM `tab{bang}` d
		LEFT JOIN `tab{dich}` s ON s.name = d.`{cot_lk}`""" + (_DOC_KHOA if khoa else ""))
	return _con_hieu_luc((x[0], x[1], x[2], _ls.dich_that(x[1], x[3])) for x in rows), sum(1 for x in rows if x[2])


def _con_hieu_luc(rows) -> dict:
	"""[(khoá, liên kết, sửa tay, đích đã tra | None)] → {khoá: (liên kết | None, sửa tay 0|1)}: chỉ liên kết còn hiệu
	lực và dòng sửa tay để trống — đúng tham số `dang` của _ls_khop.chot_khach / chot_hang."""
	return {k: (lk or None, 1 if tay else 0) for k, lk, tay, dich in rows if (dich if lk else tay)}


def _chen(bang: str, cot: tuple, nguon: list, dung, buoc: str | None = None) -> None:
	"""INSERT nhiều dòng một câu lệnh, từng mẻ LO dòng; mọi giá trị qua tham số %s. dung(i, x) → bộ giá trị của
	phần tử thứ i. Dựng từng mẻ một (không giữ cả bảng hai lần trong bộ nhớ)."""
	cot_sql = ", ".join("`" + c + "`" for c in cot)
	mot = "(" + ", ".join(["%s"] * len(cot)) + ")"
	for a in range(0, len(nguon), LO):
		me = nguon[a:a + LO]
		frappe.db.sql(f"INSERT INTO `tab{bang}` ({cot_sql}) VALUES " + ", ".join([mot] * len(me)),
			[v for i, x in enumerate(me, a) for v in dung(i, x)])
		if buoc:
			_buoc(buoc, a // LO)


def _doi_chieu(f: dict) -> None:
	"""Đọc lại sau khi ghi: số dòng, tổng tiền / hộp / thùng cả bảng và từng tháng, số khách, số mã — phải bằng ĐÚNG
	số của file. Lệch → Error Log (không kèm số) + huỷ.

	Cần đọc KHOÁ: đọc thường của REPEATABLE READ ra ảnh chụp lấy từ đầu giao dịch. Một lượt khác (clear / nạp) đã xoá
	dòng cũ và commit SAU ảnh chụp đó (trong lúc request này chờ khoá) thì DELETE của mình — vốn là đọc tươi — không
	thấy những dòng ấy nữa, còn đọc thường lại vẫn thấy: dòng cũ "ma" + dòng mình vừa chèn → lệch giả → từ chối nhầm
	một lượt nạp đúng. Đọc khoá ra bản mới nhất: đúng các dòng mình vừa chèn (đã mang khoá ghi của chính mình)."""
	t = f["totals"]
	n, s, r, q, th = frappe.db.sql(
		f"SELECT COUNT(*), SUM(sales), SUM(returns), SUM(qty), SUM(cartons) FROM `tab{_ls.FACT}`" + _DOC_KHOA)[0]
	thang = {_ls.month_of(p): (c, _so(a), _so(b), _so(d)) for p, c, a, b, d in frappe.db.sql(
		f"SELECT period, COUNT(*), SUM(sales), SUM(returns), SUM(qty) FROM `tab{_ls.FACT}` GROUP BY period"
		+ _DOC_KHOA)}
	can = {x["month"]: (x["rows"], x["sales"], x["returns"], x["qty"]) for x in f["by_month"] if x["rows"]}
	if ((n, _so(s), _so(r), _so(q), _so(th)) != (t["rows"], t["sales"], t["returns"], t["qty"], t["cartons"])
			or thang != can or _dem(_ls.CUSTOMERS, khoa=True) != len(f["customers"])
			or _dem(_ls.ITEMS, khoa=True) != len(f["items"])):
		try:
			frappe.log_error(title="bc ls_nap: doc lai lech",
				message="Số đọc lại sau khi ghi khác số của file (log không ghi số liệu).", defer_insert=True)
		except Exception:  # noqa: BLE001
			pass
		raise _TuChoi("Đọc lại sau khi ghi không khớp số của file — đã huỷ lượt nạp, số cũ còn nguyên.")


def _version(changed: list) -> None:
	"""set_single_value bỏ qua ORM (không có Version) → tự ghi vào dòng thời gian BC Settings, như sections."""
	frappe.get_doc({
		"doctype": "Version", "ref_doctype": DT, "docname": DT,
		"data": json.dumps({"added": [], "removed": [], "row_changed": [], "changed": changed}, ensure_ascii=False),
	}).insert(ignore_permissions=True)


# ─── Mốc ─────────────────────────────────────────────────────────────────────
def _moc_chon(cutover, thang: list, tu: str) -> str | None:
	"""Mốc quản trị chọn khi nạp: bỏ trống → None; có thì phải là một tháng có số trong file, không trước tháng hệ thống
	cũ bắt đầu bán đều `tu`."""
	if cutover is None or cutover == "":
		return None
	m = _ls.norm_cutover(cutover)
	if m is None or m not in thang:
		raise _TuChoi("Mốc phải là một tháng (YYYY-MM) có số liệu trong file.")
	if m < tu:
		raise _TuChoi(MOC_SOM)
	return m


def _goi_y(thang: list, goi_y_file: str | None, live_first: str | None) -> str | None:
	"""Mốc gợi ý (§3.1): gợi ý của file (tháng cuối còn bán ra ≥ 10 % trung vị), chặn ở tháng liền trước tháng đầu
	hệ thống mới bán đều; rơi vào tháng không có số → lùi về tháng có số gần nhất trước đó; không còn tháng nào → None.
	thang: các tháng được làm mốc (có số, từ tháng hệ thống cũ bắt đầu bán đều)."""
	tran = goi_y_file
	if tran and live_first:
		tran = min(tran, _ls.add_month(live_first, -1))
	if not tran:
		return None
	duoi = [t for t in thang if t <= tran]
	return duoi[-1] if duoi else None


def _chon_moc(thang: list, chon: str | None, hien_tai: str | None, ai_dat: str | None, goi_y: str | None) -> tuple:
	"""(mốc, vì sao, cutover_by sẽ ghi): mốc chọn khi nạp ("chon", admin) > mốc QUẢN TRỊ đang dùng nếu file mới có số
	tháng đó ("giu", admin) > mốc gợi ý của file mới ("goi_y", auto) > không có ("khong_co", None). Mốc đang dùng do
	lần nạp trước tự đặt theo gợi ý (auto) KHÔNG được giữ: file mới thì gợi ý mới. thang: như _goi_y."""
	if chon:
		return chon, "chon", "admin"
	if hien_tai and ai_dat == "admin" and hien_tai in thang:
		return hien_tai, "giu", "admin"
	if goi_y:
		return goi_y, "goi_y", "auto"
	return None, "khong_co", None


def _json_obj(text) -> dict:
	"""JSON object lưu trong một ô → dict; trống / hỏng / không phải object / lồng quá sâu → {}."""
	try:
		d = json.loads(text) if isinstance(text, str) and text.strip() else None
	except (ValueError, RecursionError):
		return {}
	return d if isinstance(d, dict) else {}


def _ai_dat(info_text, hien_tai: str | None) -> str | None:
	"""Ai đặt mốc đang lưu `hien_tai`: "admin" (chọn khi nạp, set_cutover, hoặc được giữ từ đó) | "auto" (lần nạp tự
	đặt theo gợi ý) | None (chưa có mốc). ls_info ghi "cutover_by": "admin" → admin. Còn lại — ghi "auto", hoặc ls_info
	cũ chưa có khoá này: mốc đang lưu = mốc gợi ý ls_info đã ghi → auto; khác → admin (mốc đã đổi ngoài lượt nạp)."""
	if not hien_tai:
		return None
	d = _json_obj(info_text)
	if d.get("cutover_by") == "admin":
		return "admin"
	return "auto" if hien_tai == _ls.norm_cutover(d.get("suggested")) else "admin"


def _ghi_ai_dat(cu: dict, ai: str) -> None:
	"""Ghi lại ls_info.cutover_by (KHÔNG Version: ls_info là sổ của bộ nạp, không phải cài đặt). ls_info trống / hỏng
	→ để nguyên: đọc ra "admin" theo luật ls_info cũ (không có mốc gợi ý nào bằng mốc đang lưu)."""
	d = _json_obj(cu.get("ls_info"))
	if not d or d.get("cutover_by") == ai:
		return
	d["cutover_by"] = ai
	frappe.db.set_single_value(DT, "ls_info", json.dumps(d, ensure_ascii=False, sort_keys=True))


# ─── Số hệ thống mới (Sales Invoice) ─────────────────────────────────────────
def _ban_moi() -> list:
	"""Bán ra và số hoá đơn bán từng tháng của hệ thống mới (hoá đơn đã duyệt, không opening, không tính hoá đơn trả):
	[{month, sales, rows}] tăng dần."""
	rows = frappe.db.sql(f"""SELECT YEAR(si.posting_date), MONTH(si.posting_date), SUM({SI_AMOUNT}), COUNT(*)
		FROM `tabSales Invoice` si
		WHERE si.docstatus = 1 AND {OPENING_FILTER} AND IFNULL(si.is_return, 0) = 0 AND si.posting_date IS NOT NULL
		GROUP BY YEAR(si.posting_date), MONTH(si.posting_date)""")
	return [{"month": m, "sales": v, "rows": n} for m, v, n in sorted(
		(f"{int(y):04d}-{int(t):02d}", _so(v), n) for y, t, v, n in rows)]


def _thang_moi_dau(moi: list) -> str | None:
	"""Tháng hệ thống mới BẮT ĐẦU bán đều (thang_dau_deu, cùng luật với số cũ; mới chạy một tháng → tháng đó). Không lấy
	ngày hoá đơn sớm nhất, cũng không lấy tháng bán đều đầu tiên: một hoá đơn lùi ngày, một hoá đơn to hay một tháng chạy
	thử trước khi hệ thống mới chạy sẽ kéo mốc gợi ý lùi theo, bỏ số cũ của mọi tháng sau nó. Tháng lẻ đó vẫn hiện ở
	_trung."""
	return thang_dau_deu(moi, moi=True)


def _trung(thang: list, moc: str | None, moi: list) -> list:
	"""Tháng ≤ mốc có cả số cũ (có dòng, từ tháng bắt đầu bán đều) lẫn bán ra của hệ thống mới — tháng đó được cộng cả
	hai nguồn (§3.1)."""
	return [{"month": x["month"], "live_sales": x["sales"]} for x in moi
		if moc and x["month"] <= moc and x["sales"] > 0 and x["month"] in thang]


# ─── get_status ──────────────────────────────────────────────────────────────
def _rong(ready: bool) -> dict:
	return {
		"ready": ready, "busy": False, "state": None, "available": False, "in_reports": False, "cutover": None,
		"cutover_by": None, "info": None, "months": [],
		"totals": {"sales": 0, "returns": 0, "net": 0, "qty": 0}, "years": [], "regular_from": None, "early": None,
		"late": None, "live_first": None, "overlap": [],
		"match": {"customers": {"total": 0, "linked": 0, "manual": 0, "share": None},
			"items": {"total": 0, "linked": 0, "manual": 0, "share": None},
			"unlinked_customers": [], "unlinked_items": []},
		"groups": [], "kinds": [],
	}


def _dang_ghi() -> bool:
	"""Có lượt ghi khác (nạp, xoá, đổi mốc …) đang giữ khoá BC Settings mà chưa commit? Hỏi khoá chia sẻ, KHÔNG chờ, trên
	đúng các dòng _vao_ghi() khoá (cùng điều kiện WHERE); hỏi được thì giữ tới hết request, nên không lượt ghi nào chen
	vào giữa lúc hỏi và lúc đọc số. Gọi TRƯỚC khi đọc số.
	Ảnh chụp của request có từ trước đó (lúc Frappe đọc phiên đăng nhập): một lượt ghi commit xong trong lúc ấy thì khoá
	đã nhả mà các câu đọc thường vẫn ra số cũ — nhận ra bằng ls_info đọc khoá khác ls_info đọc thường → cũng là True,
	để trang hỏi lại. Lỗi khác lỗi khoá không làm hỏng get_status: coi như không có ai đang ghi."""
	try:
		khoa = dict(frappe.db.sql("SELECT field, value FROM `tabSingles` WHERE doctype = %s LOCK IN SHARE MODE NOWAIT",
			(DT,)))
		return (khoa.get("ls_info") or "") != (frappe.db.get_singles_dict(DT).get("ls_info") or "")
	except Exception as e:  # noqa: BLE001
		return type(e).__name__ in _LOI_KHOA


def _trang_thai() -> dict:
	if not _ls.ready():
		return _rong(False)
	ban = _dang_ghi()
	c, tho = _ls.cfg(), frappe.db.get_singles_dict(DT)
	moc = c["cutover"]
	so_thang = [(_ls.month_of(p), _so(s), _so(r), _so(q)) for p, s, r, q in frappe.db.sql(
		f"SELECT period, SUM(sales), SUM(returns), SUM(qty) FROM `tab{_ls.FACT}` GROUP BY period ORDER BY period")]
	thang = [x[0] for x in so_thang]
	s, r = sum(x[1] for x in so_thang), sum(x[2] for x in so_thang)
	tu = _ls.dau_dung(thang[0], c["info"]) if thang else None
	# Phần được dùng: từ `tu` đến hết mốc (chưa có mốc → đến tháng cuối đã nạp) — nhóm, loại tính trên cả phần đó; tỷ lệ
	# khớp: CUA_SO tháng cuối của nó
	han = moc or (thang[-1] if thang else None)
	d = tu + "-01" if tu else None
	a = max(d or "", _ls.add_month(han, 1 - CUA_SO) + "-01") if han else None
	b = str(_ls.month_end(han)) if han else None
	ra, moi = _rong(True), _ban_moi()
	ra.update({
		"busy": ban, "state": _dau_vet(tho),
		"available": _ls.available(c), "in_reports": _ls.in_reports(c), "cutover": moc,
		"cutover_by": _ai_dat(tho.get("ls_info"), moc), "info": c["info"],
		"months": thang,
		"totals": {"sales": s, "returns": r, "net": s - r, "qty": sum(x[3] for x in so_thang)},
		"years": _theo_nam(so_thang, _ls.fy_start_month()),
		"regular_from": tu, "early": _truoc_deu(so_thang, tu),
		"late": _sau_moc(so_thang, moc),
		"live_first": _thang_moi_dau(moi),
		"overlap": _trung([t for t in thang if t >= tu], moc, moi),
	})
	_khach_trang_thai(ra, {"d": d, "a": a, "b": b})
	_hang_trang_thai(ra, {"d": d, "a": a, "b": b}, c["kind_map"])
	return ra


def _khach_trang_thai(ra: dict, ky: dict) -> None:
	"""match.customers, unlinked_customers (Thực bán trong cửa sổ [a, b]), groups (Thực bán của phần được dùng [d, b])."""
	rows = frappe.db.sql(f"""SELECT k.name, k.customer_name, k.old_group, k.customer, k.manual, c.name,
			SUM(CASE WHEN h.period BETWEEN %(a)s AND %(b)s THEN h.sales - h.returns ELSE 0 END),
			SUM(CASE WHEN h.period BETWEEN %(d)s AND %(b)s THEN h.sales - h.returns ELSE 0 END)
		FROM `tab{_ls.CUSTOMERS}` k
		LEFT JOIN `tabCustomer` c ON c.name = k.customer
		LEFT JOIN `tab{_ls.FACT}` h ON h.customer = k.name
		GROUP BY k.name, k.customer_name, k.old_group, k.customer, k.manual, c.name
		ORDER BY k.name""", ky)
	tong = noi = da_noi = 0
	chua, nhom = [], {}
	for ten, ten_cu, nhom_cu, lk, tay, dich, cua_so, den_han in rows:
		cua_so, den_han = _so(cua_so), _so(den_han)
		tong += cua_so
		if _ls.dich_that(lk, dich):
			da_noi += 1
			noi += cua_so
		elif not (tay and not lk):  # sửa tay để trống = đã xem, không có khách tương ứng → không cần sửa nữa
			chua.append({"name": ten, "customer": ten_cu, "net": cua_so})
		g = nhom.setdefault(nhom_cu or "", [0, 0])
		g[0] += 1
		g[1] += den_han
	chua.sort(key=lambda x: (-x["net"], x["name"]))
	ra["match"]["customers"] = {"total": len(rows), "linked": da_noi,
		"manual": sum(1 for x in rows if x[4]), "share": pct(noi, tong)}
	ra["match"]["unlinked_customers"] = chua[:TOP]
	kenh = _ls.old_channels(nhom)
	tong_nhom = sum(v[1] for v in nhom.values())
	ra["groups"] = [{"old_group": g, "channel": kenh[g], "channel_label": CHANNEL_LABELS[kenh[g]],
		"customers": v[0], "share": pct(v[1], tong_nhom)}
		for g, v in sorted(nhom.items(), key=lambda x: (-x[1][1], x[0]))]


def _hang_trang_thai(ra: dict, ky: dict, kind_map: dict) -> None:
	"""match.items, unlinked_items (hộp trong cửa sổ [a, b]; bỏ mã giả) và kinds (Bán ra của phần được dùng [d, b])."""
	rows = frappe.db.sql(f"""SELECT m.name, m.item_code, m.item_name, m.old_group, m.item, m.manual, i.name,
			SUM(CASE WHEN h.period BETWEEN %(a)s AND %(b)s THEN h.qty ELSE 0 END),
			SUM(CASE WHEN h.period BETWEEN %(d)s AND %(b)s THEN h.sales ELSE 0 END)
		FROM `tab{_ls.ITEMS}` m
		LEFT JOIN `tabItem` i ON i.name = m.item
		LEFT JOIN `tab{_ls.FACT}` h ON h.item = m.name
		GROUP BY m.name, m.item_code, m.item_name, m.old_group, m.item, m.manual, i.name
		ORDER BY m.name""", ky)
	tong = noi = da_noi = 0
	chua, nhom = [], {}
	for ten, ma, ten_hang, nhom_cu, lk, tay, dich, cua_so, den_han in rows:
		cua_so, den_han = _so(cua_so), _so(den_han)
		dich = _ls.dich_that(lk, dich)
		tong += cua_so
		if dich:
			da_noi += 1
			noi += cua_so
		elif not (tay and not lk) and not la_ma_gia(ma):
			chua.append({"name": ten, "item_code": ma, "item_name": ten_hang, "qty": cua_so})
		g = nhom.setdefault(nhom_cu or "", [0, 0, 0])
		g[0] += 1
		g[1] += 0 if dich else 1
		g[2] += den_han
	chua.sort(key=lambda x: (-x["qty"], x["name"]))
	ra["match"]["items"] = {"total": len(rows), "linked": da_noi,
		"manual": sum(1 for x in rows if x[5]), "share": pct(noi, tong)}
	ra["match"]["unlinked_items"] = chua[:TOP]
	loai = _ls.group_kinds(nhom, kind_map)
	tong_nhom = sum(v[2] for v in nhom.values())
	ra["kinds"] = [{"old_group": g, **loai[g], "items": v[0], "unlinked": v[1], "share": pct(v[2], tong_nhom)}
		for g, v in sorted(nhom.items(), key=lambda x: (-x[1][2], x[0]))]


# ─── Cài đặt ─────────────────────────────────────────────────────────────────
def _dat_moc(cutover) -> dict:
	moc = _ls.norm_cutover(cutover)
	if moc is None:
		raise _TuChoi("Mốc phải có dạng YYYY-MM (vd 2026-04).")
	cu = _vao_ghi()
	thang = {_ls.month_of(p) for (p,) in frappe.db.sql(
		f"SELECT period FROM `tab{_ls.FACT}` GROUP BY period" + _DOC_KHOA)}
	if moc not in thang:
		raise _TuChoi("Mốc phải là một tháng đã nạp số hệ thống cũ.")
	if moc < _ls.dau_dung(min(thang), _ls.parse_info(cu.get("ls_info"))):
		raise _TuChoi(MOC_SOM)
	moc_cu = cu.get("ls_cutover") or ""
	doi = moc != moc_cu
	if doi:
		frappe.db.set_single_value(DT, "ls_cutover", moc)
		_version([["ls_cutover", moc_cu, moc], *_bat_lan_dau(cu, moc)])
	_ghi_ai_dat(cu, "admin")  # cả khi giữ nguyên tháng: quản trị đã xác nhận mốc → nạp lại sẽ giữ
	if doi:
		_xoa_cache()
	return {"cutover": moc, "changed": doi, "cutover_by": "admin"}


def _bat(on) -> bool:
	"""1 / 0 / true / false (như sections._an) — giá trị khác → từ chối, KHÔNG đoán."""
	v = str(on).strip().lower()
	if v not in ("0", "1", "true", "false"):
		raise _TuChoi("Giá trị bật / tắt không hợp lệ (0 hoặc 1).")
	return v in ("1", "true")


def _bat_lan_dau(cu: dict, moc: str | None) -> list:
	"""Đang không có mốc (chưa nạp bao giờ, vừa xoá hết, hay file nạp lần trước không có mốc dùng được) mà nay có → bật
	luôn "Dùng trong báo cáo". Đang có mốc thì công tắc chỉ đổi khi quản trị bấm: nạp lại, đổi mốc đều giữ nguyên. `cu` =
	BC Settings đọc dưới khoá, trước khi ghi mốc `moc`. Trả phần Version của thay đổi ([] = không đổi gì)."""
	if not moc or _ls.norm_cutover(cu.get("ls_cutover")) or _ls.is_on(cu.get("ls_in_reports")):
		return []
	frappe.db.set_single_value(DT, "ls_in_reports", 1)
	return [["ls_in_reports", 0, 1]]


def _dung_duoc(cu: dict) -> bool:
	"""_ls.available() cho lệnh ghi: mốc lấy từ BC Settings vừa đọc dưới khoá, bảng số có ít nhất một dòng theo đọc
	KHOÁ (bản đã commit mới nhất, không phải ảnh chụp đầu request). _vao_ghi() đã kiểm đã migrate."""
	return bool(_ls.norm_cutover(cu.get("ls_cutover"))) and bool(frappe.db.sql(
		f"SELECT name FROM `tab{_ls.FACT}` LIMIT 1" + _DOC_KHOA))


def _dat_dung(on) -> dict:
	bat = _bat(on)
	cu = _vao_ghi()
	if bat and not _dung_duoc(cu):
		raise _TuChoi("Chưa có số hệ thống cũ dùng được (chưa nạp, hoặc chưa đặt mốc) — chưa bật được.")
	cu_bat, moi = (1 if _ls.is_on(cu.get("ls_in_reports")) else 0), (1 if bat else 0)
	doi = moi != cu_bat
	if doi:
		frappe.db.set_single_value(DT, "ls_in_reports", moi)
		_version([["ls_in_reports", cu_bat, moi]])
		_xoa_cache()
	return {"in_reports": bool(moi), "changed": doi}


def _dat_loai(old_group, kind) -> dict:
	loai = "" if kind is None else kind
	if not isinstance(loai, str) or loai not in (*_ls.KINDS, ""):
		raise _TuChoi("Loại hàng không hợp lệ (tet | traditional | other, hoặc để trống = trở về mặc định).")
	cu = _vao_ghi()
	text_cu = cu.get("ls_kind_map") or ""
	km = _ls.parse_kind_map(text_cu)
	# So y hệt bằng Python: DISTINCT / = của MariaDB gộp "Hàng Tết" với "hàng tết".
	nhom = {r[0] for r in frappe.db.sql(f"SELECT old_group FROM `tab{_ls.ITEMS}`" + _DOC_KHOA)}
	# Nhóm không còn trong số đã nạp: chỉ được GỠ ghi đè còn sót trong ls_kind_map ("" = trở về mặc định)
	if not isinstance(old_group, str) or (old_group not in nhom and not (loai == "" and old_group in km)):
		raise _TuChoi("Nhóm hàng cũ này không có trong số đã nạp.")
	truoc = km.get(old_group, "")
	if loai:
		km[old_group] = loai
	else:
		km.pop(old_group, None)
	doi = loai != truoc
	if doi:
		text = json.dumps(km, ensure_ascii=False, sort_keys=True) if km else ""
		frappe.db.set_single_value(DT, "ls_kind_map", text)
		_version([["ls_kind_map", text_cu, text]])
		_xoa_cache()
	d = _ls.default_kind(old_group)
	return {"old_group": old_group, "kind": loai or d, "default_kind": d, "overridden": bool(loai), "changed": doi}


def _xoa_cache() -> None:
	clear_cache()
	frappe.db.after_commit.add(clear_cache)


# ─── Khớp lại, xoá ───────────────────────────────────────────────────────────
def _khop_lai() -> dict:
	_vao_ghi()  # chờ lượt nạp đang chạy (nếu có)
	ra = {"customers": _khop_lai_khach(), "items": _khop_lai_hang()}
	_xoa_cache()
	return ra


def _khop_lai_khach() -> dict:
	rows = [(*x[:6], _ls.dich_that(x[4], x[6])) for x in frappe.db.sql(f"""SELECT k.name, k.customer_name, k.old_province,
			k.province, k.customer, k.manual, c.name
		FROM `tab{_ls.CUSTOMERS}` k LEFT JOIN `tabCustomer` c ON c.name = k.customer ORDER BY k.name""" + _DOC_KHOA)]
	moi = chot_khach([x[1] for x in rows], frappe.db.sql("SELECT name, customer_name FROM `tabCustomer`"),
		_con_hieu_luc((p, *x[4:7]) for p, x in enumerate(rows)))
	dem = {"total": len(rows), "linked": 0, "manual": 0, "changed": 0, "dangling": 0}
	luc, user = now(), frappe.session.user
	for p, (ten, ten_cu, tinh_cu, tinh, lk, tay, dich) in enumerate(rows):
		lk, tay = lk or None, 1 if tay else 0
		treo = lk is not None and dich is None
		dem["dangling"] += treo
		moi_lk, moi_tay = moi[p]
		moi_tinh = resolve(tinh_cu, None, ten_cu)
		if (moi_lk, moi_tay, moi_tinh) != (lk, tay, tinh):
			frappe.db.sql(f"""UPDATE `tab{_ls.CUSTOMERS}` SET customer = %s, manual = %s, province = %s, modified = %s,
				modified_by = %s WHERE name = %s""", (moi_lk, moi_tay, moi_tinh, luc, user, ten))
			dem["changed"] += 1
		dem["linked"] += moi_lk is not None
		dem["manual"] += moi_tay
	return dem


def _khop_lai_hang() -> dict:
	rows = [(*x[:5], _ls.dich_that(x[3], x[5])) for x in frappe.db.sql(f"""SELECT m.name, m.item_code, m.item_name,
			m.item, m.manual, i.name
		FROM `tab{_ls.ITEMS}` m LEFT JOIN `tabItem` i ON i.name = m.item ORDER BY m.name""" + _DOC_KHOA)]
	moi = chot_hang([(x[1], x[2]) for x in rows], frappe.db.sql("SELECT name, item_name FROM `tabItem`"),
		_con_hieu_luc((p, *x[3:6]) for p, x in enumerate(rows)))
	dem = {"total": len(rows), "linked": 0, "manual": 0, "changed": 0, "dangling": 0}
	luc, user = now(), frappe.session.user
	for p, (ten, _ma, _ten_hang, lk, tay, dich) in enumerate(rows):
		lk, tay = lk or None, 1 if tay else 0
		treo = lk is not None and dich is None
		dem["dangling"] += treo
		moi_lk, moi_tay = moi[p]
		if (moi_lk, moi_tay) != (lk, tay):
			frappe.db.sql(f"""UPDATE `tab{_ls.ITEMS}` SET item = %s, manual = %s, modified = %s, modified_by = %s
				WHERE name = %s""", (moi_lk, moi_tay, luc, user, ten))
			dem["changed"] += 1
		dem["linked"] += moi_lk is not None
		dem["manual"] += moi_tay
	return dem


def _xoa_het() -> dict:
	cu = _vao_ghi()
	ra = {"rows": _dem(_ls.FACT, khoa=True), "customers": _dem(_ls.CUSTOMERS, khoa=True),
		"items": _dem(_ls.ITEMS, khoa=True)}
	for bang in (_ls.FACT, _ls.CUSTOMERS, _ls.ITEMS):
		frappe.db.sql(f"DELETE FROM `tab{bang}`")
	doi = []
	moc_cu, km_cu = cu.get("ls_cutover") or "", cu.get("ls_kind_map") or ""
	bat_cu = 1 if _ls.is_on(cu.get("ls_in_reports")) else 0
	if moc_cu:
		doi.append(["ls_cutover", moc_cu, ""])
	if bat_cu:
		doi.append(["ls_in_reports", bat_cu, 0])
	if km_cu:
		doi.append(["ls_kind_map", km_cu, ""])
	for field, v in (("ls_cutover", ""), ("ls_in_reports", 0), ("ls_kind_map", ""), ("ls_info", "")):
		frappe.db.set_single_value(DT, field, v)
	if doi:
		_version(doi)
	_xoa_cache()
	return ra


# ─── Tiện ích ────────────────────────────────────────────────────────────────
def _dem(bang: str, khoa: bool = False) -> int:
	"""Số dòng của một bảng; khoa=True (trong lệnh ghi, sau _vao_ghi): đọc KHOÁ — bản đã commit mới nhất."""
	return frappe.db.sql(f"SELECT COUNT(*) FROM `tab{bang}`" + (_DOC_KHOA if khoa else ""))[0][0]


def _so(v):
	"""Số từ DB (Decimal của cột Currency / Float, None của SUM rỗng) → int khi tròn, không thì float."""
	if v is None:
		return 0
	if isinstance(v, Decimal):
		return int(v) if v == v.to_integral_value() else float(v)
	return v


def _theo_nam(so_thang: list, bat_dau: int) -> list:
	"""[(tháng, bán ra, trả về, hộp)] → bảng theo năm TC của bc (tháng bắt đầu bat_dau)."""
	nam = {}
	for t, s, r, q in so_thang:
		x = nam.setdefault(_ls.fy_of(t, bat_dau), [0, 0, 0])
		x[0] += s
		x[1] += r
		x[2] += q
	ra = []
	for fy in sorted(nam):
		s, r, q = nam[fy]
		dau, cuoi = _ls.fy_bounds(fy, bat_dau)
		ra.append({"fy": fy, "label": _ls.fy_name(fy, bat_dau), "start": str(dau), "end": str(cuoi), "sales": s,
			"returns": r, "net": s - r, "qty": q})
	return ra


def _sau_moc(so_thang: list, moc: str | None) -> dict | None:
	"""Đuôi SAU mốc (không vào báo cáo nào): {first, last, sales, returns, net}; không có mốc / không có đuôi → None."""
	return _phan_bo([x for x in so_thang if moc and x[0] > moc])


def _truoc_deu(so_thang: list, tu: str | None) -> dict | None:
	"""Số lẻ TRƯỚC tháng hệ thống cũ bắt đầu bán đều `tu` (không vào báo cáo nào), cùng dạng với _sau_moc; không có →
	None."""
	return _phan_bo([x for x in so_thang if tu and x[0] < tu])


def _phan_bo(phan: list) -> dict | None:
	"""Tổng của các tháng không dùng: {first, last, sales, returns, net}; [] → None."""
	if not phan:
		return None
	s, r = sum(x[1] for x in phan), sum(x[2] for x in phan)
	return {"first": phan[0][0], "last": phan[-1][0], "sales": s, "returns": r, "net": s - r}
