from os import getenv
from urllib.parse import quote

import frappe
import requests
from frappe import _
from frappe.utils import add_to_date, now_datetime
from redis.exceptions import RedisError


REQUEST = "Access Request"
SERVICE = "Access Request Service"
HEADER = "X-AccessFlow-Demo-Token"
LEASE_SECONDS = 90


def settings():
    return getenv("ACCESSFLOW_DEMO_DELIVERY_URL"), getenv("ACCESSFLOW_DEMO_DELIVERY_SECRET")


def prepare(request_id):
    if not all(settings()):
        return
    for row in frappe.get_all(
        SERVICE, filters={"parent": request_id, "parenttype": REQUEST, "parentfield": "services"}, pluck="name",
    ):
        frappe.db.set_value(SERVICE, row, "demo_delivery_state", "Waiting", update_modified=False)
        frappe.db.after_commit.add(lambda row=row: enqueue(row))


def enqueue(row):
    try:
        frappe.enqueue(
            "access_flow.demo_delivery.deliver", row=row, queue="short",
            job_id=f"access-flow-demo-{row}", deduplicate=True,
        )
    except RedisError:
        frappe.logger("access_flow").warning("Demo delivery queue is unavailable.")


def queue_waiting():
    if not all(settings()):
        return
    rows = frappe.db.sql(
        """
        SELECT service.name
        FROM `tabAccess Request Service` service
        JOIN `tabAccess Request` request ON request.name = service.parent
        WHERE service.parenttype = 'Access Request' AND service.parentfield = 'services'
          AND request.status = 'Approved'
          AND service.demo_delivery_state = 'Waiting'
          AND (service.demo_started_at IS NULL OR service.demo_started_at <= %s)
        ORDER BY service.creation, service.name
        LIMIT 50
        """,
        (add_to_date(now_datetime(), seconds=-LEASE_SECONDS),),
        pluck=True,
    )
    for row in rows:
        enqueue(row)


def locked_service(row):
    return frappe.db.get_value(
        SERVICE, {"name": row, "parenttype": REQUEST, "parentfield": "services"},
        ["parent", "service", "demo_delivery_state", "demo_started_at"],
        for_update=True, as_dict=True,
    )


def set_state(row, state, started_at=None):
    frappe.db.set_value(SERVICE, row, {
        "demo_delivery_state": state, "demo_started_at": started_at,
    }, update_modified=False)


def deliver(row):
    url, secret = settings()
    if not url or not secret:
        return

    service = locked_service(row)
    if not service or service.demo_delivery_state != "Waiting":
        return
    request = frappe.db.get_value(REQUEST, service.parent, [
        "status", "employee", "duration_type", "duration_days", "access_until",
    ], as_dict=True)
    if not request or request.status != "Approved":
        return

    started_at = now_datetime()
    if service.demo_started_at:
        # A previous attempt may have reached Mock Server before the worker stopped.
        if service.demo_started_at <= add_to_date(started_at, seconds=-LEASE_SECONDS):
            set_state(row, "Failed")
        return
    set_state(row, "Waiting", started_at)
    frappe.db.commit()

    payload = {
        "route": f"service-{quote(service.service, safe='')}",
        "payload": {
            "id": service.parent,
            "employee": request.employee,
            "service": service.service,
            "duration_type": request.duration_type,
            "duration_days": request.duration_days,
            "access_until": request.access_until.isoformat() if request.access_until else None,
            "delivery_id": row,
        },
    }
    state = send(url, secret, payload)

    current = locked_service(row)
    if current and current.demo_delivery_state == "Waiting" and current.demo_started_at == started_at:
        set_state(row, state)


def send(url, secret, payload):
    try:
        response = requests.post(
            url, headers={HEADER: secret}, json=payload,
            timeout=(5, 15), allow_redirects=False,
        )
        if response.status_code == 200:
            result = response.json()
            status = result.get("status") if isinstance(result, dict) else None
            if type(status) is int and 200 <= status < 300:
                return "Delivered"
    except (requests.RequestException, ValueError):
        pass
    return "Failed"


@frappe.whitelist(methods=["POST"])
def retry(request_id: str, row: str):
    frappe.only_for("System Manager")
    request = frappe.get_doc(REQUEST, request_id)
    request.check_permission("read")
    service = locked_service(row)
    if (request.status != "Approved" or not service or service.parent != request.name
            or service.demo_delivery_state != "Failed"):
        frappe.throw(_("Only failed deliveries on this approved request can be retried."))
    if not all(settings()):
        frappe.throw(_("Demo delivery is not configured."))
    set_state(row, "Waiting")
    frappe.db.after_commit.add(lambda: enqueue(row))
