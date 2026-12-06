from uuid import uuid4

import frappe
from frappe import client
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime


class TestRequestPermissions(IntegrationTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.addCleanup(frappe.set_user, "Administrator")
        self.owner = self.make_user("Access Flow Requester")
        self.other = self.make_user("Access Flow Requester")
        self.integration = self.make_user("Access Flow Integration")
        self.request = self.make_request(self.owner)
        self.foreign_request = self.make_request(self.other)

    @staticmethod
    def make_user(role):
        return frappe.get_doc(
            doctype="User", email=f"permissions-{uuid4().hex}@example.test",
            first_name="Permissions Test", send_welcome_email=0, roles=[{"role": role}],
        ).insert().name

    @staticmethod
    def make_request(owner):
        request = frappe.get_doc(
            doctype="Access Request", name=f"AR-test-{uuid4().hex}",
            owner=owner, creation=now_datetime(), status="Pending",
        )
        request.db_insert()
        return request.name

    def test_requester_reads_only_own_request_and_cannot_change_decision(self):
        frappe.set_user(self.owner)
        self.assertEqual(client.get("Access Request", self.request).name, self.request)
        rows = client.get_list("Access Request", filters={"name": ["in", [self.request, self.foreign_request]]})
        self.assertEqual([row.name for row in rows], [self.request])
        with self.assertRaises(frappe.PermissionError):
            client.get("Access Request", self.foreign_request)
        with self.assertRaises(frappe.PermissionError):
            client.set_value("Access Request", self.request, "status", "Approved")
        self.assertEqual(frappe.db.get_value("Access Request", self.request, "status"), "Pending")

    def test_integration_role_cannot_read_request_directly(self):
        frappe.set_user(self.integration)
        with self.assertRaises(frappe.PermissionError):
            client.get("Access Request", self.request)

    def test_requester_cannot_submit_a_request_assigned_to_themselves(self):
        service = frappe.get_doc(
            doctype="Access Service", service_name=f"Permissions Test {uuid4().hex}", approver=self.owner,
        ).insert()
        frappe.set_user(self.owner)
        frappe.local.lang = "en"
        with self.assertRaisesRegex(frappe.ValidationError, "assigned to yourself"):
            client.insert({
                "doctype": "Access Request",
                "services": [{"service": service.name}],
                "duration_days": 3,
            })
