import frappe
from frappe import _
from frappe.model.document import Document


class AccessService(Document):
    def validate(self):
        if not frappe.db.get_value("User", self.approver, "enabled") or self.approver == "Guest":
            frappe.throw(_("Choose an enabled ERPNext user as the approver."))
