import frappe

from euer import aveuer, defaults, lines


def ensure_unique_index() -> None:
	"""One mapping per company and account, also for imports that bypass validate."""
	frappe.db.add_unique("EUER Account Mapping", ["company", "account"])


def after_install() -> None:
	ensure_unique_index()
	lines.sync_lines()
	aveuer.ensure_custom_fields()
	defaults.ensure_all_companies()


def after_migrate() -> None:
	ensure_unique_index()
	lines.sync_lines()
	aveuer.ensure_custom_fields()
	# companies that were never initialised only (see defaults.MARKER)
	defaults.ensure_all_companies()


def before_uninstall() -> None:
	aveuer.remove_custom_fields()
	# Uninstall drops the mapping and settings tables. The markers would make a later install
	# skip every company, so they go too.
	frappe.db.delete("DefaultValue", {"defkey": ("in", (defaults.MARKER, defaults.TAX_MARKER))})


def has_app_permission() -> bool:
	"""Apps-screen tile for users who can read GL Entries (the EÜR reports)."""
	return bool(frappe.has_permission("GL Entry", "read"))
