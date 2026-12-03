"""USt-Voranmeldung (report VAT Advance Return). Postings in 2037."""

import frappe
from frappe.tests import IntegrationTestCase

from euer.defaults import ensure_default_tax_accounts
from euer.euer.report.vat_advance_return.vat_advance_return import execute as ustva_report
from euer.euer.report.vat_advance_return.vat_advance_return import is_last_period, is_ustva_period
from euer.euer.report.vat_annual_return.vat_annual_return import execute as vat_report
from euer.tests.test_engine import acc, bank, discount_account, invoice, journal, payment, setup_masters
from euer.tests.test_mapping import COMPANY, make_company
from euer.tests.test_reports import ptax, tax7, tax_account
from euer.ust import UStResult, special_prepayment_of, ustva_rows

Y = 2037
MONTH_END = {1: 31, 2: 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}
# UStVA Kennzahl -> USt 2 A Kennzahl of the annual report
TO_ANNUAL = {
	"81": "177",
	"86": "275",
	"41": "741",
	"89": "781",
	"93": "793",
	"46/47": "846/847",
	"66": "320",
	"61": "761",
	"62": "762",
	"67": "467",
}


def by_kz(rows):
	return {r["kennzahl"]: (r["base"], r["tax"]) for r in rows if r["kennzahl"]}


def run(from_date, to_date, **extra):
	return ustva_report({"company": COMPANY, "from_date": from_date, "to_date": to_date, **extra})


def month(m, **extra):
	return run(f"{Y}-{m:02d}-01", f"{Y}-{m:02d}-{MONTH_END[m]}", **extra)


def add(a, b):
	return None if a is None and b is None else (a or 0) + (b or 0)


