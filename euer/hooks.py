app_name = "euer"
app_title = "EÜR"
app_publisher = "hotfix"
app_description = "German cash-basis profit report (Anlage EÜR) for ERPNext"
app_email = "1499166+hotfix@users.noreply.github.com"
app_license = "GPLv3"

required_apps = ["frappe/erpnext"]

add_to_apps_screen = [
	{
		"name": "euer",
		"logo": "/assets/euer/images/logo.png",
		"title": "EÜR",
		"route": "/desk/euer",
		"has_permission": "euer.install.has_app_permission",
	}
]

# shared period / fiscal year filters of the four reports
app_include_js = "/assets/euer/js/euer_filters.js"

# A fresh site (CI) has not been through the setup wizard: run it, so ERPNext's base records exist.
before_tests = "euer.tests.utils.before_tests"

after_install = "euer.install.after_install"
after_migrate = "euer.install.after_migrate"
before_uninstall = "euer.install.before_uninstall"

# The chart of accounts is created in Company.on_update (after after_insert), so map there.
doc_events = {"Company": {"on_update": "euer.defaults.on_company_update"}}
