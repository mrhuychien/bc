# -*- coding: utf-8 -*-
"""bc.api.dt — Dòng tiền: còn bao nhiêu tiền, ở tài khoản nào; trong kỳ tiền vào từ đâu, ra cho việc gì; sổ thu chi của từng tài khoản.

Tiền = các tài khoản loại Cash, Bank trên sổ cái (đúng các tài khoản ở màn Phải trả & quỹ và ở app Kế toán) và tiền đang chuyển (113). Chuyển giữa các tài
khoản của công ty tính riêng, không phải tiền vào, tiền ra. Kỳ (tham số ky): xem _so_cai.period."""

from __future__ import annotations

import collections
import datetime

import frappe
from frappe import _
from frappe.utils import cstr, getdate, nowdate

from bc.api import _so_cai as sc
from bc.api import _tien, cn
from bc.api._common import _guard, iso, run_cached
from bc.api._so_cai import money

MAX_PARTIES = 200  # số khách, nhà cung cấp, tài khoản lớn nhất liệt kê ở trang của một khoản
MAX_TIMES = 50  # số lần thu chi mới nhất của mỗi khách, nhà cung cấp, tài khoản đó


@frappe.whitelist()
def get_overview(ky=None, so="prev", refresh=0):
	"""Dòng tiền của cả công ty trong kỳ, so với kỳ trước (so = prev) hay cùng kỳ năm trước (year).

	{meta: {today, first_day}, period, compare (_so_cai.compare),
	 totals: {opening, in, out, transfer: chênh của tiền chuyển nội bộ = uncounted_in − uncounted_out: nhận về từ, chuyển sang tài khoản tiền không tính ở đây
	 (xem untyped), moved: số tiền đã chuyển qua lại, gồm cả hai số ấy, closing = cash + bank + transit + term, invested: gửi có kỳ hạn, đầu tư ngắn hạn cuối
	 kỳ, không nằm trong closing, prev_in, prev_out | null, low: {date, balance} | null},
	 accounts: [{key, no, name, kind: cash tiền mặt | bank ngân hàng | transit đang chuyển | term gửi có kỳ hạn, opening, in, out, transfer, closing}],
	 hidden_accounts: số tài khoản không có số nào,
	 untyped: [{key, no, name, closing}] tài khoản số 111, 112 có số mà trên ERPNext chưa đặt loại Cash, Bank nên không nằm trong các số ở đây,
	 in_groups, out_groups: [{key, label, amount, prev | null}], buckets: {unit: day | week | month, rows: [{from, to, in, out, closing}]} từ first_day}.
	opening + in − out + transfer = closing, ở từng tài khoản và ở totals."""
	_guard("dong-tien")
	comp, today = cn.company(), getdate(nowdate())
	per, so = sc.period(ky, today), "year" if so == "year" else "prev"
	sc.forget(refresh)
	accs = sc.accounts(comp)
	khoa = {"comp": comp, "ky": per.key, "so": so, "today": str(today), "chart": sc.chart(accs)}
	return run_cached("dt.get_overview", khoa, lambda: _overview(comp, accs, per, so, today))