class TestUStVA(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_company()
		setup_masters()
		bank()
		discount_account()
		for number, name in (
			("1774", "USt innergem. Erwerb 19"),
			("1574", "Vorsteuer innergem. Erwerb 19"),
			("1787", "USt 13b"),
			("1577", "Vorsteuer 13b"),
			("1588", "Einfuhrumsatzsteuer"),
		):
			tax_account(number, name)
		ensure_default_tax_accounts(COMPANY, force=True)
		pi = "Purchase Invoice"
		invoice(pi, 1000, f"{Y}-04-02", taxes=[ptax("1774", 19, deduct=True), ptax("1574", 19)])
		invoice(pi, 200, f"{Y}-04-03", taxes=[ptax("1787", 19, deduct=True), ptax("1577", 19)])
		journal(
			f"{Y}-04-04",
			[
				{"account": acc("1588"), "debit_in_account_currency": 50},
				{"account": bank(), "credit_in_account_currency": 50},
			],
		)
		si1 = invoice("Sales Invoice", 1000, f"{Y}-01-15")
		si2 = invoice("Sales Invoice", 333.33, f"{Y}-02-20", taxes=tax7())
		si3 = invoice("Sales Invoice", 250, f"{Y}-05-05")
		pi1 = invoice("Purchase Invoice", 400, f"{Y}-01-20")
		pi2 = invoice("Purchase Invoice", 77.77, f"{Y}-06-03")
		# partial payment spanning two months
		payment("Customer", f"{Y}-01-31", 500, [(si1, 500)])
		payment("Customer", f"{Y}-02-10", 690, [(si1, 690)])
		payment("Customer", f"{Y}-03-01", 356.66, [(si2, 356.66)])
		payment("Customer", f"{Y}-12-20", 297.5, [(si3, 297.5)])
		payment("Supplier", f"{Y}-02-01", 476, [(pi1, 476)])
		payment("Supplier", f"{Y}-07-01", 92.55, [(pi2, 92.55)])

	def test_months_sum_to_annual(self):
		for basis in ("Ist", "Soll"):
			annual = by_kz(
				vat_report(
					{"company": COMPANY, "from_date": f"{Y}-01-01", "to_date": f"{Y}-12-31", "basis": basis}
				)[1]
			)
			total = {}
			for m in range(1, 13):
				for kz, (b, t) in by_kz(month(m, basis=basis)[1]).items():
					ob, ot = total.get(kz, (None, None))
					total[kz] = (add(ob, b), add(ot, t))
			for kz, akz in TO_ANNUAL.items():
				for i in (0, 1):
					if annual[akz][i] is None:
						continue
					self.assertAlmostEqual(total[kz][i] or 0, annual[akz][i], delta=0.05, msg=f"{basis} {kz}")
			self.assertAlmostEqual(total["83"][1], annual["816"][1], delta=0.05)

	def test_partial_payment_ist(self):
		jan, feb = by_kz(month(1, basis="Ist")[1]), by_kz(month(2, basis="Ist")[1])
		self.assertAlmostEqual(jan["81"][0], 420.17, delta=0.01)
		self.assertAlmostEqual(feb["81"][0], 579.83, delta=0.01)
		self.assertEqual(jan["66"], (None, 76))  # Vorsteuer at invoice date
		soll = by_kz(month(1, basis="Soll")[1])
		self.assertEqual(soll["81"], (1000, 190))

	def test_quarter_is_three_months(self):
		for basis in ("Ist", "Soll"):
			q = by_kz(run(f"{Y}-01-01", f"{Y}-03-31", basis=basis)[1])
			months = [by_kz(month(m, basis=basis)[1]) for m in (1, 2, 3)]
			for kz in ("81", "86", "66", "83"):
				for i in (0, 1):
					if q[kz][i] is None:
						continue
					self.assertAlmostEqual(q[kz][i], sum(x[kz][i] for x in months), delta=0.05)

	def test_sondervorauszahlung_only_in_last_period(self):
		rows = month(11, basis="Ist", sondervorauszahlung=100)[1]
		self.assertEqual(by_kz(rows)["39"][1], 0)
		remaining = next(r["tax"] for r in rows if r["label"].startswith("Verbleibender Betrag"))
		self.assertEqual(by_kz(rows)["83"][1], remaining)
		dec = month(12, basis="Ist", sondervorauszahlung=100)[1]
		kz = by_kz(dec)
		self.assertEqual(kz["81"], (250, 47.5))
		self.assertEqual(kz["39"][1], -100)
		self.assertEqual(kz["83"][1], -52.5)
		q4 = by_kz(run(f"{Y}-10-01", f"{Y}-12-31", basis="Ist", sondervorauszahlung=100)[1])
		self.assertEqual(q4["39"][1], 0)  # a quarter never deducts Kz 39
		self.assertEqual(q4["83"][1], 47.5)
		self.assertIn("monthly filers", run(f"{Y}-10-01", f"{Y}-12-31", sondervorauszahlung=100)[2])

	def test_83_sign(self):
		kz = by_kz(month(1, basis="Ist")[1])
		# output 420.17 * 19 % = 79.83, input 76
		self.assertAlmostEqual(kz["83"][1], kz["81"][1] - 76, delta=0.001)
		self.assertGreater(kz["83"][1], 0)

	def test_soll_setting_switches_basis(self):
		settings = frappe.get_single("EUER Settings")
		old = settings.soll_versteuerung
		try:
			frappe.db.set_single_value("EUER Settings", "soll_versteuerung", 1)
			_, rows, message, *_ = month(1)
			self.assertEqual(by_kz(rows)["81"], (1000, 190))
			self.assertIn("Soll", message)
			frappe.db.set_single_value("EUER Settings", "soll_versteuerung", 0)
			_, rows, message, *_ = month(1)
			self.assertAlmostEqual(by_kz(rows)["81"][0], 420.17, delta=0.01)
			self.assertIn("Ist", message)
		finally:
			frappe.db.set_single_value("EUER Settings", "soll_versteuerung", old)

	def test_no_data(self):
		_, rows, message, _, summary, _ = run("2038-01-01", "2038-01-31")
		kz = by_kz(rows)
		self.assertEqual(kz["81"], (0, 0))
		self.assertEqual(kz["83"][1], 0)
		self.assertIn("ELSTER", message)
		self.assertEqual(summary[0]["value"], 0)

	def test_rows_without_settings(self):
		rows = by_kz(ustva_rows(UStResult(), 50, last_period=True))
		self.assertEqual(rows["39"][1], -50)
		self.assertEqual(rows["83"][1], -50)
		self.assertEqual(by_kz(ustva_rows(UStResult(), 50))["83"][1], 0)

	def test_eu_acquisition_13b_and_import_vat(self):
		kz = by_kz(month(4, basis="Ist")[1])
		self.assertEqual(kz["89"], (1000, 190))
		self.assertEqual(kz["61"], (None, 190))
		self.assertEqual(kz["46/47"], (200, 38))
		self.assertEqual(kz["67"], (None, 38))
		self.assertEqual(kz["62"], (None, 50))
		self.assertEqual(kz["83"][1], -50)  # 228 output - 278 input

	def test_whole_year_has_no_39_and_83(self):
		_, rows, message, _, summary, _ = run(f"{Y}-01-01", f"{Y}-12-31", sondervorauszahlung=100)
		kz = by_kz(rows)
		self.assertEqual((kz["39"][1], kz["83"][1]), (None, None))
		self.assertIn("one calendar month or quarter", message)
		self.assertIn("alert-warning", message)
		# a blank card, not a real-looking 0
		self.assertEqual(summary[0]["value"], "-")
		self.assertEqual(summary[0]["datatype"], "Data")
		self.assertEqual(month(5)[4][0]["datatype"], "Currency")
		self.assertIsNotNone(next(r["tax"] for r in rows if r["label"] == "Verbleibender Betrag"))
		self.assertNotIn("calendar month or quarter. For", month(5)[2])

	def test_sondervorauszahlung_from_settings(self):
		settings = frappe.get_single("EUER Settings")
		try:
			settings.dauerfristverlaengerung = 1
			settings.set("special_prepayments", [{"company": COMPANY, "year": Y, "amount": 100}])
			settings.save(ignore_permissions=True)
			dec = by_kz(month(12, basis="Ist")[1])
			self.assertEqual(dec["39"][1], -100)
			self.assertEqual(dec["83"][1], -52.5)
			# a typed value wins; other months and quarters ignore the setting
			self.assertEqual(by_kz(month(12, basis="Ist", sondervorauszahlung=40)[1])["39"][1], -40)
			self.assertEqual(by_kz(month(11, basis="Ist")[1])["39"][1], 0)
			self.assertEqual(by_kz(run(f"{Y}-10-01", f"{Y}-12-31", basis="Ist")[1])["39"][1], 0)
			# no entry for the year: Kz 39 stays empty and the message says so
			settings.set("special_prepayments", [])
			settings.save(ignore_permissions=True)
			message = month(12, basis="Ist")[2]
			self.assertEqual(by_kz(month(12, basis="Ist")[1])["39"][1], 0)
			self.assertIn("Dauerfristverl", message)
			# without Dauerfristverlaengerung the stored amount does not count
			settings.dauerfristverlaengerung = 0
			settings.set("special_prepayments", [{"company": COMPANY, "year": Y, "amount": 100}])
			settings.save(ignore_permissions=True)
			self.assertEqual(by_kz(month(12, basis="Ist")[1])["39"][1], 0)
		finally:
			settings.dauerfristverlaengerung = 0
			settings.set("special_prepayments", [])
			settings.save(ignore_permissions=True)

	def test_sondervorauszahlung_is_per_company(self):
		settings = frappe.get_single("EUER Settings")
		try:
			settings.dauerfristverlaengerung = 1
			settings.set("special_prepayments", [{"company": "Other GmbH", "year": Y, "amount": 100}])
			settings.flags.ignore_links = True
			settings.save(ignore_permissions=True)
			self.assertEqual(by_kz(month(12, basis="Ist")[1])["39"][1], 0)
			self.assertEqual(special_prepayment_of("Other GmbH", Y), 100)
			self.assertEqual(special_prepayment_of(COMPANY, Y), 0)
		finally:
			settings.dauerfristverlaengerung = 0
			settings.set("special_prepayments", [])
			settings.save(ignore_permissions=True)

	def test_special_prepayment_validation(self):
		settings = frappe.get_single("EUER Settings")
		row = {"company": COMPANY, "year": Y, "amount": 10}
		for rows in (
			[row, row],  # same company and year twice
			[{**row, "amount": -1}],
			[{**row, "year": 37}],
		):
			settings.set("special_prepayments", rows)
			self.assertRaises(frappe.ValidationError, settings.validate)
		# the same year for two companies is fine
		settings.set("special_prepayments", [row, {**row, "company": "Other GmbH"}])
		settings.validate()
		settings.set("special_prepayments", [])

	def test_sales_rows_link_to_bookings_under_ist(self):
		ist = {r["kennzahl"]: r for r in month(1, basis="Ist")[1] if r["kennzahl"]}
		self.assertEqual((ist["81"]["base_line"], ist["81"]["tax_line"]), ("15-112", "17-140"))
		self.assertEqual(ist["86"]["tax_line"], "17-140")
		self.assertNotIn("tax_line", ist["66"])
		soll = {r["kennzahl"]: r for r in month(1, basis="Soll")[1] if r["kennzahl"]}
		self.assertNotIn("tax_line", soll["81"])
		self.assertTrue(soll["81"]["accounts"])
		annual = {
			r["kennzahl"]: r
			for r in vat_report(
				{"company": COMPANY, "from_date": f"{Y}-01-01", "to_date": f"{Y}-12-31", "basis": "Ist"}
			)[1]
		}
		self.assertEqual(annual["177"]["tax_line"], "17-140")

	def test_annual_return_outside_year_has_blank_card(self):
		filters = {"company": COMPANY, "from_date": f"{Y}-01-01", "to_date": f"{Y}-06-30"}
		_, _, message, _, summary, _ = vat_report(filters)
		self.assertEqual(summary[0]["value"], "-")
		self.assertIn("alert-warning", message)
		rows = vat_report(filters)[1]
		self.assertIsNone(next(r["tax"] for r in rows if r["kennzahl"] == "820"))
		_, _, message, _, summary, _ = vat_report({**filters, "to_date": f"{Y}-12-31"})
		self.assertEqual(summary[0]["datatype"], "Currency")
		self.assertNotIn("alert-warning", message)

	def test_payment_alert_only_for_customer_payments(self):
		from euer.euer.report.vat_annual_return.vat_annual_return import payment_items

		year = 2048
		args = (COMPANY, f"{year}-01-01", f"{year}-12-31", "EUR")
		payment("Supplier", f"{year}-03-01", 50, [])  # advance to a supplier: no output VAT
		self.assertEqual(payment_items(*args, False), [])
		payment("Customer", f"{year}-04-01", 70, [])  # customer payment without invoice
		items = payment_items(*args, False)
		self.assertEqual(len(items), 1)
		self.assertEqual(payment_items(*args, True), [])  # Soll: payments do not matter
		kwargs = {"company": COMPANY, "from_date": f"{year}-04-01", "to_date": f"{year}-04-30"}
		_, _, message, _, summary, _ = ustva_report(kwargs)
		self.assertIn("alert-warning", message)
		self.assertEqual(summary[1]["value"], 1)  # the card counts what the alert lists
		self.assertEqual(summary[1]["indicator"], "Orange")

	def test_period_checks(self):
		self.assertTrue(is_ustva_period(f"{Y}-02-01", f"{Y}-02-28"))
		self.assertTrue(is_ustva_period(f"{Y}-04-01", f"{Y}-06-30"))
		self.assertFalse(is_ustva_period(f"{Y}-02-01", f"{Y}-04-30"))  # not a calendar quarter
		self.assertFalse(is_ustva_period(f"{Y}-01-15", f"{Y}-02-14"))
		self.assertFalse(is_ustva_period(f"{Y}-01-01", f"{Y}-12-31"))
		# Kz 39 follows the calendar year, not a Jul-Jun fiscal year
		self.assertTrue(is_last_period(f"{Y}-12-01", f"{Y}-12-31"))
		self.assertFalse(is_last_period(f"{Y}-10-01", f"{Y}-12-31"))  # IV. quarter
		self.assertFalse(is_last_period(f"{Y}-06-01", f"{Y}-06-30"))
