import os
import re
import secrets
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from access_flow import telegram, telegram_delivery


class TestTelegram(IntegrationTestCase):
    def setUp(self):
        suffix = secrets.token_hex(4)
        self.approver = self.make_user(f"approver-{suffix}")
        self.requester = self.make_user(f"requester-{suffix}")
        self.telegram_id = str(secrets.randbelow(10**12) + 10**12)
        self.addCleanup(frappe.set_user, "Administrator")
        delivery = patch.dict(os.environ, {"TELEGRAM_DELIVERY_URL": ""})
        delivery.start()
        self.addCleanup(delivery.stop)

    @staticmethod
    def make_user(label):
        frappe.set_user("Administrator")
        return frappe.get_doc(
            doctype="User", email=f"{label}@example.test",
            first_name=label, send_welcome_email=0,
        ).insert().name

    def issue_link(self, approver=None):
        frappe.set_user("Administrator")
        with patch.dict(os.environ, {"TELEGRAM_BOT_USERNAME": "AccessFlowTestBot"}):
            url = telegram.issue_link(approver or self.approver)["url"]
        return re.search(r"start=af_(.+)$", url)[1]

    def make_request(self):
        name = f"AR-{secrets.randbelow(10**12) + 10**12}"
        frappe.get_doc(
            doctype=telegram.REQUEST, name=name, status="Pending",
            owner=self.requester, approver=self.approver, duration_days=3,
        ).db_insert()
        return name

    def test_only_administrator_can_issue_or_revoke(self):
        frappe.set_user(self.approver)
        with self.assertRaises(frappe.PermissionError):
            telegram.issue_link(self.approver)
        with self.assertRaises(frappe.PermissionError):
            telegram.revoke_link(self.approver)

    def test_replacement_expiry_and_single_use(self):
        obsolete = self.issue_link()
        latest = self.issue_link()
        self.assertFalse(telegram.bind_account(obsolete, self.telegram_id))
        frappe.db.set_value(
            telegram.BINDING, self.approver, "invite_expires_at", add_to_date(now_datetime(), seconds=-1),
        )
        self.assertFalse(telegram.bind_account(latest, self.telegram_id))

        valid = self.issue_link()
        self.assertTrue(telegram.bind_account(valid, self.telegram_id))
        self.assertFalse(telegram.bind_account(valid, str(int(self.telegram_id) + 1)))
        self.assertEqual(frappe.db.get_value(telegram.BINDING, self.approver, "telegram_id"), self.telegram_id)

    def test_unbound_request_and_retry_keep_one_action_token(self):
        request = self.make_request()
        self.assertIsNone(telegram_delivery.claim_notification(request))
        self.assertTrue(telegram.bind_account(self.issue_link(), self.telegram_id))
        lease, _, _, token = telegram_delivery.claim_notification(request)
        self.assertIsNone(telegram_delivery.claim_notification(request))
        frappe.db.set_value(telegram.REQUEST, request, "telegram_retry_at", add_to_date(lease, minutes=-3))
        self.assertEqual(telegram_delivery.claim_notification(request)[3], token)

    def test_only_the_assigned_approver_receives_and_decides_the_request(self):
        request = self.make_request()
        other = self.make_user(f"other-approver-{secrets.token_hex(4)}")
        other_telegram = str(int(self.telegram_id) + 1)
        self.assertTrue(telegram.bind_account(self.issue_link(other), other_telegram))
        self.assertIsNone(telegram_delivery.claim_notification(request))

        self.assertTrue(telegram.bind_account(self.issue_link(), self.telegram_id))
        _, recipient, _, token = telegram_delivery.claim_notification(request)
        self.assertEqual(recipient, self.telegram_id)
        self.assertEqual(telegram.decide_access_request(request, "Approved", token, other_telegram), "forbidden")
        self.assertEqual(telegram.decide_access_request(request, "Approved", token, self.telegram_id), "Approved")

    def test_notification_requires_explicit_acknowledgement(self):
        response = requests.Response()
        with patch.object(telegram_delivery.requests, "post") as post:
            for status, body, expected in (
                (503, b'{"sent":true}', False),
                (200, b'<html>unavailable</html>', False),
                (200, b'{"sent":false}', False),
                (200, b'{"sent":"true"}', False),
                (200, b'{"sent":true}', True),
            ):
                with self.subTest(status=status, body=body):
                    response.status_code = status
                    response._content = body
                    post.return_value = response
                    self.assertIs(
                        telegram_delivery.send_notification("http://activepieces.test/sync", "test-token", {}),
                        expected,
                    )

    def test_notification_recovers_after_activepieces_is_back(self):
        request = self.make_request()
        self.assertTrue(telegram.bind_account(self.issue_link(), self.telegram_id))
        now = now_datetime()
        acknowledgement = requests.Response()
        acknowledgement.status_code = 200
        acknowledgement._content = b'{"sent":true}'

        with (
            patch.object(telegram_delivery, "delivery_settings", return_value=("http://activepieces.test/sync", "test-token")),
            patch.object(telegram_delivery, "now_datetime", return_value=now) as clock,
            patch.object(frappe.db, "commit"),
            patch.object(telegram_delivery, "queue_notification", side_effect=telegram_delivery.deliver_notification),
            patch.object(telegram_delivery.requests, "post",
                         side_effect=(requests.ConnectionError("Activepieces is unavailable"), acknowledgement)) as post,
        ):
            telegram_delivery.queue_pending_notifications(self.approver)
            self.assertEqual(frappe.db.get_value(telegram.REQUEST, request, "status"), "Pending")
            self.assertEqual(frappe.db.get_value(telegram.REQUEST, request, "telegram_delivery_state"), "Retrying")
            self.assertEqual(
                frappe.db.get_value(telegram.REQUEST, request, "telegram_retry_at"),
                add_to_date(now, seconds=30),
            )

            telegram_delivery.queue_pending_notifications(self.approver)
            self.assertEqual(post.call_count, 1)
            clock.return_value = add_to_date(now, seconds=30)
            telegram_delivery.queue_pending_notifications(self.approver)

            self.assertEqual(frappe.db.get_value(telegram.REQUEST, request, "status"), "Pending")
            self.assertEqual(frappe.db.get_value(telegram.REQUEST, request, "telegram_delivery_state"), "Sent")
            self.assertIsNone(frappe.db.get_value(telegram.REQUEST, request, "telegram_retry_at"))
            telegram_delivery.queue_pending_notifications(self.approver)
            self.assertEqual(post.call_count, 2)
            self.assertEqual(post.call_args_list[0].kwargs["json"], post.call_args_list[1].kwargs["json"])

    def test_approval_is_recorded_once_and_revocation_disables_buttons(self):
        request = self.make_request()
        self.assertTrue(telegram.bind_account(self.issue_link(), self.telegram_id))
        token = telegram_delivery.claim_notification(request)[3]
        self.assertEqual(
            telegram.decide_access_request(request, "Approved", token, str(int(self.telegram_id) + 1)), "forbidden",
        )
        self.assertEqual(telegram.decide_access_request(request, "Approved", token, self.telegram_id), "Approved")
        self.assertEqual(
            telegram.decide_access_request(request, "Rejected", token, self.telegram_id), "already_decided",
        )
        record = frappe.db.get_value(telegram.REQUEST, request, ["status", "decision_by", "decision_at"], as_dict=True)
        self.assertEqual(record.status, "Approved")
        self.assertEqual(record.decision_by, self.approver)
        self.assertIsNotNone(record.decision_at)
        self.assertEqual(frappe.db.count("Comment", {"reference_doctype": telegram.REQUEST, "reference_name": request}), 1)

        telegram.revoke_link(self.approver)
        self.assertTrue(telegram.bind_account(self.issue_link(), self.telegram_id))
        self.assertEqual(telegram.decide_access_request(request, "Rejected", token, self.telegram_id), "forbidden")
