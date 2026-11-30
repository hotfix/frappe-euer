import frappe

from euer import defaults, lines


def ensure_unique_index() -> None:
	"""One mapping per company and account, also for imports that bypass validate."""
	frappe.db.add_unique("EUER Account Mapping", ["company", "account"])


def after_install() -> None:
	ensure_unique_index()
	lines.sync_lines()
	defaults.ensure_all_companies()


def after_migrate() -> None:
	ensure_unique_index()
	lines.sync_lines()
	# companies that were never initialised only (see defaults.MARKER)
	defaults.ensure_all_companies()
