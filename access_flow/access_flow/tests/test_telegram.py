import os
import re
import secrets
from unittest.mock import patch

import frappe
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

    def issue_link(self):
        frappe.set_user("Administrator")
        with patch.dict(os.environ, {"TELEGRAM_BOT_USERNAME": "AccessFlowTestBot"}):
            url = telegram.issue_link(self.approver)["url"]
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
