"""The shipped line master (Anlage EÜR), synced from data/euer_lines.json."""

import json
from pathlib import Path

import frappe

DATA_FILE = Path(__file__).parent / "data" / "euer_lines.json"
FIELDS = (
	"line_no",
	"kennziffer",
	"label",
	"section",
	"sort",
	"line_type",
	"counts_in_total",
	"total_sign",
)


def load_lines() -> list[dict]:
	with open(DATA_FILE, encoding="utf-8") as f:
		return json.load(f)


def sync_lines() -> None:
	"""Create missing lines and bring changed ones up to date. Idempotent; lines of the form are
	owned by the app, so differences in the shipped fields are overwritten."""
	for row in load_lines():
		name = row["name"]
		if not frappe.db.exists("EUER Line", name):
			frappe.get_doc({"doctype": "EUER Line", **row}).insert(ignore_permissions=True)
			continue
		current = frappe.db.get_value("EUER Line", name, list(FIELDS), as_dict=True)
		changed = {k: row[k] for k in FIELDS if current[k] != row[k]}
		if changed:
			frappe.db.set_value("EUER Line", name, changed)
