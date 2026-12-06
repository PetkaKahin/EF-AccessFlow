import frappe
from frappe.utils.modules import is_module_visible


def can_open_access_flow():
    if frappe.session.user == "Guest" or not is_module_visible("Access Flow"):
        return False

    if frappe.has_permission("Access Request", "read") or frappe.has_permission("Access Service", "read"):
        return True

    return bool(
        frappe.has_permission("Access Request", "report")
        and frappe.get_cached_doc("Report", "Access Request Overview").is_permitted()
    )