def _overview(comp: str, accs, per, so: str, today) -> dict:
	dau, cash = sc.first_day(comp), sc.cash_accounts(accs)
	ten, ss = [a.name for a in cash], sc.compare(per, so, dau)
	nay = _tien.vouchers(comp, accs, ten, per.start, per.to)
	truoc = _tien.vouchers(comp, accs, ten, ss["from"], ss["to"]) if ss["has_data"] else []
	mv, tk = sc.movements(comp, accs, ten, per.start, per.to), {}
	for a in cash:
		x = mv.get(a.name, (0.0, 0.0, 0.0))
		tk[a.name] = {**sc.public(a), "kind": _kind(a), "opening": x[0], "in": 0.0, "out": 0.0, "transfer": 0.0, "closing": x[0] + x[1] - x[2]}
	# ngay: {ngày: [vào, ra, chênh chuyển nội bộ]}; ngoai: [nhận về từ, chuyển sang tài khoản tiền không tính ở đây]
	ngay, moved, ngoai = collections.defaultdict(lambda: [0.0, 0.0, 0.0]), 0.0, [0.0, 0.0]
	for v in nay:
		x = sum(f[-1] if f[1] else -f[-1] for f in v.flows if f[2] == "transfer")
		ngoai = [ngoai[0] + max(0.0, x), ngoai[1] + max(0.0, -x)]
		for name, coming, k, *_x, tien in v.flows:
			cot, x = ("transfer", tien if coming else -tien) if k == "transfer" else ("in" if coming else "out", tien)
			tk[name][cot] += x
			ngay[v.date][("in", "out", "transfer").index(cot)] += x
			moved += max(0.0, -x)
	nhom = [[_sum(ds, coming) for coming in (True, False)] for ds in (nay, truoc)]
	t = {k: sum(x[k] for x in tk.values()) for k in ("opening", "in", "out", "transfer", "closing")}
	co = [x for x in tk.values() if any(abs(x[k]) > 0.5 for k in ("opening", "in", "out", "transfer", "closing"))]
	gui = sc.movements(comp, accs, sc.names(accs, lambda a: a.dong[0] == "invest" and a.name not in tk), per.start, per.to)
	tu = max(per.start, dau) if dau and dau <= per.to else per.start   # trước ngày đầu có sổ thì không có gì để kể
	return {
		"meta": {"today": iso(today), "first_day": iso(dau)}, "period": sc.period_out(per), "compare": {**ss, "from": iso(ss["from"]), "to": iso(ss["to"])},
		"totals": {**{k: money(v) for k, v in t.items()}, "moved": money(moved + ngoai[0]), "uncounted_in": money(ngoai[0]), "uncounted_out": money(ngoai[1]),
			"invested": money(sum(dau + no - co for dau, no, co in gui.values())),
			**{k: money(sum(x["closing"] for x in tk.values() if x["kind"] == k)) for k in ("cash", "bank", "transit", "term")},
			"prev_in": money(sum(nhom[1][0].values())) if ss["has_data"] else None,
			"prev_out": money(sum(nhom[1][1].values())) if ss["has_data"] else None, "low": _low(tu, ngay, t["opening"])},
		"accounts": [{**x, **{k: money(x[k]) for k in ("opening", "in", "out", "transfer", "closing")}}
			for x in sorted(co, key=lambda x: (-x["closing"], x["no"], x["name"]))],
		"hidden_accounts": len(tk) - len(co), "untyped": _untyped(comp, accs, per),
		"in_groups": _tien.groups(nhom[0][0], nhom[1][0] if ss["has_data"] else None, _tien.FLOW_IN),
		"out_groups": _tien.groups(nhom[0][1], nhom[1][1] if ss["has_data"] else None, _tien.FLOW_OUT),
		"buckets": _buckets(tu, per.to, ngay, t["opening"]),
	}


def _kind(a) -> str:
	return "transit" if a.dong[2] == "transfer" else "term" if a.dong[0] == "invest" else "cash" if a.account_type == "Cash" else "bank"


def _untyped(comp: str, accs, per) -> list:
	ten = sc.names(accs, lambda a: a.dong[0] == "cash" and not a.dong[2] and a.account_type not in ("Cash", "Bank"))
	ds = [(accs[tk], *x) for tk, x in sc.movements(comp, accs, ten, per.start, per.to).items() if max(map(abs, x)) > 0.5]
	return [{**sc.public(a), "closing": money(dau + no - co)} for a, dau, no, co in sorted(ds, key=lambda x: (x[0].so, x[0].ten))]


def _sum(ds: list, coming: bool) -> dict:
	"""{khoản: số tiền}, không kể chuyển nội bộ."""
	out = collections.defaultdict(float)
	for v in ds:
		for _tk, c, k, *_x, tien in v.flows:
			if c == coming and k != "transfer":
				out[k] += tien
	return out


