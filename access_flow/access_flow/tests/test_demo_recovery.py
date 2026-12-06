from unittest.mock import call, patch
from uuid import uuid4

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from access_flow import demo_delivery


class TestDemoRecovery(IntegrationTestCase):
    def test_interrupted_worker_becomes_a_manual_retry(self):
        request = frappe.get_doc(
            doctype="Access Request", name=f"demo-interrupted-{uuid4().hex}", status="Approved",
        )
        request.db_insert()
        service = request.append("services", {
            "service": "Test service", "demo_delivery_state": "Waiting",
            "demo_started_at": add_to_date(now_datetime(), seconds=-demo_delivery.LEASE_SECONDS - 1),
        })
        service.db_insert()
        with patch.object(demo_delivery, "settings", return_value=("http://activepieces.test/sync", "test-token")):
            with patch.object(demo_delivery, "enqueue") as enqueue:
                demo_delivery.queue_waiting()
                enqueue.assert_any_call(service.name)
            with patch.object(demo_delivery, "send") as send:
                demo_delivery.deliver(service.name)
                send.assert_not_called()
            with patch.object(demo_delivery, "enqueue") as enqueue:
                demo_delivery.queue_waiting()
                self.assertNotIn(call(service.name), enqueue.call_args_list)

        service.reload()
        self.assertEqual(service.demo_delivery_state, "Failed")
        self.assertIsNone(service.demo_started_at)
        self.assertEqual(frappe.db.get_value(request.doctype, request.name, "status"), "Approved")
