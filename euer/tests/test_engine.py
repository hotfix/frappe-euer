"""Cash-basis engine tests. Each test posts in its own year, so amounts never mix."""

import frappe
from frappe.tests import IntegrationTestCase

from euer.engine import get_cash_amounts
from euer.report_data import build_euer
from euer.tests.test_mapping import COMPANY, make_company

OTHER = "EUER Other GmbH"


def acc(number, company=COMPANY):
	return frappe.db.get_value(
		"Account", {"company": company, "account_number": number, "is_group": 0}, "name"
	)


def bank(company=COMPANY):
	name = acc("1200", company)
	if frappe.db.get_value("Account", name, "account_type") != "Bank":
		frappe.db.set_value("Account", name, "account_type", "Bank")
	return name


def leaf(doctype):
	"""A non-group record of a tree doctype (created below the root when none exists)."""
	name = frappe.db.get_value(doctype, {"is_group": 0})
	if name:
		return name
	field = "parent_" + frappe.scrub(doctype)
	top = frappe.db.get_value(doctype, {"is_group": 1, field: ("in", ("", None))})
	doc = frappe.get_doc({"doctype": doctype, frappe.scrub(doctype) + "_name": "EUER Test", field: top})
	return doc.insert(ignore_permissions=True).name


def setup_masters():
	if not frappe.db.exists("Item", "EUER Test Item"):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": "EUER Test Item",
				"item_group": leaf("Item Group"),
				"is_stock_item": 0,
				"stock_uom": "Nos",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Customer", "EUER Kunde"):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": "EUER Kunde",
				"customer_group": leaf("Customer Group"),
				"territory": leaf("Territory"),
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Supplier", "EUER Lieferant"):
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": "EUER Lieferant",
				"supplier_group": leaf("Supplier Group"),
			}
		).insert(ignore_permissions=True)


