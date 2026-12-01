import json
import os
import re
import time
import unittest
import uuid
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = build_opener(NoRedirect())
DEFAULT_FIXTURE = Path(__file__).with_name("delivery.example.json")


def required_env(name):
    value = os.environ.get(name)
    if not value:
        raise ValueError(f"Set {name} before running the delivery tests.")
    return value


def request_json(url, method, body, *, target, headers=None, timeout=5):
    request = Request(
        url,
        method=method,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with HTTP.open(request, timeout=timeout) as response:
            return response.status, response.read()
    except HTTPError as error:
        with error:
            return error.code, b""
    except (OSError, HTTPException) as error:
        raise AssertionError(
            f"{target}: {method} did not complete ({type(error).__name__})"
        ) from None


def render(value, **variables):
    if isinstance(value, dict):
        return {key: render(item, **variables) for key, item in value.items()}
    if isinstance(value, list):
        return [render(item, **variables) for item in value]
    if isinstance(value, str) and value.startswith("$"):
        return variables.get(value[1:], value)
    return value


def recorded_payload(request):
    body = request.get("body")
    if isinstance(body, dict):
        body = body.get("json", body.get("string", body))
    return json.loads(body) if isinstance(body, str) else body


class DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flow_url = required_env("ACCESSFLOW_DELIVERY_URL")
        cls.mock_url = required_env("ACCESSFLOW_MOCK_SERVER_URL").rstrip("/")
        cls.flow_headers = json.loads(os.environ.get("ACCESSFLOW_DELIVERY_HEADERS", "{}"))
        if not isinstance(cls.flow_headers, dict) or not all(
            isinstance(value, str) for value in cls.flow_headers.values()
        ):
            raise ValueError("ACCESSFLOW_DELIVERY_HEADERS must be a JSON object of strings.")

        fixture_path = Path(os.environ.get("ACCESSFLOW_DELIVERY_FIXTURE", DEFAULT_FIXTURE))
        cls.fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        cls.routes = cls.fixture["routes"]
        prefix = cls.fixture["route_prefix"]
        if not re.fullmatch(r"/[a-zA-Z0-9_/-]+", prefix) or prefix.endswith("/"):
            raise ValueError("route_prefix must be a dedicated path without a trailing slash.")
        if len(cls.routes) != 2 or len(set(cls.routes.values())) != 2 or any(
            not path.startswith(prefix + "/") for path in cls.routes.values()
        ):
            raise ValueError("Configure two distinct receiver paths under route_prefix.")
        cls.capture = {"path": re.escape(prefix) + "/.*"}

    def setUp(self):
        self.mock("clear", self.capture)
        self.addCleanup(self.mock, "clear?type=expectations", self.capture)

    def mock(self, operation, body):
        status, response = request_json(
            f"{self.mock_url}/mockserver/{operation}", "PUT", body, target="Mock Server"
        )
        self.assertIn(status, range(200, 300), f"Mock Server {operation}: HTTP {status}")
        return response

    def verify_delivery(self, responses, expected_states):
        request_id = f"AR-TEST-{uuid.uuid4().hex[:12]}"
        for service, response in responses.items():
            self.mock("expectation", {
                "httpRequest": {"method": "POST", "path": self.routes[service]},
                "httpResponse": response,
            })

        payload = render(self.fixture["event"], request_id=request_id, services=list(responses))
        status, body = request_json(
            self.flow_url, "POST", payload, target="Activepieces delivery flow",
            headers=self.flow_headers, timeout=30,
        )
        self.assertIn(status, range(200, 300), f"Activepieces webhook: HTTP {status}")
        try:
            result = json.loads(body)
        except ValueError:
            self.fail("Activepieces must return JSON from the synchronous webhook.")
        self.assertIsInstance(result, dict)
        self.assertEqual(result.get("deliveries"), expected_states)

        expected_paths = {self.routes[service]: service for service in responses}
        deadline = time.monotonic() + 3
        while True:
            requests = json.loads(self.mock("retrieve?type=REQUESTS", self.capture))
            seen_paths = {request["path"] for request in requests}
            if expected_paths.keys() <= seen_paths or time.monotonic() >= deadline:
                break
            time.sleep(0.1)

        self.assertEqual(seen_paths, set(expected_paths), "Mock Server recipient paths")
        for request in requests:
            service = expected_paths[request["path"]]
            with self.subTest(service=service):
                self.assertEqual(request["method"], "POST")
                body = recorded_payload(request)
                self.assertIsInstance(body, dict, "Outbound request must contain a JSON object")
                expected_body = render(
                    self.fixture["recipient_body"], request_id=request_id, service=service
                )
                self.assertEqual(
                    {key: body.get(key) for key in expected_body},
                    expected_body,
                    "Outbound webhook fields",
                )

    def test_selected_service_is_delivered(self):
        service = next(iter(self.routes))
        self.verify_delivery({service: {"statusCode": 200}}, {service: "delivered"})

    def test_failure_is_reported_per_service(self):
        first, second = self.routes
        self.verify_delivery(
            {first: {"statusCode": 403}, second: {"statusCode": 200}},
            {first: "failed", second: "delivered"},
        )

    def test_unavailable_service_is_reported(self):
        service = next(iter(self.routes))
        self.verify_delivery({service: {"statusCode": 503}}, {service: "failed"})

    def test_slow_service_is_reported(self):
        service = next(iter(self.routes))
        self.verify_delivery(
            {service: {"statusCode": 200, "delay": {"timeUnit": "MILLISECONDS", "value": 5000}}},
            {service: "failed"},
        )


if __name__ == "__main__":
    unittest.main()
