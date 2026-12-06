from datetime import datetime
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, get_datetime, get_system_timezone, now_datetime

from access_flow.telegram_delivery import delivery_settings, queue_notification


class AccessRequest(Document):
    def before_insert(self):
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
        self.decision_by = None
        self.decision_at = None
        self.telegram_delivery_state = None
        self.telegram_retry_at = None
        self.telegram_notified_for = None
        self.telegram_action_token = None
        for row in self.services:
            row.demo_delivery_state = None
            row.demo_started_at = None
        self.telegram_action_binding = None

    def after_insert(self):
        if all(delivery_settings()):
            frappe.db.after_commit.add(lambda: queue_notification(self.name))

    def validate(self):
        previous = self.get_doc_before_save()
        decision_fields = ("status", "approver", "decision_by", "decision_at")
        if previous and any(self.get(field) != previous.get(field) for field in decision_fields):
            frappe.throw(_("The approver and decision are assigned by Access Flow."))

        duration_fields = ("duration_type", "duration_days", "access_until")
        if not previous or any(self.get(field) != previous.get(field) for field in duration_fields):
            self.validate_duration()

    def validate_duration(self):
        self.duration_type = self.duration_type or "Days"

        if self.duration_type == "Days":
            if cint(self.duration_days) < 1:
                frappe.throw(_("Access duration must be at least one day."))
            self.access_until = None
        elif self.duration_type == "Until Date and Time":
            try:
                access_until = get_datetime(self.access_until) if self.access_until else None
            except (TypeError, ValueError, OverflowError):
                access_until = None
            if isinstance(access_until, datetime) and access_until.tzinfo is not None:
                access_until = access_until.astimezone(ZoneInfo(get_system_timezone())).replace(tzinfo=None)
            if not isinstance(access_until, datetime) or access_until <= now_datetime():
                frappe.throw(_("Choose an access end date and time in the future."))
            self.access_until = access_until
            self.duration_days = 0
        elif self.duration_type == "Until Manually Revoked":
            self.duration_days = 0
            self.access_until = None
        else:
            frappe.throw(_("Choose a supported access duration."))


def has_permission(doc, ptype=None, **kwargs):
    # Desk requires write permission to show inputs on a new document.
    return ptype != "write" or doc.is_new()
