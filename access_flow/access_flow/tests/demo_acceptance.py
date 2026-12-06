from concurrent.futures import ThreadPoolExecutor
import json
import os
import secrets
import time
import unittest
from urllib.parse import quote

import frappe
import requests

from access_flow import demo_delivery, telegram


class DemoAcceptance(unittest.TestCase):
    def setUp(self):
        if not all(demo_delivery.settings()) or not os.environ.get("TELEGRAM_WEBHOOK_SECRET"):
            self.fail("Configure the local demo flow and Telegram webhook secret before testing.")
        if os.environ.get("TELEGRAM_DELIVERY_URL"):
            self.fail("Use a DEV environment without outgoing Telegram notifications for this test.")
        self.addCleanup(self.cleanup)
        self.records = []
        self.routes = []
        self.expectations = set()
        self.suffix = secrets.token_hex(5)
        self.requester, self.requester_headers = self.make_user("requester", "Access Flow Requester")
        self.approver, self.approver_headers = self.make_user("approver", "Access Flow Manager")
        _, self.integration_headers = self.make_user("integration", "Access Flow Integration")
        _, self.manager_headers = self.make_user("operator", "System Manager")
        self.telegram_id = 10**12 + secrets.randbelow(10**12)
        self.revision = secrets.token_hex(16)
        self.token = secrets.token_urlsafe(16)
        binding = frappe.get_doc(
            doctype=telegram.BINDING, erpnext_user=self.approver,
            telegram_id=str(self.telegram_id), revision=self.revision,
        ).insert()
        self.records.append((binding.doctype, binding.name))
        employee = frappe.get_doc(
            doctype="Employee", name=f"Demo-{self.suffix}", first_name="Demo Acceptance",
        )
        employee.db_insert()
        self.employee = employee.name
        self.records.append((employee.doctype, employee.name))
        frappe.db.commit()

    def make_user(self, label, role):
        key, secret = secrets.token_hex(8), secrets.token_hex(16)
        user = frappe.get_doc(
            doctype="User", email=f"demo-{label}-{self.suffix}@example.test",
            first_name="Demo Acceptance", send_welcome_email=0,
            api_key=key, api_secret=secret, roles=[{"role": role}],
        ).insert()
        self.records.append((user.doctype, user.name))
        return user.name, {"Authorization": f"token {key}:{secret}"}

    def cleanup(self):
        frappe.db.rollback()
        frappe.set_user("Administrator")
        for doctype, name in reversed(self.records):
            frappe.delete_doc(doctype, name, force=True, ignore_missing=True)
        frappe.db.commit()
        for expectation in self.expectations:
            self.mock("clear?type=EXPECTATIONS", {"id": expectation})
        for route in self.routes:
            self.mock("clear?type=LOG", {"path": route})

    def mock(self, operation, body):
        response = requests.put(f"http://mockserver:1080/mockserver/{operation}", json=body, timeout=5)
        self.assertTrue(response.ok, f"Mock Server {operation}: HTTP {response.status_code}")
        return response

    def erp(self, method, path, headers, expected=200, **kwargs):
        response = requests.request(method, f"http://erpnext-frontend:8080/api/{path}", headers=headers,
                                    timeout=10, allow_redirects=False, **kwargs)
        self.assertEqual(response.status_code, expected, f"{method} {path}: {response.text[:300]}")
        return response.json()

    def service(self, label, mock_response):
        name = f"Demo-{label}-{self.suffix}"
        route = f"/accessflow-demo/service-{name}"
        frappe.get_doc(doctype="Access Service", service_name=name, approver=self.approver).insert()
        self.records.append(("Access Service", name))
        self.routes.append(route)
        self.expect(route, mock_response)
        return name, route

    def expect(self, route, mock_response):
        self.install_expectation({
            "id": route.rsplit("/", 1)[-1],
            "priority": 20,
            "httpRequest": {"method": "POST", "path": route},
            "httpResponse": mock_response,
        })

    def install_expectation(self, expectation):
        self.expectations.add(expectation["id"])
        self.mock("expectation", expectation)

    def create_request(self, *services):
        frappe.db.commit()
        data = self.erp("POST", "resource/Access%20Request", self.requester_headers, json={
            "employee": self.employee,
            "duration_type": "Days",
            "duration_days": 3,
            "services": [{"service": service} for service in services],
        })["data"]
        self.records.append(("Access Request", data["name"]))
        frappe.db.set_value("Access Request", data["name"], {
            "telegram_action_binding": self.revision, "telegram_action_token": self.token,
        })
        frappe.db.commit()
        self.assertEqual(data["status"], "Pending")
        return data

    def decision(self, request_id, action, callback_id, *, authorized=True):
        headers = {
            **self.integration_headers,
            telegram.TELEGRAM_SECRET_HEADER: os.environ["TELEGRAM_WEBHOOK_SECRET"] if authorized else "wrong-secret",
        }
        return self.erp("POST", "method/access_flow.telegram.apply_update", headers,
                        expected=200 if authorized else 403, json={"update": {"callback_query": {
                            "id": callback_id,
                            "from": {"id": self.telegram_id},
                            "message": {"chat": {"id": self.telegram_id, "type": "private"}, "message_id": 1},
                            "data": f"af:{action}:{request_id}:{self.token}",
                        }}})

    def wait_for_states(self, request_id, expected):
        deadline = time.monotonic() + 40
        while True:
            doc = self.erp("GET", "resource/Access%20Request/" + quote(request_id), self.requester_headers)["data"]
            states = {row["service"]: row.get("demo_delivery_state") for row in doc["services"]}
            if states == expected:
                return doc
            self.assertLess(time.monotonic(), deadline, f"Delivery states: {states}")
            time.sleep(0.25)

    def recorded(self, route):
        return self.mock("retrieve?type=REQUESTS", {"method": "POST", "path": route}).json()

    @staticmethod
    def recorded_payload(request):
        body = request["body"]
        payload = body.get("json", body.get("string", body)) if isinstance(body, dict) else body
        return json.loads(payload) if isinstance(payload, str) else payload

    def assert_delivery_ids(self, requests, delivery_id):
        for request in requests:
            headers = {name.lower(): values for name, values in request["headers"].items()}
            self.assertEqual(headers.get("idempotency-key"), [delivery_id])
            self.assertEqual(self.recorded_payload(request)["delivery_id"], delivery_id)

    def retry(self, request_id, row, headers, expected=200):
        self.erp("POST", "method/access_flow.demo_delivery.retry", headers,
                 expected=expected, json={"request_id": request_id, "row": row})

    def test_delivery_retry_and_rejection(self):
        jira, jira_route = self.service("Jira", {"statusCode": 200})
        gitlab, gitlab_route = self.service("GitLab", {"statusCode": 503})
        slow, slow_route = self.service("Slow", {
            "statusCode": 200, "delay": {"timeUnit": "MILLISECONDS", "value": 5000},
        })
        request = self.create_request(jira, gitlab, slow)
        rejected = self.create_request(jira)
        document = "resource/Access%20Request/" + quote(request["name"])
        self.erp("GET", document, self.integration_headers, expected=403)
        self.erp("GET", document, self.approver_headers, expected=403)
        report = "method/frappe.desk.query_report.run"
        report_name = "Access Request Overview"
        self.erp("GET", report, self.requester_headers, expected=403, params={"report_name": report_name})
        mine = self.erp("GET", report, self.approver_headers, params={
            "report_name": report_name, "filters": json.dumps({"scope": "assigned_to_me"}),
        })["message"]
        self.assertEqual([item["value"] for item in mine["report_summary"]], [2, 0, 0])
        for route in self.routes:
            self.assertEqual(self.recorded(route), [])

        self.decision(request["name"], "a", "invalid", authorized=False)
        self.decision(rejected["name"], "r", "rejected")
        self.assertEqual(self.wait_for_states(rejected["name"], {jira: None})["status"], "Rejected")
        self.assertEqual(self.recorded(jira_route), [])
        url, _ = demo_delivery.settings()
        response = requests.post(url, json={
            "route": jira_route.split("/")[-1], "payload": {"delivery_id": "unauthorized"},
        }, headers={demo_delivery.HEADER: "wrong"}, timeout=10)
        self.assertFalse(response.ok)
        self.assertEqual(self.recorded(jira_route), [])

        first = self.decision(request["name"], "a", "approved")["message"]["commands"]
        self.assertEqual(first[0]["body"]["text"], "Заявка согласована.")
        replay = self.decision(request["name"], "r", "replayed")["message"]["commands"]
        self.assertEqual(replay[0]["body"]["text"], "Решение по заявке уже принято.")
        doc = self.wait_for_states(request["name"], {jira: "Delivered", gitlab: "Failed", slow: "Failed"})
        self.assertEqual(doc["status"], "Approved")
        self.assertEqual(doc["decision_by"], self.approver)
        self.assertTrue(doc["decision_at"])
        rows = {row["service"]: row["name"] for row in doc["services"]}
        for service, route in ((jira, jira_route), (gitlab, gitlab_route), (slow, slow_route)):
            recorded, = self.recorded(route)
            self.assertEqual(self.recorded_payload(recorded), {
                "id": request["name"], "employee": self.employee, "service": service,
                "duration_type": "Days", "duration_days": 3, "access_until": None,
                "delivery_id": rows[service],
            })

        self.retry(request["name"], rows[gitlab], self.requester_headers, expected=403)
        self.retry(request["name"], rows[jira], self.manager_headers, expected=417)
        self.retry(rejected["name"], rows[gitlab], self.manager_headers, expected=417)
        self.expect(gitlab_route, {"statusCode": 200})
        self.retry(request["name"], rows[gitlab], self.manager_headers)
        after = self.wait_for_states(request["name"], {jira: "Delivered", gitlab: "Delivered", slow: "Failed"})
        for field in ("status", "decision_by", "decision_at"):
            self.assertEqual(doc[field], after[field])
        self.assertEqual([len(self.recorded(route)) for route in self.routes], [1, 2, 1])
        self.assert_delivery_ids(self.recorded(gitlab_route), rows[gitlab])
        frappe.db.rollback()
        self.assertEqual(frappe.db.count("Comment", {
            "reference_doctype": "Access Request", "reference_name": request["name"], "comment_type": "Info",
        }), 1)

    def test_delivery_lost_before_receiver_then_replayed_after_timeout(self):
        service, gateway = self.service("Lost", {"statusCode": 503})
        receiver = f"/accessflow-receiver-test/{self.suffix}"
        self.routes.append(receiver)
        request = self.create_request(service)
        name, delivery_id = request["name"], request["services"][0]["name"]

        self.decision(name, "a", "lost")
        failed = self.wait_for_states(name, {service: "Failed"})
        self.assertEqual(len(self.recorded(gateway)), 1)
        self.assertEqual(self.recorded(receiver), [])

        matcher = {
            "method": "POST", "path": receiver,
            "headers": {"Idempotency-Key": [delivery_id]},
        }
        self.install_expectation({
            "id": f"receiver-applied-{self.suffix}",
            "httpRequest": matcher, "priority": 30, "times": {"remainingTimes": 1},
            "httpResponse": {
                "statusCode": 201, "body": "applied",
                "delay": {"timeUnit": "MILLISECONDS", "value": 5000},
            },
        })
        self.install_expectation({
            "id": f"receiver-duplicate-{self.suffix}",
            "httpRequest": matcher, "priority": 20,
            "httpResponse": {"statusCode": 200, "body": "already applied"},
        })
        self.install_expectation({
            "id": gateway.rsplit("/", 1)[-1],
            "httpRequest": {"method": "POST", "path": gateway}, "priority": 20,
            "httpOverrideForwardedRequest": {"httpRequest": {
                "path": receiver, "headers": {"Host": ["127.0.0.1:1080"]},
            }},
        })

        self.retry(name, delivery_id, self.manager_headers)
        self.wait_for_states(name, {service: "Failed"})
        self.assertEqual(len(self.recorded(receiver)), 1)
        self.retry(name, delivery_id, self.manager_headers)
        delivered = self.wait_for_states(name, {service: "Delivered"})

        for route, attempts in ((gateway, 3), (receiver, 2)):
            recorded = self.recorded(route)
            self.assertEqual(len(recorded), attempts)
            self.assert_delivery_ids(recorded, delivery_id)
            first_payload = self.recorded_payload(recorded[0])
            self.assertTrue(all(self.recorded_payload(attempt) == first_payload for attempt in recorded))
        deadline = time.monotonic() + 8
        while True:
            responses = self.mock("retrieve?type=REQUEST_RESPONSES", matcher).json()
            if len(responses) >= 2 or time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        self.assertCountEqual(
            [row["httpResponse"]["statusCode"] for row in responses], [201, 200],
        )
        self.assertEqual(delivered["status"], "Approved")
        self.assertEqual(delivered["decision_at"], failed["decision_at"])
        frappe.db.rollback()
        self.assertEqual(frappe.db.count("Comment", {
            "reference_doctype": "Access Request", "reference_name": name, "comment_type": "Info",
        }), 1)

    def test_concurrent_decisions_record_one_result(self):
        service, route = self.service("Concurrent", {"statusCode": 200})
        request = self.create_request(service)
        name = request["name"]
        with ThreadPoolExecutor(max_workers=2) as executor:
            approve = executor.submit(self.decision, name, "a", "race-approve")
            reject = executor.submit(self.decision, name, "r", "race-reject")
            replies = {
                action.result()["message"]["commands"][0]["body"]["text"] for action in (approve, reject)
            }
        self.assertIn("Решение по заявке уже принято.", replies)
        decision = "Approved" if "Заявка согласована." in replies else "Rejected"
        state = "Delivered" if decision == "Approved" else None
        self.assertEqual(self.wait_for_states(name, {service: state})["status"], decision)
        self.assertEqual(len(self.recorded(route)), int(decision == "Approved"))
        frappe.db.rollback()
        self.assertEqual(frappe.db.count("Comment", {
            "reference_doctype": "Access Request", "reference_name": name, "comment_type": "Info",
        }), 1)


if __name__ == "__main__":
    frappe.init(site=os.environ.get("ERPNEXT_SITE", "accessflow.localhost"), sites_path=".")
    frappe.connect()
    if not frappe.conf.allow_tests:
        raise SystemExit("Enable allow_tests on the local test site.")
    frappe.set_user("Administrator")
    unittest.main()
