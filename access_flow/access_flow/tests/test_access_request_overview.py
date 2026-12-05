from uuid import uuid4

import frappe
from frappe.desk import query_report
from frappe.tests import IntegrationTestCase


REPORT = "Access Request Overview"
FILTERS = {"from_date": "2041-01-31", "to_date": "2041-02-28"}


class TestAccessRequestOverview(IntegrationTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.addCleanup(frappe.set_user, "Administrator")
        self.manager = self.make_user("Access Flow Manager")
        self.requester = self.make_user("Access Flow Requester")

    @staticmethod
    def make_user(role):
        return frappe.get_doc(
            doctype="User",
            email=f"report-{uuid4().hex}@example.test",
            first_name="Report Test",
            send_welcome_email=0,
            roles=[{"role": role}],
        ).insert().name

    @staticmethod
    def make_request(creation, approver, status, decision_at=None):
        frappe.get_doc(
            doctype="Access Request",
            name=f"AR-report-{uuid4().hex}",
            creation=creation,
            approver=approver,
            status=status,
            decision_at=decision_at,
        ).db_insert()

    def test_scopes_and_period_use_creation_and_weight_decision_times(self):
        self.make_request("2041-01-30 23:59:59", self.manager, "Pending")
        self.make_request("2041-01-31 00:00:00", self.manager, "Pending")
        self.make_request("2041-01-31 20:00:00", self.manager, "Approved", "2041-01-31 21:00:00")
        self.make_request("2041-02-01 01:00:00", self.manager, "Approved", "2041-02-01 03:00:00")
        self.make_request("2041-02-28 23:59:59", self.requester, "Rejected", "2041-03-01 05:59:59")
        self.make_request("2041-03-01 00:00:00", self.manager, "Pending")

        frappe.set_user(self.manager)
        self.assertIn('frappe.query_reports["Access Request Overview"]', query_report.get_script(REPORT)["script"])
        whole = query_report.run(REPORT, {**FILTERS, "scope": "all"})
        self.assertEqual(
            whole["result"],
            [
                {"period": "2041-02", "pending": 0, "approved": 1, "rejected": 1, "decision_hours": 4},
                {"period": "2041-01", "pending": 1, "approved": 1, "rejected": 0, "decision_hours": 1},
            ],
        )
        self.assertEqual([item["value"] for item in whole["report_summary"]], [1, 2, 1, 3])

        assigned = query_report.run(REPORT, {**FILTERS, "scope": "assigned_to_me"})
        self.assertEqual([item["value"] for item in assigned["report_summary"]], [1, 2, 0, 1.5])
        self.assertFalse(frappe.has_permission("Access Request", "read"))

    def test_requester_cannot_open_or_run_report(self):
        frappe.set_user(self.requester)
        with self.assertRaises(frappe.PermissionError):
            query_report.get_script(REPORT)
        with self.assertRaises(frappe.PermissionError):
            query_report.run(REPORT, {**FILTERS, "scope": "all"}, user=self.manager)

    def test_reversed_dates_and_unknown_scope_are_rejected(self):
        frappe.set_user(self.manager)
        with self.assertRaises(frappe.ValidationError):
            query_report.run(REPORT, {"from_date": "2041-02-01", "to_date": "2041-01-31"})
        with self.assertRaises(frappe.ValidationError):
            query_report.run(REPORT, {**FILTERS, "scope": "another_user"})
