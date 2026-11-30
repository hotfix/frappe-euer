# Contributing

Thanks for helping to improve EÜR. Bug reports, ideas and pull requests are all welcome.
For bugs and feature requests, please use the
[issue templates](https://github.com/hotfix/frappe-euer/issues/new/choose). For larger changes,
open an issue first so we can agree on the approach before you spend time on it.

## Development setup

You need a Frappe v16 bench with ERPNext v16 (see the
[Frappe installation guide](https://docs.frappe.io/framework/user/en/installation)).

```bash
cd frappe-bench
bench get-app erpnext --branch version-16
bench get-app https://github.com/hotfix/frappe-euer
bench new-site dev.localhost --install-app erpnext
bench --site dev.localhost install-app euer
bench --site dev.localhost set-config allow_tests true
```

To work on your fork, clone it into `apps/euer` instead (or use `bench get-app` with the URL of your fork).

Use a separate development site. The tests create and delete companies, invoices, payments, assets and
journal entries in the years 2020 to 2050, and ERPNext commits while it books depreciation.

## Running the tests

```bash
bench --site dev.localhost run-tests --app euer
```

A single module:

```bash
bench --site dev.localhost run-tests --module euer.tests.test_engine
```

CI runs the same suite on every push and pull request (see `.github/workflows/ci.yml`).

## Code style

The code is checked with [ruff](https://docs.astral.sh/ruff/) 0.17.6, the version used in CI:

```bash
pip install ruff==0.17.6
ruff check .
ruff format --check .
```

Python files are indented with tabs (see `pyproject.toml`).

## Design rules

- The cash-basis engine (`euer/engine.py`) reads the General Ledger only. Reports must not read Payment
  Entries or Journal Entries a second time, otherwise figures get counted twice.
- Nothing may disappear silently. Whatever the engine cannot assign (unmapped accounts, advances without
  invoice, payments on opening invoices, journal entries without payment) must show up as a warning.
- The shipped lines (`euer/data/euer_lines.json`) and the Kennzahlen follow the official forms. Name the form
  and year when you change them, and say how you checked it.
- User data stays untouched. Default mappings and tax accounts are applied once per company and only add
  missing rows.
- Test amounts only. Never use real customer, supplier or bank data in tests or fixtures.

## Translations

German translations live in `euer/locale/de.po`.

- Wrap user-facing strings in `_()` (Python) or `__()` (JavaScript).
- **Never override core msgids.** Do not add a msgid to `de.po` that Frappe or ERPNext already translate;
  that would change the wording in every other app on the site. Use a different source string or a context
  instead. `tests/test_translations.py` checks this.
- After changing strings:

  ```bash
  bench --site dev.localhost generate-pot-file --app euer
  bench --site dev.localhost update-po-files --app euer
  bench compile-po-to-mo --app euer
  ```

## Documentation

If you change behaviour, labels, settings or limits, update `README.md` and the German guide
`docs/anleitung-de.md`.

## Commits and pull requests

- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat: ...`,
  `fix: ...`, `docs: ...`, `test: ...`, `ci: ...`, `chore: ...`. Use the imperative and keep the first line
  short.
- One logical change per pull request, with tests for new behaviour and bug fixes.
- Never commit credentials or personal data, also not in tests or fixtures.

By contributing you agree that your contribution is licensed under the GPLv3, like the rest of the project.
