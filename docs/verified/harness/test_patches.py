"""Patch của bc (bc/patches.txt) — MariaDB, bảng thật v16.

1. Tĩnh: patches.txt đọc được đúng như Frappe v16 đọc (configparser, delimiters "\\n", chỉ hai mục pre / post
   model sync); mọi dòng phân giải thành module có execute(); patch Tết 2030 nằm ở [post_model_sync] (chạy khi bảng
   BC Tet Date đã đồng bộ) và đích của nó = install.SEED_TET_DATES[2030].
2. v0_3.tet_2030: chỉ đổi dòng 2030 còn mang đúng ngày seed cũ (03/02) sang 02/02; năm khác, dòng quản trị đã tự sửa,
   dòng của bảng con / doc khác không đụng; không thêm dòng; chạy lại không đổi gì; bỏ cache doc BC Settings và mọi
   cache bc:* (cache khác giữ nguyên).
(Bảng SEED_TET_DATES đúng âm lịch Việt Nam từng năm: lunar_check.mjs.)
"""
import configparser
import datetime
import importlib
import os

from seed import Check, bc_settings, insert, reset
from paths import BC_ROOT

import frappe  # noqa: E402  (fake)

TET = "BC Tet Date"


def rows():
	"""Mọi dòng BC Tet Date (kể cả dòng mồi) — so nguyên bảng trước / sau patch."""
	return [(r[0], r[1], r[2], int(r[3]), str(r[4])) for r in frappe.db.sql(
		f"SELECT parent, parenttype, parentfield, `year`, tet_date FROM `tab{TET}` ORDER BY parent, parentfield, `year`, name")]


def tet_settings():
	return {int(r[0]): str(r[1]) for r in frappe.db.sql(f"""SELECT `year`, tet_date FROM `tab{TET}`
		WHERE parent = 'BC Settings' AND parenttype = 'BC Settings' AND parentfield = 'tet_dates'""")}


def them(year, date, parent="BC Settings", parenttype="BC Settings", parentfield="tet_dates"):
	insert(TET, parent=parent, parenttype=parenttype, parentfield=parentfield, idx=year - 2020, year=year, tet_date=date)


if __name__ == "__main__":
	c = Check()

	print("1. patches.txt")
	path = os.path.join(BC_ROOT, "bc", "patches.txt")
	p = configparser.ConfigParser(allow_no_value=True, delimiters="\n")  # y hệt frappe.modules.patch_handler
	p.optionxform = str
	p.read(path, encoding="utf-8")
	c("chỉ có hai mục pre_model_sync / post_model_sync", set(p.sections()) == {"pre_model_sync", "post_model_sync"}, p.sections())
	tat_ca = [x for s in p.sections() for x in p[s]]
	loi = []
	for dotted in tat_ca:
		try:
			if not callable(getattr(importlib.import_module(dotted), "execute", None)):
				loi.append((dotted, "không có execute()"))
		except Exception as e:  # noqa: BLE001
			loi.append((dotted, f"{type(e).__name__}: {e}"))
	c(f"mọi patch ({len(tat_ca)}) import được và có execute()", tat_ca and not loi, loi)
	c("tet_2030 ở [post_model_sync], đúng một lần", list(p["post_model_sync"]).count("bc.patches.v0_3.tet_2030") == 1
		and tat_ca.count("bc.patches.v0_3.tet_2030") == 1, tat_ca)
	from bc import install
	from bc.patches.v0_3 import tet_2030
	c("đích của patch = install.SEED_TET_DATES[2030]; giá trị cũ là 03/02/2030",
		datetime.date(2030, *install.SEED_TET_DATES[2030]) == datetime.date.fromisoformat(tet_2030.MOI)
		and tet_2030.CU == "2030-02-03" and tet_2030.MOI != tet_2030.CU, (install.SEED_TET_DATES[2030], tet_2030.MOI))

	print("\n2. Site cài từ bản seed cũ: dòng 2030 = 03/02")
	reset(); bc_settings()  # 2025, 2026, 2027
	them(2028, "2028-01-26"); them(2029, "2029-02-13"); them(2030, "2030-02-03")
	them(2030, "2030-02-03", parentfield="khac")                                  # mồi: bảng con khác của BC Settings
	them(2030, "2030-02-03", parent="Doc khác", parenttype="Doc khác")            # mồi: doc khác
	truoc = rows()
	frappe.cache().set_value("bc:kd.get_summary:x", {"rows": []}); frappe.cache().set_value("khac:y", 1)
	frappe.DOC_CACHE_CLEARED.clear()
	tet_2030.execute()
	sau = rows()
	kv = [r for r in sau if r not in truoc]
	c("đổi đúng MỘT dòng: BC Settings › tet_dates, 2030 → 2030-02-02",
		kv == [("BC Settings", "BC Settings", "tet_dates", 2030, "2030-02-02")], kv)
	c("không thêm / bớt dòng; năm khác và hai dòng mồi giữ nguyên",
		len(sau) == len(truoc) and [r for r in truoc if r not in sau] == [("BC Settings", "BC Settings", "tet_dates", 2030, "2030-02-03")],
		(truoc, sau))
	c("bảng ngày Tết của BC Settings sau patch", tet_settings() == {2025: "2025-01-29", 2026: "2026-02-17", 2027: "2027-02-06",
		2028: "2028-01-26", 2029: "2029-02-13", 2030: "2030-02-02"}, tet_settings())
	c("bỏ cache doc BC Settings", ("BC Settings", "BC Settings") in frappe.DOC_CACHE_CLEARED, frappe.DOC_CACHE_CLEARED)
	c("bỏ mọi cache bc:*, cache khác giữ nguyên", sorted(frappe.cache().store) == ["khac:y"], sorted(frappe.cache().store))
	lan2 = rows()
	tet_2030.execute()
	c("chạy lại: không đổi gì", rows() == lan2)

	print("\n3. Quản trị đã tự sửa dòng 2030 / không có dòng 2030")
	reset(); bc_settings()
	them(2030, "2030-02-04")
	truoc = rows()
	tet_2030.execute()
	c("ngày quản trị đặt (khác 03/02) giữ nguyên", rows() == truoc and tet_settings()[2030] == "2030-02-04", rows())
	reset(); bc_settings()
	truoc = rows()
	tet_2030.execute()
	c("không có dòng 2030 → patch không thêm (after_migrate tự thêm năm còn thiếu theo SEED_TET_DATES)",
		rows() == truoc and 2030 not in tet_settings(), rows())
	c.done()