def discount_account():
	"""3730 Erhaltene Skonti (not in the ERPNext SKR03 chart), mapped to line 27."""
	if not acc("3730"):
		parent = frappe.db.get_value("Account", acc("3200"), "parent_account")
		frappe.get_doc(
			{
				"doctype": "Account",
				"company": COMPANY,
				"account_name": "Erhaltene Skonti",
				"account_number": "3730",
				"parent_account": parent,
				"root_type": "Expense",
				"report_type": "Profit and Loss",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("EUER Account Mapping", {"account": acc("3730")}):
		frappe.get_doc(
			{
				"doctype": "EUER Account Mapping",
				"company": COMPANY,
				"account": acc("3730"),
				"euer_line": "27-100",
			}
		).insert(ignore_permissions=True)


def cost_center(company):
	return frappe.get_cached_value("Company", company, "cost_center")


def invoice(doctype, net, date, item_account=None, company=COMPANY, return_against=None, update_self=1):
	sales = doctype == "Sales Invoice"
	item_account = item_account or ("8400" if sales else "3200")
	doc = frappe.get_doc(
		{
			"doctype": doctype,
			"company": company,
			"posting_date": date,
			"set_posting_time": 1,
			"due_date": date,
			"currency": "EUR",
			"customer" if sales else "supplier": "EUER Kunde" if sales else "EUER Lieferant",
			"is_return": 1 if return_against else 0,
			"return_against": return_against,
			"items": [
				{
					"item_code": "EUER Test Item",
					"qty": -1 if return_against else 1,
					"rate": net,
					"income_account" if sales else "expense_account": acc(item_account, company),
					"cost_center": cost_center(company),
				}
			],
			"taxes": [
				{
					"charge_type": "On Net Total",
					"account_head": acc("1776" if sales else "1576", company),
					"rate": 19,
					"description": "USt",
					"cost_center": cost_center(company),
					**({} if sales else {"category": "Total", "add_deduct_tax": "Add"}),
				}
			],
		}
	)
	if return_against and sales:
		doc.update_outstanding_for_self = update_self
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc


def payment(party_type, date, paid, refs, deductions=(), company=COMPANY, payment_type=None):
	customer = party_type == "Customer"
	payment_type = payment_type or ("Receive" if customer else "Pay")
	party_account = frappe.get_cached_value(
		"Company", company, "default_receivable_account" if customer else "default_payable_account"
	)
	receive = payment_type == "Receive"
	doc = frappe.get_doc(
		{
			"doctype": "Payment Entry",
			"payment_type": payment_type,
			"company": company,
			"posting_date": date,
			"party_type": party_type,
			"party": "EUER Kunde" if customer else "EUER Lieferant",
			"paid_from": party_account if receive else bank(company),
			"paid_to": bank(company) if receive else party_account,
			"paid_amount": paid,
			"received_amount": paid,
			"source_exchange_rate": 1,
			"target_exchange_rate": 1,
			"reference_no": "T",
			"reference_date": date,
			"references": [
				{"reference_doctype": inv.doctype, "reference_name": inv.name, "allocated_amount": amount}
				for inv, amount in refs
			],
			"deductions": [
				{"account": acc(number, company), "amount": amount, "cost_center": cost_center(company)}
				for number, amount in deductions
			],
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc


def journal(date, rows, company=COMPANY, voucher_type="Journal Entry"):
	doc = frappe.get_doc(
		{
			"doctype": "Journal Entry",
			"voucher_type": voucher_type,
			"company": company,
			"posting_date": date,
			"accounts": [{"cost_center": cost_center(company), **row} for row in rows],
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc


def amounts(from_date, to_date, company=COMPANY):
	data = build_euer(company, from_date, to_date)
	return {line["line_no"]: line["amount"] for line in data["lines"] if line["amount"]}, data


def year(y):
	return f"{y}-01-01", f"{y}-12-31"


class TestEngine(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_company()
		setup_masters()
		bank()
		discount_account()

	def test_partial_payments_are_pro_rata_and_exact(self):
		pi = invoice("Purchase Invoice", 99.99, "2031-01-10")
		self.assertEqual(pi.base_grand_total, 118.99)
		for date, paid in (("2031-02-01", 40), ("2031-03-01", 40), ("2031-04-01", 38.99)):
			payment("Supplier", date, paid, [(pi, paid)])
		feb, _ = amounts("2031-02-01", "2031-02-28")
		self.assertEqual((feb["27"], feb["57"]), (33.61, 6.39))  # 99.99*40/118.99, 19*40/118.99
		months = [
			amounts(f, t)[0]
			for f, t in (
				("2031-02-01", "2031-02-28"),
				("2031-03-01", "2031-03-31"),
				("2031-04-01", "2031-04-30"),
			)
		]
		self.assertEqual(round(sum(m["27"] for m in months), 2), 99.99)
		self.assertEqual(round(sum(m["57"] for m in months), 2), 19.0)
		full, _ = amounts(*year(2031))
		self.assertEqual((full["27"], full["57"], full["97"]), (99.99, 19.0, -118.99))
		self.assertNotIn("15", full)  # invoice date alone counts nothing: January is empty
		self.assertEqual(amounts("2031-01-01", "2031-01-31")[0], {})

	def test_several_invoices_with_credit_note_and_refund(self):
		si1 = invoice("Sales Invoice", 100, "2032-01-05")
		si2 = invoice("Sales Invoice", 200, "2032-01-06")
		cn = invoice("Sales Invoice", 100, "2032-01-07", return_against=si2.name)
		self.assertEqual(cn.base_grand_total, -119)
		payment("Customer", "2032-02-01", 238, [(si1, 119), (si2, 238), (cn, -119)])
		feb, _ = amounts("2032-02-01", "2032-02-29")
		self.assertEqual((feb["15"], feb["17"], feb["23"]), (200, 38, 238))
		# refund of a return: paid invoice, credit note, money back to the customer
		si3 = invoice("Sales Invoice", 50, "2032-03-01")
		payment("Customer", "2032-03-02", 59.5, [(si3, 59.5)])
		cn2 = invoice("Sales Invoice", 50, "2032-04-01", return_against=si3.name)
		april, _ = amounts("2032-04-01", "2032-04-30")
		self.assertEqual(april, {})  # credit note alone: no money moved
		payment("Customer", "2032-05-01", 59.5, [(cn2, -59.5)], payment_type="Pay")
		may, _ = amounts("2032-05-01", "2032-05-31")
		self.assertEqual((may["15"], may["17"]), (-50, -9.5))
		full, _ = amounts(*year(2032))
		self.assertEqual((full["15"], full["17"]), (200, 38))

	def test_credit_note_against_unpaid_invoice(self):
		# update_outstanding_for_self = 0: the credit note settles the original invoice itself
		si = invoice("Sales Invoice", 100, "2033-01-05")
		invoice("Sales Invoice", 50, "2033-01-06", return_against=si.name, update_self=0)
		jan, _ = amounts("2033-01-01", "2033-01-31")
		self.assertEqual(jan, {})
		payment("Customer", "2033-02-01", 59.5, [(si, 59.5)])
		full, _ = amounts(*year(2033))
		self.assertEqual((full["15"], full["17"]), (50, 9.5))

	def test_skonto_journal_entry(self):
		pi = invoice("Purchase Invoice", 100, "2034-01-10")
		payable = frappe.get_cached_value("Company", COMPANY, "default_payable_account")
		journal(
			"2034-01-20",
			[
				{
					"account": payable,
					"party_type": "Supplier",
					"party": "EUER Lieferant",
					"debit_in_account_currency": 11.9,
					"reference_type": "Purchase Invoice",
					"reference_name": pi.name,
				},
				{"account": acc("3730"), "credit_in_account_currency": 10},
				{"account": acc("1576"), "credit_in_account_currency": 1.9},
			],
		)
		jan20, _ = amounts("2034-01-20", "2034-01-20")
		self.assertEqual(jan20, {})  # discount and its share of the invoice cancel out
		payment("Supplier", "2034-01-25", 107.1, [(pi, 107.1)])
		full, _ = amounts(*year(2034))
		self.assertEqual((full["27"], full["57"]), (90, 17.1))

	def test_skonto_payment_entry_deduction(self):
		pi = invoice("Purchase Invoice", 100, "2035-01-10")
		payment("Supplier", "2035-01-25", 107.1, [(pi, 119)], deductions=[("3730", -10), ("1576", -1.9)])
		full, _ = amounts(*year(2035))
		self.assertEqual((full["27"], full["57"]), (90, 17.1))

	def test_unmapped_accounts_and_advances_are_warnings(self):
		unmapped = frappe.db.sql(
			"""select name from tabAccount a where company=%s and is_group=0 and report_type='Profit and Loss'
			and not exists (select 1 from `tabEUER Account Mapping` m where m.account=a.name) limit 1""",
			COMPANY,
		)[0][0]
		pi = invoice(
			"Purchase Invoice",
			100,
			"2036-01-10",
			item_account=frappe.db.get_value("Account", unmapped, "account_number"),
		)
		payment("Supplier", "2036-02-01", 119, [(pi, 119)])
		payment("Supplier", "2036-03-01", 50, [])  # advance, no invoice
		figures, data = amounts(*year(2036))
		self.assertEqual(figures.get("57"), 19)
		self.assertNotIn("27", figures)
		kinds = {(w["kind"], w.get("account"), w.get("amount")) for w in data["warnings"]}
		self.assertIn(("unmapped", unmapped, 100), kinds)
		self.assertIn(
			("unallocated", frappe.get_cached_value("Company", COMPANY, "default_payable_account"), -50),
			kinds,
		)
		self.assertEqual(data["unmapped"][unmapped], 100)

	def test_exclusions(self):
		pi = invoice("Purchase Invoice", 100, "2037-01-10")
		payment("Supplier", "2037-02-01", 59.5, [(pi, 59.5)])
		cancelled = payment("Supplier", "2037-03-01", 59.5, [(pi, 59.5)])
		cancelled.cancel()
		payment("Supplier", "2038-01-05", 59.5, [(pi, 59.5)])  # outside the range
		make_company_other()
		other_pi = invoice("Purchase Invoice", 300, "2037-01-10", company=OTHER)
		payment("Supplier", "2037-02-01", 357, [(other_pi, 357)], company=OTHER)
		full, _ = amounts(*year(2037))
		self.assertEqual((full["27"], full["57"]), (50, 9.5))
		result = get_cash_amounts(COMPANY, *year(2037))
		self.assertTrue(all(r["voucher_no"] != cancelled.name for r in result.rows))
		other, _ = amounts(*year(2037), company=OTHER)
		self.assertEqual((other["27"], other["57"]), (300, 57))
		nxt, _ = amounts(*year(2038))
		self.assertEqual((nxt["27"], nxt["57"]), (50, 9.5))

	def test_depreciation_and_tax_office(self):
		fixed_asset = acc("0420")
		journal(
			"2039-12-31",
			[
				{"account": acc("4830"), "debit_in_account_currency": 300},
				{"account": fixed_asset, "credit_in_account_currency": 300},
			],
			voucher_type="Depreciation Entry",
		)
		journal(
			"2039-03-10",
			[
				{"account": acc("1790"), "debit_in_account_currency": 80},
				{"account": bank(), "credit_in_account_currency": 80},
			],
		)
		journal(
			"2039-04-10",
			[
				{"account": bank(), "debit_in_account_currency": 25},
				{"account": acc("1790"), "credit_in_account_currency": 25},
			],
		)
		full, _ = amounts(*year(2039))
		self.assertEqual((full["33"], full["58"], full["18"]), (300, 80, 25))
		self.assertEqual(full["23"], 25)
		self.assertEqual(full["75"], 380)
		self.assertEqual(full["97"], -355)


def make_company_other():
	if not frappe.db.exists("Company", OTHER):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": OTHER,
				"abbr": "EOG",
				"default_currency": "EUR",
				"country": "Germany",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "SKR03 mit Kontonummern",
			}
		).insert(ignore_permissions=True)
	bank(OTHER)
