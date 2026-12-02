import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class AccessRequest(Document):
    def before_insert(self):
        if cint(self.duration_days) < 1:
            frappe.throw(_("Access duration must be at least one day."))

        services = [row.service for row in self.services]
        if not services or len(set(services)) != len(services):
            frappe.throw(_("Select one or more services without duplicates."))

        approvers = {
            frappe.db.get_value("Access Service", service, "approver")
            for service in services
        }
        if not all(approvers):
            frappe.throw(_("Each service must have an approver configured by the administrator."))
        if len(approvers) != 1:
            frappe.throw(_("These services have different approvers. Create a separate request for each approver."))

        (approver,) = approvers
        if not frappe.db.get_value("User", approver, "enabled"):
            frappe.throw(_("The service approver is disabled. Contact the administrator."))
        if approver in {self.owner, frappe.session.user}:
            frappe.throw(_("You cannot submit a request assigned to yourself. Contact the administrator."))

        self.approver = approver
        self.status = "Pending"

    def validate(self):
        previous = self.get_doc_before_save()
        if previous and (self.status != previous.status or self.approver != previous.approver):
            frappe.throw(_("The request status and approver are assigned by Access Flow."))
