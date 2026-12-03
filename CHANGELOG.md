# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-02

### Added

- Report *USt-Voranmeldung* (VAT Advance Return) with the Kennzahlen of the UStVA form for a month or a
  quarter, on Ist or Soll basis. It opens on the previous month, takes a Sondervorauszahlung (Kz 39) that is
  deducted only in the December return of a monthly filer, warns when the period is no month or quarter, and
  notes that ELSTER takes full euros. The months add up to the annual return. Workspace shortcut, sidebar
  entry, German translation and a chapter in the German guide.
- EUER Settings: *Dauerfristverlängerung* and a table *Sondervorauszahlungen* (year, amount). The December
  return takes Kz 39 from it when the filter is empty.
- USt-Voranmeldung and USt-Jahreserklärung: under Ist a click on the output VAT (Kz 81 / 86, 177 / 275) opens
  the payments behind it (EUER Bookings, lines 15 and 17); payments without invoice are listed as an orange
  warning and counted in the Notes card.

### Changed

- USt-Voranmeldung and USt-Jahreserklärung: warnings come first as an orange box, the explanations are folded
  ("Hinweise zur Berechnung"). Wider columns, card *Kz 83 Zahllast (+) / Erstattung (-)*.
- USt-Jahreserklärung: no period presets any more (fiscal year only, like AVEÜR).
- EUER Bookings: the total is shown only with an EÜR line chosen; wider columns. EÜR: wider description column,
  notes folded from four entries.
- EUER Account Mapping is named by its account (readable list, form and links) and sorted by account; a patch
  renames existing entries. The EUER Settings texts name both VAT reports; the tax kind help lists the Kennzahlen.
- Workspace: workflow hint, comma fixed, USt-Voranmeldung before USt-Jahreserklärung, shorter tile labels.

### Fixed

- USt-Voranmeldung and USt-Jahreserklärung no longer render as a collapsible tree (no Set Level button).
- USt-Voranmeldung: the Kz 83 card shows "-" with a warning, not a real-looking 0, when the period is no
  month or quarter (the USt-Jahreserklärung does the same for Kz 820 outside a calendar year).
- Dates given in the URL (drill-down, saved link) are kept while the report loads instead of jumping to the
  whole year.

## [0.1.0] - 2026-12-02

First release.

### Added

- App logo and a tile on the apps screen.
- Report *EÜR* (Anlage EÜR) by payment date, with the lines and Kennziffern of the form, section and sum
  rows, filters for company, fiscal year, period (year, quarters, months) and date range, drill-down to the
  bookings behind each line, and a list of warnings.
- Report *EÜR Buchungen*: every booking behind a line (date, voucher, invoice, account, amount).
- Cash-basis engine on the General Ledger: invoice amounts are counted pro rata with each payment, in the
  month of the payment. Handles partial payments, one payment for several invoices and credit notes,
  refunds, Skonto (journal entry or payment deduction), bank fees and exchange differences. Depreciation
  counts at its posting date. Unmapped accounts, payments without invoice, payments on opening invoices and
  journal entries without payment are listed as warnings and never dropped silently.
- DocTypes *EUER Line* (65 shipped lines) and *EUER Account Mapping* (account to line, per company), with
  default mapping for companies on the SKR03 chart of accounts. The defaults are applied once per company;
  `ensure_default_mapping(company, force=True)` adds missing rows again.
- Report *USt-Jahreserklärung* with the Kennzahlen of the form USt 2 A 2024/2025, on Ist or Soll basis, with
  an input for the Vorauszahlungssoll. *EUER Settings* holds the tax accounts (SKR03 defaults), the income
  accounts without VAT and the Soll-Versteuerung switch.
- Report *Anlageverzeichnis (AVEÜR)* from ERPNext assets and their depreciation, with the personal asset
  register (Anlagespiegel). Custom fields *AVEÜR Group* on Asset Category and *Electric / Hybrid Vehicle*
  on Asset.
- Workspace and sidebar "EÜR".
- German translation and a German guide (`docs/anleitung-de.md`).
- CI: ruff and the server test suite on every push and pull request.

### Known limits

- The USt-Jahreserklärung does not cover Kz 877/878 (other § 13b cases) and Kz 157 (0 % supplies). § 13b
  assumes 19 %. Mixed cases on one invoice are split by a simple rule. The Kennzahlen must be compared with
  the WISO / ELSTER form.
- Only SKR03 is mapped by default, SKR04 is not.
- Special depreciation (Sonder-AfA) needs an account 4850 of type Depreciation, mapped to line 34.

[Unreleased]: https://github.com/hotfix/frappe-euer/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/hotfix/frappe-euer/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/hotfix/frappe-euer/releases/tag/v0.1.0
