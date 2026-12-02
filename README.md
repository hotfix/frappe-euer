<p><img src="euer/public/images/logo.png" alt="" width="96"></p>

# EÜR

[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)](LICENSE)
![Frappe v16](https://img.shields.io/badge/Frappe-v16-0089ff)
![ERPNext v16](https://img.shields.io/badge/ERPNext-v16-0089ff)
[![Release](https://img.shields.io/github/v/release/hotfix/frappe-euer)](https://github.com/hotfix/frappe-euer/releases)
[![CI](https://github.com/hotfix/frappe-euer/actions/workflows/ci.yml/badge.svg)](https://github.com/hotfix/frappe-euer/actions/workflows/ci.yml)

A Frappe/ERPNext v16 app for German sole traders who use the cash-basis profit calculation
(Einnahmenüberschussrechnung, EÜR). It reads the ERPNext ledger and produces the figures you type into your
tax software (for example WISO), so you do not need a second bookkeeping tool for the year-end. This is an
independent community project.

**Not tax advice.** The figures help you fill in the forms. They do not replace a tax adviser. The lines and
Kennzahlen follow the forms as understood by the author and are not guaranteed to be complete or current.
Compare them with the form or the mask of your tax software before you submit anything.

## Features

- **Report "EÜR" (Anlage EÜR):** all lines of the form with their Kennziffer, by **payment date**. Filters
  for company, fiscal year, period (year, quarter, month) and date range. The amount of a line links to the
  bookings behind it (report *EÜR Buchungen*). Sum lines (23, 75, 76, 77, 97) are calculated. A list of
  warnings shows everything the app could not assign. See [How the cash basis works](#how-the-cash-basis-works).
- **Report "USt-Jahreserklärung":** the figures of the annual VAT return with the Kennzahlen and form lines
  of USt 2 A (2024/2025), on Ist basis (payment date) or Soll basis (invoice date). Kz 820 (final payment or
  refund) is calculated from your assessed advance payments.
- **Report "USt-Voranmeldung" (VAT Advance Return):** the figures of the monthly or quarterly VAT advance
  return with the Kennzahlen of the UStVA form (41, 43, 48, 81, 86, 89, 93, 45, 46/47, 66, 61, 62, 67, 39,
  83), on Ist or Soll basis. Opens on the previous month; Kz 39 (Sondervorauszahlung) is deducted only in the
  December return of monthly filers. The twelve months add up to the annual return.
- **Report "Anlageverzeichnis (AVEÜR)":** the asset register of the form (intangible and movable assets:
  Kfz, office equipment, other; special depreciation; Kz 490) from ERPNext Assets and their depreciation,
  plus a personal asset register (Anlagespiegel) with book value at the start, additions, depreciation,
  disposals and book value at the end.
- **Account mapping:** the doctype *EÜR-Kontenzuordnung* (EUER Account Mapping) assigns each account of a
  company to a line of the form. Companies on the SKR03 chart of accounts get a default mapping.
- **Workspace "EÜR"** with shortcuts to the reports, the mapping and the settings.
- German translation (`euer/locale/de.po`) and a [German guide](docs/anleitung-de.md). The app does not
  redefine ERPNext's own translations.

## Requirements

- Frappe v16 and ERPNext v16 (Python 3.14, as required by Frappe v16).
- Accounting in ERPNext with a company, a chart of accounts and fiscal years. The default mapping needs the
  SKR03 chart. Other charts work after you map the accounts by hand.
- The reports are visible to the roles Accounts User, Accounts Manager and Auditor.

## Installation

```bash
bench get-app https://github.com/hotfix/frappe-euer
bench --site <site> install-app euer
bench build --app euer
```

Installing loads the 65 form lines, adds the default mapping and the default tax accounts for every SKR03
company and creates the workspace, the desktop icon and the sidebar entry. New SKR03 companies get the same when they are created. Try it on a copy
of your data first.

`bench --site <site> uninstall-app euer` removes the custom fields on Asset Category and Asset (see
[AVEÜR](#aveür)) and their Property Setters, the workspace, the desktop icon and the sidebar entry. It also
deletes the EUER Account Mapping and EUER Settings data with their DocTypes, so export them first if you want
to keep them. Your ledger data (invoices, journal entries, accounts) is not touched. A later install applies
the defaults again.

## Versions and updates

Development happens on `main`. Releases are git tags `vX.Y.Z` with a GitHub Release. Production installs
should pin a tag:

```bash
bench get-app https://github.com/hotfix/frappe-euer --branch v0.1.0
```

In a Docker image, use the tag as the branch of the app in `apps.json`. Changes per version are listed in
[CHANGELOG.md](CHANGELOG.md). After an update run `bench --site <site> migrate`. It syncs the shipped lines
and adds missing default rows, and does not change rows you edited.

## How the cash basis works

The EÜR counts income and expenses when the money moves, not when the invoice is issued. The app works on
the General Ledger and applies these rules.

- **Pro rata with each payment.** An invoice is counted in parts. Every payment counts the same share of
  every line of the invoice (net amount, tax, other lines) in the month of the payment. A payment of 40 %
  of the invoice counts 40 % of the net amount and 40 % of the tax. The shares add up to the invoice to the
  cent once it is fully paid, because the last payment takes the rounding remainder. An unpaid invoice
  counts nothing. An overpayment adds nothing.
- **Several invoices, credit notes, refunds.** One payment can settle several invoices and credit notes.
  Each settled invoice counts by its own share. The refund of a credit note counts as negative income at
  the refund date.
- **Skonto and discounts.** A discount booked through a journal entry against the invoice, or as a
  deduction in the payment entry, reduces the matching lines (for example 27 and 57) at the date of that
  booking.
- **Advances.** A payment that is not allocated to an invoice is not counted. It appears as a warning,
  with the direction *Eingang* or *Ausgang*. Allocate it to the invoice and it counts at its payment date.
- **Direct bookings.** Bank fees, exchange differences, payments to the tax office, private withdrawals and
  deposits booked through bank or cash count at the date of that booking. A journal entry without bank or
  cash counts only if all its accounts are mapped and none is a customer or supplier account (a
  reclassification, or an expense paid privately via 1890). Otherwise it is listed as not counted.
- **Depreciation (AfA).** Postings on accounts mapped to the AfA section count at their **posting date**,
  never pro rata with a payment.
- **Opening invoices (warning).** A payment on an invoice that was created as an *opening invoice* is
  **not counted** and listed as a warning, because such invoices sit on temporary opening accounts. For the
  go-live, enter open invoices as normal invoices with their real income and expense accounts, not through
  the opening invoice tool (see the [German guide](docs/anleitung-de.md)).
- **Tax lines.** Line 57 (paid Vorsteuer) and line 17 (collected USt) are cash-based like everything else.
  Line 58 (USt paid to the tax office) comes from the bookings on the mapped account. A negative net on
  that account is shown as a refund on line 18.
- **Excluded.** Cancelled vouchers, other companies and bookings outside the date range.

## Settings

### Account mapping

*EÜR-Kontenzuordnung* (EUER Account Mapping) has one row per account with company, account and line.
Group accounts and sum lines cannot be mapped, and an account can be mapped once per company.

- The **default mapping covers SKR03 only.** It is applied to a company that has the accounts 1776 and 8400,
  on install, on migrate and when the company is saved. It only adds rows for accounts that have none yet
  and never changes yours.
- It is applied **once per company.** If you delete a row on purpose, it is not recreated. To add missing
  default rows again, including rows you deleted, run:

  ```bash
  bench --site <site> execute euer.defaults.ensure_default_mapping --kwargs "{'company': 'Your Company', 'force': True}"
  ```

- To exclude an account from the report, map it to another line or delete its row. An account without a row
  that has movements shows up as a warning.
- Accounts you create later, for example 4850 *Sonderabschreibungen*, are covered by the defaults only if
  their number is in the default table and they existed when the defaults ran. Otherwise map them by hand,
  or run the command above.
- **SKR04 is not mapped.** Map those accounts by hand.

### EÜR-Einstellungen (EUER Settings)

- **Steuerkonten (Tax Accounts):** which account holds which kind of tax: USt 19, USt 7, Vorsteuer 19,
  Vorsteuer 7, EU-Erwerb USt 19 and 7, EU-Erwerb Vorsteuer, 13b USt, 13b Vorsteuer, EUSt (import VAT),
  USt-Vorauszahlung, USt-Abschlusszahlung. SKR03 defaults (1776, 1771, 1576, 1571, 1774, 1772, 1574, 1572,
  1787, 1577, 1588, 1780, 1790) are added once per company. A tax account with bookings but without a kind
  (account numbers 1570 to 1589 and 1770 to 1799) is reported as a warning.
- **Steuerfreie Erlöskonten (Tax-free Income Accounts):** income accounts without VAT and the form line they
  belong to: *steuerfreie innergem. Lieferung*, *steuerfreie Ausfuhrlieferung*, *steuerfrei ohne
  Vorsteuerabzug*, *nicht steuerbar*. Income without VAT on an account that is not listed is shown as an
  information row and a warning, and does not go into any Kennzahl.
- **Soll-Versteuerung:** default basis of the USt-Jahreserklärung. Off means Ist (payment date), on means
  Soll (invoice date). The filter *Basis* of the report overrides it for one run.

### USt-Jahreserklärung

- **Ist:** only the VAT on your own sales, and the income it belongs to, counts at the payment date.
  Vorsteuer, EU acquisitions, § 13b and import VAT are taken at the posting date of the invoice in both
  modes. For that reason Kz 320 can differ from the cash-based line 57 of the EÜR.
- **Vorauszahlungssoll:** a report filter (default 0). Enter the advance payments assessed for the year
  (advance returns including a Sondervorauszahlung). Kz 820 is the total minus this amount. If you only
  file an annual return, enter 0. Bookings on the accounts of kind *USt-Vorauszahlung* and
  *USt-Abschlusszahlung* are shown as information and are **not** deducted.
- The report states the basis and reminds you to compare the Kennzahlen with the mask. Bases are shown with
  cents, the form takes full euros.

### AVEÜR

- Asset Category gets the field **AVEÜR-Gruppe** (Kfz, Büroausstattung, Andere, Immaterielle
  Wirtschaftsgüter). Empty counts as *Andere*, with a warning that names the categories.
- Asset gets the field **Elektro-/Hybridelektrofahrzeug** (Kz 407).
- Source: submitted assets and the depreciation rows that have a submitted journal entry, in the asset's
  own finance book (the row of the default finance book, else the first). Depreciation counts by the
  posting date of the journal entry, additions by purchase date, disposals by disposal date (book value
  before the disposal). Assets disposed of in an earlier year are left out.
- The depreciation sum (Kz 490) is compared with line 33 of the EÜR, with a warning on a difference.

## Warnings

Warnings are shown above the report table. Each one names what was left out.

| Warning | Meaning | What to do |
|---|---|---|
| Account ... has no EÜR line | An income, expense or tax account with movements has no mapping. | Map the account. |
| Balance sheet account, usually without effect | A balance sheet account without mapping has a net balance, for example a transit account. | Usually ignore it, look closer if the amount is large. |
| Payment ... is not allocated to an invoice | An advance or a payment without invoice. | Allocate it to an invoice or book it directly. |
| Payment ... settles opening invoice ... | Payment on an opening invoice. | See opening invoices above. |
| Journal entry ... without payment was not counted | A non-cash journal entry that touches a mapped account. | Check it. Book it through bank or map all its accounts. |
| Asset categories without AVEÜR group | See AVEÜR. | Set the group. |
| AfA ... differs from EÜR line 33 | Kz 490 and EÜR line 33 do not match. | Check the mapping of the depreciation accounts and intangible assets. |

## Known limits

- **USt-Jahreserklärung:** Kz 877/878 (other § 13b cases) and Kz 157 (0 % supplies) are not covered. § 13b
  is calculated with 19 %. Tax-free supplies are assigned through the income classes in the settings, not
  split automatically. Mixed cases (taxed and tax-free lines, or several tax kinds on one invoice) are
  split by tax divided by rate, which can be off for unusual combinations.
- **Verify the Kennzahlen.** They follow the form USt 2 A 2024/2025 and have not been checked against a tax
  software mask. Compare them with WISO or the ELSTER form before you file.
- **Sonder-AfA:** the split in the AVEÜR (Kz 403/413/423 and 480) needs the account 4850
  *Sonderabschreibungen* with the account type *Depreciation*, mapped to line 34. The ERPNext SKR03 chart
  does not contain it, so create it yourself.
- **SKR04** is not mapped by default.
- GWG and the pooled GWG item (Sammelposten) appear only through the account mapping (4855, 4860), not in
  the AVEÜR.
- Depreciation reversals and depreciation in other finance books are not netted. A sale through a Sales
  Invoice is handled by disposal date, the gain or loss is not shown.
- Intangible assets are not part of Kz 490. The comparison with line 33 can warn when they are depreciated
  on the same accounts.
- Foreign currency: settled amounts come from the base currency of the ledger and exchange differences
  count through their own account. This path has little test coverage.
- A payment that is reconciled to an invoice later (Payment Reconciliation) counts at the date of the
  payment entry.
- Lines 18 and 58 are netted per voucher and account. One voucher that holds both a payment and a refund
  is netted.
- Write-offs and a credit note against a partly paid invoice follow simple rules, documented in
  `euer/engine.py`.
- The report names in the database are ASCII ("EUER", "VAT Annual Return"). The German names (EÜR,
  USt-Jahreserklärung) come from the translation. There is no print format of its own, the standard
  report print is used.

## Feedback and contributing

Bug reports and ideas are welcome as [issues](https://github.com/hotfix/frappe-euer/issues/new/choose).
Please remove personal data (names, addresses, email addresses, bank data, tax numbers) from everything you
post. Pull requests are welcome too: read [CONTRIBUTING.md](CONTRIBUTING.md) first, and open an issue
before a larger change. Security issues go through the private route described in
[SECURITY.md](SECURITY.md). Changes are listed in the [CHANGELOG](CHANGELOG.md).

## License

GPLv3, see [LICENSE](LICENSE).