def _low(tu, ngay: dict, du: float) -> dict | None:
	"""Cuối ngày nào từ ngày tu còn ít tiền nhất; mấy ngày đầu chưa thu chi gì thì còn nguyên số đầu kỳ. Cả kỳ không thu chi gì: None."""
	thap = (tu, du) if ngay and min(ngay) > tu else None
	for d in sorted(ngay):
		du += ngay[d][0] - ngay[d][1] + ngay[d][2]
		if thap is None or du < thap[1] - 0.5:
			thap = (d, du)
	return {"date": iso(thap[0]), "balance": money(thap[1])} if thap else None


def _buckets(tu, to, ngay: dict, du: float) -> dict:
	"""Vào, ra và số dư cuối của từng ngày (từ tu đến to không quá 31 ngày), từng tuần từ thứ Hai (không quá 92 ngày), từng tháng."""
	n, mot, rows = (to - tu).days + 1, datetime.timedelta(days=1), []
	don = "day" if n <= 31 else "week" if n <= 92 else "month"
	while tu <= to:
		den = min(to, tu if don == "day" else tu + (6 - tu.weekday()) * mot if don == "week" else sc.month_end(tu.year, tu.month))
		x = [sum(v[i] for d, v in ngay.items() if tu <= d <= den) for i in range(3)]
		du += x[0] - x[1] + x[2]
		rows.append({"from": iso(tu), "to": iso(den), "in": money(x[0]), "out": money(x[1]), "closing": money(du)})
		tu = den + mot
	return {"unit": don, "rows": rows}


@frappe.whitelist()
def get_group(k="", chieu="", ky=None, tk=None, refresh=0):
	"""Một khoản tiền vào (chieu = in) hay tiền ra (out) trong kỳ gồm những gì: gộp theo khách, theo nhà cung cấp, còn lại theo tài khoản đối ứng. tk: chỉ
	phần đi qua tài khoản tiền này.

	{meta, period, group: {key, label, dir}, account: null | {key, no, name}, total, rows: [{customer_id, customer | supplier_id, supplier | no, name, sale:
	true nếu là tài khoản doanh thu: bán hàng thu tiền ngay, không ghi tên khách | staff: true, amount,
	  times: [{date, amount, kind, voucher, accounts: [tên tài khoản tiền]}] mới nhất trước, more: số lần cũ hơn không liệt kê}] lớn trước, more: null |
	  {count, amount}}.
	Dòng staff gộp mọi chứng từ có dòng của nhân viên, times của nó là tổng từng ngày: chỉ có date, amount. Không nhớ tạm: bấm vào là đọc sổ cái mới nhất."""
	_guard("dong-tien")
	comp, today, coming = cn.company(), getdate(nowdate()), chieu == "in"
	per, ten = sc.period(ky, today), (_tien.FLOW_IN if coming else _tien.FLOW_OUT).get(cstr(k))
	if not ten or k == "transfer" or chieu not in ("in", "out"):
		frappe.throw(_("Không tìm thấy khoản này."))
	sc.forget(refresh)
	accs = sc.accounts(comp)
	cash = [a.name for a in sc.cash_accounts(accs)]
	mot = _cash_account(accs, tk, cash) if tk else None
	nhom, kin = {}, collections.defaultdict(float)
	for v in _tien.vouchers(comp, accs, cash, per.start, per.to, mot and [mot.name]):
		for name, c, khoan, a, ben, ai, tien in v.flows:
			if c != coming or khoan != k or (mot and name != mot.name):
				continue
			if v.private:
				kin[v.date] += tien
				continue
			khoa = (ben, ai) if ai and ben in ("Customer", "Supplier") else ("", a.name if a else "")
			lan = nhom.setdefault(khoa, {}).setdefault((v.type, v.voucher, v.date), [v, 0.0, {}])  # [chứng từ, số tiền, các tài khoản tiền]
			lan[1] += tien
			lan[2][name] = accs[name].ten
	names = sc.party_names(nhom)
	ds = sorted(((sum(x[1] for x in lan.values()), khoa, list(lan.values())) for khoa, lan in nhom.items()), key=lambda x: (-x[0], x[1]))
	hien = [(tong, khoa, len(lan), lan[:-MAX_TIMES - 1:-1]) for tong, khoa, lan in ds[:MAX_PARTIES]]
	tra = sc.returns([(v.type, v.voucher) for *_x, lan in hien for v, _tien_, _tk in lan])
	rows = [{**_who(khoa, names, accs), "amount": money(tong), "times": [_time(*lan, tra, accs) for lan in moi], "more": n - len(moi)}
		for tong, khoa, n, moi in hien]
	if kin:
		rows.append({"staff": True, "amount": money(sum(kin.values())),
			"times": [{"date": iso(d), "amount": money(kin[d])} for d in sorted(kin, reverse=True)], "more": 0})
		rows.sort(key=lambda r: -r["amount"])
	return {"meta": {"today": iso(today), "first_day": iso(sc.first_day(comp))}, "period": sc.period_out(per),
		"group": {"key": k, "label": ten, "dir": chieu},
		"account": sc.public(mot) if mot else None, "total": money(sum(x[0] for x in ds) + sum(kin.values())), "rows": rows,
		"more": {"count": len(ds) - MAX_PARTIES, "amount": money(sum(x[0] for x in ds[MAX_PARTIES:]))} if len(ds) > MAX_PARTIES else None}


