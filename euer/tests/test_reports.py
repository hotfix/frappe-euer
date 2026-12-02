"""Reports EÜR, EÜR Buchungen and USt-Jahreserklärung. Postings in 2041/2042."""

import frappe
from frappe.tests import IntegrationTestCase

from euer.defaults import ensure_default_tax_accounts
from euer.euer.report.euer.euer import execute as euer_report
from euer.euer.report.euer_bookings.euer_bookings import execute as bookings_report
from euer.euer.report.vat_annual_return.vat_annual_return import execute as vat_report
from euer.tests.test_engine import (
	acc,
	bank,
	cost_center,
	discount_account,
	invoice,
	journal,
	payment,
	setup_masters,
)
from euer.tests.test_mapping import COMPANY, make_company


def filters(y, **extra):
	return {"company": COMPANY, "from_date": f"{y}-01-01", "to_date": f"{y}-12-31", **extra}


def tax7(sales=True):
	return [
		{
			"charge_type": "On Net Total",
			"account_head": acc("1771" if sales else "1571"),
			"rate": 7,
			"description": "USt 7",
			"cost_center": cost_center(COMPANY),
		}
	]


class TestReports(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_company()
		setup_masters()
		bank()
		discount_account()
		ensure_default_tax_accounts(COMPANY, force=True)
		si19 = invoice("Sales Invoice", 100, "2041-01-10")
		si7 = invoice("Sales Invoice", 50, "2041-01-11", taxes=tax7())
		pi = invoice("Purchase Invoice", 200, "2041-01-12")
		payment("Customer", "2041-02-01", 119, [(si19, 119)])
		payment("Customer", "2041-02-02", 53.5, [(si7, 53.5)])
		payment("Supplier", "2041-02-03", 238, [(pi, 238)])
		payment("Supplier", "2041-03-01", 30, [])  # advance without invoice -> note
		journal(
			"2041-04-10",
			[
				{"account": acc("1780"), "debit_in_account_currency": 10},
				{"account": bank(), "credit_in_account_currency": 10},
			],
		)
		invoice("Sales Invoice", 100, "2042-05-01")  # unpaid: Soll only

	def test_settings_defaults(self):
		kinds = {
			r.account: r.kind for r in frappe.get_single("EUER Settings").tax_accounts if r.company == COMPANY
		}
		self.assertEqual(kinds[acc("1776")], "USt 19")
		self.assertEqual(kinds[acc("1576")], "Vorsteuer 19")
		self.assertEqual(kinds[acc("1780")], "USt-Vorauszahlung")
		self.assertEqual(ensure_default_tax_accounts(COMPANY), 0)  # once per company

	def test_euer_rows_sums_and_notes(self):
		columns, rows, message, _, summary, _ = euer_report(filters(2041))
		self.assertEqual([c["fieldname"] for c in columns][:4], ["line_no", "label", "kennziffer", "amount"])
		values = {r["line_no"]: r["amount"] for r in rows if r.get("line_no")}
		self.assertEqual(values["15"], 150)
		self.assertEqual(values["17"], 22.5)
		self.assertEqual(values["27"], 200)
		self.assertEqual(values["57"], 38)
		self.assertEqual(values["58"], 10)
		self.assertEqual(values["23"], 172.5)
		self.assertEqual(values["75"], 248)
		self.assertEqual(values["77"], -248)  # shown as "abzüglich"
		self.assertEqual(values["97"], -75.5)
		sums = [r for r in rows if r.get("line_no") in ("23", "75", "76", "77", "97")]
		self.assertTrue(all(r["bold"] for r in sums))
		headers = [r for r in rows if r.get("is_header")]
		self.assertIn("Betriebseinnahmen", [h["label"] for h in headers])
		self.assertTrue(all(r.get("amount") is None for r in headers))
		self.assertIn("Ausgang", message)
		self.assertRegex(message, r"30[.,]00")
		self.assertNotIn("-30", message)
		self.assertEqual(summary[-1]["value"], 1)

	def test_only_values_filter(self):
		_, short, *_ = euer_report(filters(2041, only_values=1))
		_, full, *_ = euer_report(filters(2041, only_values=0))
		short_nos = {r["line_no"] for r in short if r.get("line_no")}
		full_nos = {r["line_no"] for r in full if r.get("line_no")}
		self.assertNotIn("12", short_nos)
		self.assertIn("12", full_nos)
		self.assertTrue({"23", "75", "76", "77", "97"} <= short_nos)
		self.assertGreater(len(full), len(short))
		# empty sections: no header in the short view
		short_headers = {r["label"] for r in short if r.get("is_header")}
		self.assertNotIn("Raumkosten", short_headers)
		self.assertNotIn("Kfz", short_headers)  # only its sum line 75 is shown
		self.assertIn("Ermittlung des Gewinns", short_headers)
		self.assertIn("Raumkosten", {r["label"] for r in full if r.get("is_header")})
		# empty year: only sum lines and their section headers
		_, empty, message, *_ = euer_report(filters(2049, only_values=1))
		self.assertTrue(all(r.get("bold") for r in empty))
		self.assertNotIn("euer-warnings", message)

	def test_only_values_can_be_switched_off(self):
		"""The desk drops an unchecked filter: a missing key (or 0) means all lines."""
		count = lambda f: len(euer_report(f)[1])  # noqa: E731
		short = count(filters(2041, only_values=1))
		self.assertEqual(count(filters(2041, only_values="1")), short)
		self.assertEqual(count(filters(2041, only_values=True)), short)
		full = count(filters(2041))
		self.assertGreater(full, short)
		self.assertEqual(count(filters(2041, only_values=0)), full)
		self.assertEqual(count(filters(2041, only_values="0")), full)

	def test_message_intro_and_links(self):
		_, _, message, *_ = euer_report(filters(2041))
		self.assertIn("euer-intro", message)
		self.assertIn('href="/desk/payment-entry/', message)

	def test_bookings_drill_down(self):
		line15 = frappe.db.get_value("EUER Line", {"line_no": "15"}, "name")
		_, rows, *_ = bookings_report(filters(2041, euer_line=line15))
		self.assertEqual(sum(r["amount"] for r in rows), 150)
		self.assertEqual({r["against_doctype"] for r in rows}, {"Sales Invoice"})
		self.assertTrue(all(r["voucher_type"] == "Payment Entry" for r in rows))
		_, all_rows, message, _, summary, _ = bookings_report(filters(2041))
		self.assertGreater(len(all_rows), len(rows))
		self.assertIn("Ausgang", message)
		# the total of all lines adds income, expenses and VAT: only shown for one line
		self.assertEqual(summary[0]["datatype"], "Data")
		self.assertEqual(summary[1]["value"], len(all_rows))
		_, rows, _, _, summary, _ = bookings_report(filters(2041, euer_line=line15))
		self.assertEqual(summary[0]["value"], 150)

	def test_vat_ist(self):
		_, rows, message, _, summary, _ = vat_report(filters(2041, basis="Ist"))
		kz = by_kz(rows)
		self.assertEqual(kz["177"], (100, 19))
		self.assertEqual(kz["275"], (50, 3.5))
		self.assertEqual(kz["320"][1], 38)
		self.assertEqual(kz["816"][1], -15.5)
		self.assertEqual(kz["820"][1], -15.5)  # 1780 payments are not deducted
		self.assertEqual(kz["133"], (None, None))
		self.assertIn("2 eintragen", next(r["label"] for r in rows if r["kennzahl"] == "133"))
		info = {r["label"]: r["tax"] for r in rows}
		self.assertEqual(
			info["Im Zeitraum gebuchte USt-Vorauszahlungen (zum Abgleich mit dem Vorauszahlungssoll)"], 10
		)
		self.assertEqual(summary[0]["value"], -15.5)
		self.assertIn("USt 2 A", message)
		self.assertNotIn("81", kz)
		self.assertNotIn("66", kz)
		# 2042: the invoice is unpaid
		self.assertEqual(by_kz(vat_report(filters(2042, basis="Ist"))[1])["177"], (0, 0))

	def test_prepayment_soll(self):
		_, rows, *_ = vat_report(filters(2041, basis="Ist", prepayment_soll=20))
		self.assertEqual(by_kz(rows)["820"][1], -35.5)
		self.assertEqual(next(r["tax"] for r in rows if r["label"] == "abzüglich Vorauszahlungssoll"), -20)

	def test_vat_soll(self):
		_, rows, message, *_ = vat_report(filters(2042, basis="Soll"))
		self.assertEqual(by_kz(rows)["177"], (100, 19))
		self.assertIn("1 eintragen", next(r["label"] for r in rows if r["kennzahl"] == "133"))
		self.assertIn("Soll", message)
		kz = by_kz(vat_report(filters(2041, basis="Soll"))[1])
		self.assertEqual((kz["275"], kz["320"][1]), ((50, 3.5), 38))


def tax_account(number, name):
	"""A tax account of the test company (created next to 1576 / 1776 when the chart lacks it)."""
	if not acc(number):
		sibling = acc("1576" if number.startswith("15") else "1776")
		frappe.get_doc(
			{
				"doctype": "Account",
				"company": COMPANY,
				"account_name": name,
				"account_number": number,
				"parent_account": frappe.db.get_value("Account", sibling, "parent_account"),
				"account_type": "Tax",
			}
		).insert(ignore_permissions=True)
	return acc(number)


def income_account(number, name):
	if not acc(number):
		frappe.get_doc(
			{
				"doctype": "Account",
				"company": COMPANY,
				"account_name": name,
				"account_number": number,
				"parent_account": frappe.db.get_value("Account", acc("8400"), "parent_account"),
				"root_type": "Income",
				"report_type": "Profit and Loss",
			}
		).insert(ignore_permissions=True)
	return acc(number)


def ptax(number, rate=None, amount=None, deduct=False):
	return {
		"charge_type": "Actual" if amount is not None else "On Net Total",
		"account_head": acc(number),
		"rate": rate or 0,
		"tax_amount": amount or 0,
		"description": number,
		"cost_center": cost_center(COMPANY),
		"category": "Total",
		"add_deduct_tax": "Deduct" if deduct else "Add",
	}


def item(net, account, code="EUER Test Item"):
	if not frappe.db.exists("Item", code):
		doc = frappe.copy_doc(frappe.get_doc("Item", "EUER Test Item"))
		doc.item_code = doc.item_name = code
		doc.insert(ignore_permissions=True)
	return {
		"item_code": code,
		"qty": 1,
		"rate": net,
		"income_account" if account.startswith("8") else "expense_account": acc(account),
		"cost_center": cost_center(COMPANY),
	}


def by_kz(rows):
	return {r["kennzahl"]: (r["base"], r["tax"]) for r in rows if r["kennzahl"]}


class TestVatReturn(IntegrationTestCase):
	"""Annual return figures (USt 2 A Kennzahlen). Postings in 2043, 2045, 2046."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_company()
		setup_masters()
		bank()
		for number, name in (
			("1774", "USt innergem. Erwerb 19"),
			("1574", "Vorsteuer innergem. Erwerb 19"),
			("1787", "USt 13b"),
			("1577", "Vorsteuer 13b"),
			("1588", "Einfuhrumsatzsteuer"),
		):
			tax_account(number, name)
		ensure_default_tax_accounts(COMPANY, force=True)
		tax_account("1579", "Sonstige Steuer")  # created after the defaults: no kind
		igl = income_account("8125", "Steuerfreie igL")
		income_account("8120", "Steuerfreie Umsätze sonstige")
		settings = frappe.get_single("EUER Settings")
		settings.append("income_classes", {"account": igl, "kind": "steuerfreie innergem. Lieferung"})
		settings.save(ignore_permissions=True)

		pi = "Purchase Invoice"
		invoice(pi, 1000, "2043-02-01", taxes=[ptax("1774", 19, deduct=True), ptax("1574", 19)])
		invoice(pi, 200, "2043-03-01", taxes=[ptax("1787", 19, deduct=True), ptax("1577", 19)])
		# mixed: German Vorsteuer on 300 plus EU acquisition tax of 19 (base 100)
		invoice(
			pi,
			300,
			"2043-04-01",
			taxes=[ptax("1576", 19), ptax("1774", amount=19, deduct=True), ptax("1574", amount=19)],
		)
		for date, number, amount in (("2043-05-01", "1588", 50), ("2043-05-02", "1579", 5)):
			journal(
				date,
				[
					{"account": acc(number), "debit_in_account_currency": amount},
					{"account": bank(), "credit_in_account_currency": amount},
				],
			)
		si = invoice(
			"Sales Invoice",
			100,
			"2043-06-01",
			items=[item(100, "8400"), item(50, "8125", "EUER Test Item 2")],
			taxes=[
				{
					"charge_type": "Actual",
					"account_head": acc("1776"),
					"tax_amount": 19,
					"description": "USt",
					"cost_center": cost_center(COMPANY),
				}
			],
		)
		payment("Customer", "2043-06-10", 169, [(si, 169)])
		free = invoice("Sales Invoice", 30, "2043-07-01", items=[item(30, "8120")], taxes=[])
		payment("Customer", "2043-07-10", 30, [(free, 30)])

		# December 2045 invoices paid in January 2046
		pi_dec = invoice(pi, 100, "2045-12-15")
		si_dec = invoice("Sales Invoice", 100, "2045-12-16")
		payment("Supplier", "2046-01-10", 119, [(pi_dec, 119)])
		payment("Customer", "2046-01-11", 119, [(si_dec, 119)])

	def run_vat(self, y, **extra):
		return vat_report(filters(y, basis="Ist", **extra))

	def test_eu_acquisition_13b_eust_and_mixed_purchase(self):
		_, rows, message, *_ = self.run_vat(2043)
		kz = by_kz(rows)
		self.assertEqual(kz["781"], (1100, 209))  # 1000 + 100 of the mixed PI (not its 300)
		self.assertEqual(kz["761"][1], 209)
		self.assertEqual(kz["846/847"], (200, 38))
		self.assertEqual(kz["467"][1], 38)
		self.assertEqual(kz["762"][1], 50)
		self.assertEqual(kz["320"], (None, 57))  # mixed PI: 19 % of 300; Kz 320 has no base
		self.assertIn("1579", message)  # tax account with bookings but without kind

	def test_mixed_sale_and_unclassified_income(self):
		_, rows, message, _, summary, _ = self.run_vat(2043)
		kz = by_kz(rows)
		self.assertEqual(kz["177"], (100, 19))
		self.assertEqual(kz["741"][0], 50)
		labels = {r["label"]: r["base"] for r in rows}
		self.assertEqual(labels["Nicht zugeordnete Erlöse ohne Umsatzsteuer (siehe Hinweise)"], 30)
		self.assertIn("8120", message)
		self.assertEqual(summary[1]["value"], 2)  # 8120 and 1579
		# output 19 + 209 + 38 = 266; input 57 + 209 + 38 + 50 = 354
		self.assertEqual(kz["816"][1], -88)

	def test_december_invoice_paid_in_january(self):
		dec = by_kz(self.run_vat(2045)[1])
		jan = by_kz(self.run_vat(2046)[1])
		self.assertEqual(dec["177"], (0, 0))  # own sale: at payment
		self.assertEqual(jan["177"], (100, 19))
		self.assertEqual(dec["320"][1], 19)  # Vorsteuer: at invoice date
		self.assertEqual(jan["320"][1], 0)
		soll = by_kz(vat_report(filters(2045, basis="Soll"))[1])
		self.assertEqual((soll["177"], soll["320"][1]), ((100, 19), 19))


class TestReportCompanyPermission(IntegrationTestCase):
	def test_company_without_permission_is_rejected(self):
		from euer.report_utils import resolve_period

		email = "euer-perm-test@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Euer Perm",
					"send_welcome_email": 0,
					"roles": [{"role": "Accounts User"}],
				}
			).insert(ignore_permissions=True)
		other = "EUER Perm Other GmbH"
		if not frappe.db.exists("Company", other):
			frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": other,
					"abbr": "EPO",
					"default_currency": "EUR",
					"country": "Germany",
				}
			).insert(ignore_permissions=True)
		make_company()
		if not frappe.db.exists("User Permission", {"user": email, "allow": "Company", "for_value": COMPANY}):
			frappe.get_doc(
				{"doctype": "User Permission", "user": email, "allow": "Company", "for_value": COMPANY}
			).insert(ignore_permissions=True)
		frappe.clear_cache(user=email)
		period = {"from_date": "2041-01-01", "to_date": "2041-12-31"}
		try:
			frappe.set_user(email)
			self.assertEqual(resolve_period({"company": COMPANY, **period})[0], COMPANY)
			with self.assertRaises(frappe.PermissionError):
				resolve_period({"company": other, **period})
		finally:
			frappe.set_user("Administrator")


def fiscal_year(name, year, companies=()):
	if not frappe.db.exists("Fiscal Year", name):
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": name,
				"year_start_date": f"{year}-01-01",
				"year_end_date": f"{year}-12-31",
				"companies": [{"company": c} for c in companies],
			}
		).insert(ignore_permissions=True)
	return name


class TestFilterValidation(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_company()
		cls.other = "EUER FY Other GmbH"
		if not frappe.db.exists("Company", cls.other):
			frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": cls.other,
					"abbr": "EFO",
					"default_currency": "EUR",
					"country": "Germany",
				}
			).insert(ignore_permissions=True)
		cls.own_fy = fiscal_year("EUER FY 2044", 2044, [COMPANY])
		cls.foreign_fy = fiscal_year("EUER FY 2045 Other", 2045, [cls.other])

	def resolve(self, **f):
		from euer.report_utils import resolve_period

		return resolve_period({"company": COMPANY, **f})

	def test_fiscal_year_gives_dates(self):
		_, start, end = self.resolve(fiscal_year=self.own_fy)
		self.assertEqual((str(start), str(end)), ("2044-01-01", "2044-12-31"))
		# from/to win over the fiscal year (period inside the year)
		_, start, _ = self.resolve(fiscal_year=self.own_fy, from_date="2044-04-01", to_date="2044-06-30")
		self.assertEqual(str(start), "2044-04-01")

	def test_unknown_fiscal_year(self):
		with self.assertRaisesRegex(frappe.ValidationError, "No Such Year"):
			self.resolve(fiscal_year="No Such Year")

	def test_fiscal_year_of_other_company(self):
		with self.assertRaises(frappe.ValidationError):
			self.resolve(fiscal_year=self.foreign_fy)
		from euer.report_utils import resolve_period

		res = resolve_period({"company": self.other, "fiscal_year": self.foreign_fy})
		self.assertEqual(res[0], self.other)

	def test_from_after_to(self):
		with self.assertRaises(frappe.ValidationError):
			self.resolve(from_date="2044-12-31", to_date="2044-01-01")

	def test_unknown_company(self):
		from euer.report_utils import resolve_period

		with self.assertRaises(frappe.ValidationError):
			resolve_period({"company": "No Such GmbH", "from_date": "2044-01-01", "to_date": "2044-12-31"})

	def test_period_too_long(self):
		with self.assertRaises(frappe.ValidationError):
			self.resolve(from_date="2040-01-01", to_date="2044-12-31")

	def test_report_rejects_bad_fiscal_year(self):
		with self.assertRaises(frappe.ValidationError):
			euer_report({"company": COMPANY, "fiscal_year": "No Such Year"})

	def test_get_fiscal_years(self):
		from euer.report_utils import get_fiscal_years

		res = get_fiscal_years(COMPANY)
		names = [y["name"] for y in res["years"]]
		self.assertIn(self.own_fy, names)
		self.assertNotIn(self.foreign_fy, names)
		self.assertIn(res["default"], names)
		starts = [y["from_date"] for y in res["years"]]
		self.assertEqual(starts, sorted(starts, reverse=True))
		self.assertIn(self.foreign_fy, [y["name"] for y in get_fiscal_years(self.other)["years"]])
