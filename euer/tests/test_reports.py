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


def vat(y, **extra):
	_, rows, message, _, summary, _ = vat_report(filters(y, **extra))
	return {r["label"]: (r["base"], r["tax"]) for r in rows}, message, summary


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
		_, short, *_ = euer_report(filters(2041))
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
		_, empty, message, *_ = euer_report(filters(2049))
		self.assertTrue(all(r.get("bold") for r in empty))
		self.assertEqual(message, "")

	def test_bookings_drill_down(self):
		line15 = frappe.db.get_value("EUER Line", {"line_no": "15"}, "name")
		_, rows, *_ = bookings_report(filters(2041, euer_line=line15))
		self.assertEqual(sum(r["amount"] for r in rows), 150)
		self.assertEqual({r["against_doctype"] for r in rows}, {"Sales Invoice"})
		self.assertTrue(all(r["voucher_type"] == "Payment Entry" for r in rows))
		_, all_rows, message = bookings_report(filters(2041))
		self.assertGreater(len(all_rows), len(rows))
		self.assertIn("Ausgang", message)

	def test_vat_ist(self):
		values, message, summary = vat(2041, basis="Ist")
		self.assertEqual(values["Umsätze zum Steuersatz von 19 %"], (100, 19))
		self.assertEqual(values["Umsätze zum Steuersatz von 7 %"], (50, 3.5))
		self.assertEqual(values["Vorsteuer aus Rechnungen anderer Unternehmer"][1], 38)
		self.assertEqual(values["Umsatzsteuer gesamt"][1], 22.5)
		self.assertEqual(values["Umsatzsteuer-Zahllast (negativ: Erstattung)"][1], -15.5)
		self.assertEqual(values["abzüglich geleistete Vorauszahlungen"][1], -10)
		self.assertEqual(values["Verbleibender Betrag (negativ: Erstattung)"][1], -25.5)
		self.assertEqual(summary[0]["value"], -25.5)
		self.assertIn("Ist", message)
		# 2042: the invoice is unpaid
		values, *_ = vat(2042, basis="Ist")
		self.assertEqual(values["Umsätze zum Steuersatz von 19 %"], (0, 0))

	def test_vat_soll(self):
		values, message, _ = vat(2042, basis="Soll")
		self.assertEqual(values["Umsätze zum Steuersatz von 19 %"], (100, 19))
		self.assertIn("Soll", message)
		values, *_ = vat(2041, basis="Soll")
		self.assertEqual(values["Umsätze zum Steuersatz von 7 %"], (50, 3.5))
		self.assertEqual(values["Vorsteuer aus Rechnungen anderer Unternehmer"][1], 38)