def _cash_account(accs, tk, cash: list):
	a = sc.find(accs, tk)
	if a.name not in cash:
		frappe.throw(_("Đây không phải tài khoản tiền."))
	return a


def _who(khoa: tuple, names: dict, accs) -> dict:
	ben, ma = khoa
	if ben:
		return {f"{ben.lower()}_id": ma, ben.lower(): names.get(khoa, ma)}
	if not ma:
		return {"no": "", "name": _("Không rõ tài khoản đối ứng")}
	return {"no": accs[ma].so, "name": accs[ma].ten, **({"sale": True} if accs[ma].dong[0] == "revenue" else {})}


def _time(v, tien: float, tk: dict, tra: set, accs) -> dict:
	dong = [(accs[x], "", "", chenh) for x, chenh in v.cash.items()]
	return {"date": iso(v.date), "amount": money(tien), "kind": sc.kind(v.type, (v.type, v.voucher) in tra, dong), "voucher": v.voucher,
		"accounts": list(tk.values())}


@frappe.whitelist()
def get_account(tk="", ky=None, xep=None, chieu=None, refresh=0):
	"""Sổ thu chi của một tài khoản tiền trong kỳ; tk: khoá của tài khoản (accounts[].key), xep = big: số lớn trước, chieu = in | out | transfer: chỉ tiền vào,
	tiền ra, chuyển giữa các tài khoản của mình; cộng inc, dec của rows lại đúng bằng in, out hay transfer_in, transfer_out.

	{meta, period, account: {key, no, name, kind: cash, side: debit}, sort: new | big, only: "" | chieu, opening, in, out, transfer_in, transfer_out, closing,
	 in_groups, out_groups: [{key, label, amount}],
	 rows: [{date, inc: vào, dec: ra, balance: số dư sau dòng đó, None khi xep = big, transfer: true nếu là chuyển giữa các tài khoản của mình, và kind, voucher, counter,
	   customer | supplier | customers | suppliers của _so_cai.fill_rows} | {date, inc, dec, balance, staff: true}] nhiều nhất _so_cai.MAX_ROWS dòng,
	 cut: còn dòng không hiện?}.
	Không nhớ tạm, như sổ công nợ của một khách (bc.api.cn_ct)."""
	_guard("dong-tien")
	comp, today = cn.company(), getdate(nowdate())
	per, accs = sc.period(ky, today), sc.accounts(comp)
	a = _cash_account(accs, tk, [x.name for x in sc.cash_accounts(accs)])
	sc.forget(refresh)
	return cash_page(comp, accs, a, per, today, xep, chieu)


def cash_page(comp: str, accs, a, per, today, xep, chieu) -> dict:
	lon, only = xep == "big", chieu if chieu in ("in", "out", "transfer") else ""
	return {"meta": {"today": iso(today), "first_day": iso(sc.first_day(comp))}, "period": sc.period_out(per),
		"account": {**sc.public(a), "kind": "cash", "side": "debit"},
		"sort": "big" if lon else "new", "only": only, **_tien.account_page(comp, accs, a, per, lon, only)}
