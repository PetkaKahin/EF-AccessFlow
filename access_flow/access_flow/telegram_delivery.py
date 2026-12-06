from os import getenv
import secrets

import frappe
import requests
from frappe.utils import add_to_date, now_datetime
from redis.exceptions import RedisError

from access_flow.telegram import BINDING, REQUEST


DELIVERY_HEADER = "X-AccessFlow-Delivery-Token"
RETRY_DELAY_SECONDS = 30


def delivery_settings():
    return (
        getenv("TELEGRAM_DELIVERY_URL"),
        getenv("TELEGRAM_DELIVERY_SECRET"),
    )


def queue_notification(request_id):
    if not all(delivery_settings()):
        return
    try:
        frappe.enqueue(
            "access_flow.telegram_delivery.deliver_notification",
            request_id=request_id, job_id=f"access-flow-telegram-{request_id}",
            deduplicate=True, queue="short",
        )
    except RedisError:
        frappe.logger("access_flow").warning("Telegram delivery queue is unavailable.")


def wake_approver(approver):
    if not all(delivery_settings()):
        return
    try:
        frappe.enqueue(
            "access_flow.telegram_delivery.queue_pending_notifications",
            approver=approver, queue="short",
        )
    except RedisError:
        frappe.logger("access_flow").warning("Telegram delivery queue is unavailable.")


def queue_pending_notifications(approver=None):
    if not all(delivery_settings()):
        return
    names = frappe.db.sql(
        """
        SELECT request.name
        FROM `tabAccess Request` request
        JOIN `tabAccess Telegram Binding` binding ON binding.name = request.approver
        JOIN `tabUser` approver ON approver.name = request.approver
        WHERE request.status = 'Pending'
          AND approver.enabled = 1
          AND binding.telegram_id IS NOT NULL AND binding.revision IS NOT NULL
          AND (request.telegram_notified_for IS NULL OR request.telegram_notified_for != binding.revision)
          AND (request.telegram_retry_at IS NULL OR request.telegram_retry_at <= %(now)s)
          AND (%(approver)s IS NULL OR request.approver = %(approver)s)
        ORDER BY request.creation, request.name
        LIMIT 50
        """,
        {"now": now_datetime(), "approver": approver},
        pluck=True,
    )
    for request_id in names:
        queue_notification(request_id)


def deliver_notification(request_id):
    url, secret = delivery_settings()
    if not url or not secret:
        return

    claim = claim_notification(request_id)
    if not claim:
        return
    lease, recipient, revision, token = claim
    request = frappe.get_doc(REQUEST, request_id)
    payload = notification_payload(request, recipient, token)
    frappe.db.commit()

    sent = send_notification(url, secret, payload)
    current_lease = frappe.db.get_value(REQUEST, request_id, "telegram_retry_at", for_update=True)
    if current_lease != lease:
        return
    if sent:
        frappe.db.set_value(REQUEST, request_id, {
            "telegram_notified_for": revision,
            "telegram_retry_at": None,
            "telegram_delivery_state": "Sent",
        }, update_modified=False)
    else:
        frappe.db.set_value(
            REQUEST, request_id, "telegram_retry_at",
            add_to_date(now_datetime(), seconds=RETRY_DELAY_SECONDS), update_modified=False,
        )
        frappe.logger("access_flow").warning("Telegram notification for %s awaits retry.", request_id)


def send_notification(url, secret, payload):
    try:
        response = requests.post(
            url, headers={DELIVERY_HEADER: secret}, json=payload,
            timeout=(5, 25), allow_redirects=False,
        )
        body = response.json() if response.status_code == 200 else None
        return isinstance(body, dict) and body.get("sent") is True
    except (requests.RequestException, ValueError):
        return False


def claim_notification(request_id):
    approver = frappe.db.get_value(REQUEST, request_id, "approver")
    if not approver or not frappe.db.get_value("User", approver, "enabled"):
        return
    binding = frappe.db.get_value(
        BINDING, approver, ["telegram_id", "revision"], for_update=True, as_dict=True,
    )
    if not binding or not binding.telegram_id or not binding.revision:
        return
    request = frappe.db.get_value(
        REQUEST, request_id,
        [
            "status", "telegram_notified_for", "telegram_retry_at",
            "telegram_action_binding", "telegram_action_token",
        ],
        for_update=True, as_dict=True,
    )
    now = now_datetime()
    if (not request or request.status != "Pending" or request.telegram_notified_for == binding.revision
            or (request.telegram_retry_at and request.telegram_retry_at > now)):
        return

    token = request.telegram_action_token if request.telegram_action_binding == binding.revision else None
    token = token or secrets.token_urlsafe(16)
    lease = add_to_date(now, minutes=2)
    frappe.db.set_value(REQUEST, request_id, {
        "telegram_retry_at": lease,
        "telegram_delivery_state": "Retrying",
        "telegram_action_token": token,
        "telegram_action_binding": binding.revision,
    }, update_modified=False)
    return lease, binding.telegram_id, binding.revision, token


def notification_payload(request, recipient, token):
    services = ", ".join(row.service for row in request.services)
    duration = f"{request.duration_days} дн."
    if request.duration_type == "Until Manually Revoked":
        duration = "до ручного отключения"
    elif request.duration_type == "Until Date and Time":
        duration = f"до {request.access_until}"

    return {
        "chat_id": recipient,
        "text": f"Заявка {request.name}\nКому нужен доступ: {request.employee}\nСервисы: {services}\nСрок: {duration}"[:4096],
        "reply_markup": {"inline_keyboard": [[
            {"text": "Согласовать", "callback_data": f"af:a:{request.name}:{token}"},
            {"text": "Отклонить", "callback_data": f"af:r:{request.name}:{token}"},
        ]]},
    }
