from uuid import uuid4

import frappe
from frappe.boot import get_app_data, get_module_sidebars
from frappe.tests import IntegrationTestCase


class TestNavigation(IntegrationTestCase):
    def test_desk_tile_and_sidebar_follow_permissions(self):
        frappe.set_user("Administrator")
        self.addCleanup(frappe.set_user, "Administrator")
        cases = [
            ("Administrator", ["Access Request", "Access Request Overview", "Access Service"]),
            (self.make_user("Access Flow Requester"), ["Access Request", "Access Service"]),
            (self.make_user("Access Flow Manager"), ["Access Request Overview"]),
            (self.make_user("Access Flow Integration"), []),
        ]

        for user, expected_links in cases:
            with self.subTest(user=user):
                frappe.set_user(user)
                app = next(app for app in get_app_data() if app["app_name"] == "access_flow")
                self.assertEqual(app["on_apps_screen"], bool(expected_links))
                self.assertEqual([row["link_to"] for row in app["dock"]], ["Access Flow"] if expected_links else [])
                sidebar = get_module_sidebars().get("Access Flow", {})
                self.assertEqual([row["link_to"] for row in sidebar.get("items", [])], expected_links)

    @staticmethod
    def make_user(role):
        return frappe.get_doc(
            doctype="User", email=f"desk-{uuid4().hex}@example.test",
            first_name="Desk Test", send_welcome_email=0, roles=[{"role": role}],
        ).insert().name
