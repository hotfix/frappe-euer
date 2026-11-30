from euer import defaults, lines


def after_install() -> None:
	lines.sync_lines()
	defaults.ensure_all_companies()


def after_migrate() -> None:
	lines.sync_lines()
	defaults.ensure_all_companies()
