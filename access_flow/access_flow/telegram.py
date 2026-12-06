from os import getenv
import re
import secrets
from hashlib import sha256

import frappe
from frappe import _
from frappe.utils import add_to_date, escape_html, now_datetime


BINDING = "Access Telegram Binding"
REQUEST = "Access Request"
TELEGRAM_SECRET_HEADER = "X-Telegram-Bot-Api-Secret-Token"
INVITE_PATTERN = r"/start af_([A-Za-z0-9_-]{43})"
CALLBACK_PATTERN = r"af:([ar]):(AR-[0-9]{5,15}):([A-Za-z0-9_-]{22})"
DECISIONS = {"a": "Approved", "r": "Rejected"}


@frappe.whitelist(methods=["POST"])
def issue_link(user: str):
    frappe.only_for("System Manager")
    bot = getenv("TELEGRAM_BOT_USERNAME", "").removeprefix("@")
    if not re.fullmatch(r"[a-zA-Z0-9_]{5,32}", bot):
        frappe.throw(_("Configure the Telegram bot username first."))
    if user == "Guest" or not frappe.db.get_value("User", user, "enabled", for_update=True):
        frappe.throw(_("Choose an enabled ERPNext user as the approver."))

    token = secrets.token_urlsafe(32)
    values = {
        "invite_hash": token_hash(token),
        "invite_expires_at": add_to_date(now_datetime(), minutes=15),
    }
    if frappe.db.exists(BINDING, user):
        frappe.db.set_value(BINDING, user, values)
    else:
        frappe.get_doc(doctype=BINDING, erpnext_user=user, **values).insert(ignore_permissions=True)
    return {"url": f"https://t.me/{bot}?start=af_{token}"}


@frappe.whitelist(methods=["POST"])
def revoke_link(user: str):
    frappe.only_for("System Manager")
    frappe.db.get_value("User", user, "name", for_update=True)
    frappe.db.set_value(BINDING, user, {
        "telegram_id": None,
        "revision": None,
        "invite_hash": None,
        "invite_expires_at": None,
    })


@frappe.whitelist(methods=["POST"])
def apply_update(update: dict):
    frappe.only_for("Access Flow Integration")
    expected = getenv("TELEGRAM_WEBHOOK_SECRET", "")
    supplied = frappe.request.headers.get(TELEGRAM_SECRET_HEADER, "")
    if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
        frappe.throw(_("Invalid Telegram webhook secret."), frappe.PermissionError)

    if callback := update.get("callback_query"):
        commands = handle_callback(callback)
    elif message := update.get("message"):
        commands = handle_message(message)
    else:
        commands = []
    return {"commands": commands}


def token_hash(token):
    return sha256(token.encode()).hexdigest()


def private_sender(sender, chat):
    identity = sender.get("id")
    if (chat.get("type") == "private" and type(identity) is int
            and 0 < identity < 2**52 and identity == chat.get("id") and not sender.get("is_bot")):
        return str(identity)
    return None


def telegram_command(method, **body):
    return {"method": method, "body": body}


def handle_message(message):
    telegram_id = private_sender(message.get("from", {}), message.get("chat", {}))
    if not telegram_id:
        return []
    text = message.get("text", "")
    if not text.startswith("/start"):
        return []

    invite = re.fullmatch(INVITE_PATTERN, text)
    if invite and bind_account(invite[1], telegram_id):
        reply = "Telegram подключён. Ожидающие заявки будут отправлены в этот чат."
    else:
        reply = "Для подключения запросите у администратора ERPNext новую одноразовую ссылку."
    return [telegram_command("sendMessage", chat_id=telegram_id, text=reply)]


def bind_account(token, telegram_id):
    binding = frappe.db.get_value(
        BINDING, {"invite_hash": token_hash(token)}, ["name", "invite_expires_at"],
        for_update=True, as_dict=True,
    )
    if not binding or not binding.invite_expires_at or binding.invite_expires_at <= now_datetime():
        return False
    if not frappe.db.get_value("User", binding.name, "enabled"):
        return False
    linked_user = frappe.db.get_value(BINDING, {"telegram_id": telegram_id}, "name")
    if linked_user and linked_user != binding.name:
        return False

    # The unique column also rejects concurrent bindings of the same identity.
    frappe.db.set_value(BINDING, binding.name, {
        "telegram_id": telegram_id,
        "revision": secrets.token_hex(16),
        "invite_hash": None,
        "invite_expires_at": None,
    })
    if getenv("TELEGRAM_DELIVERY_URL"):
        from access_flow.telegram_delivery import wake_approver

        frappe.db.after_commit.add(lambda: wake_approver(binding.name))
    return True


def handle_callback(callback):
    callback_id = callback.get("id")
    if not callback_id:
        return []
    message = callback.get("message", {})
    telegram_id = private_sender(callback.get("from", {}), message.get("chat", {}))
    action = re.fullmatch(CALLBACK_PATTERN, callback.get("data", ""))
    if telegram_id and action:
        result = decide_access_request(action[2], DECISIONS[action[1]], action[3], telegram_id)
    else:
        result = "forbidden"

    response_text = {
        "Approved": "Заявка согласована.",
        "Rejected": "Заявка отклонена.",
        "already_decided": "Решение по заявке уже принято.",
        "forbidden": "Эта кнопка недоступна для вашей учётной записи.",
    }
    commands = [telegram_command(
        "answerCallbackQuery", callback_query_id=callback_id,
        text=response_text[result], show_alert=result == "forbidden",
    )]
    if result != "forbidden" and message.get("message_id"):
        commands.append(telegram_command(
            "editMessageReplyMarkup", chat_id=telegram_id, message_id=message["message_id"],
            reply_markup={"inline_keyboard": []},
        ))
    return commands


def decide_access_request(request_id, decision, token, telegram_id):
    binding = frappe.db.get_value(
        BINDING, {"telegram_id": telegram_id}, ["name", "revision"],
        for_update=True, as_dict=True,
    )
    if not binding or not frappe.db.get_value("User", binding.name, "enabled"):
        return "forbidden"
    request = frappe.db.get_value(
        REQUEST, request_id,
        ["owner", "approver", "status", "telegram_action_binding", "telegram_action_token"],
        for_update=True, as_dict=True,
    )
    if (not request or binding.name != request.approver or binding.name == request.owner
            or binding.revision != request.telegram_action_binding
            or not request.telegram_action_token
            or not secrets.compare_digest(token, request.telegram_action_token)):
        return "forbidden"
    if request.status != "Pending":
        return "already_decided"

    frappe.db.set_value(REQUEST, request_id, {
        "status": decision,
        "decision_by": binding.name,
        "decision_at": now_datetime(),
    })
    frappe.get_doc(REQUEST, request_id).add_comment(
        "Info", _("Telegram decision {0} by {1}.").format(_(decision), escape_html(binding.name)),
        comment_email=binding.name,
    )
    if decision == "Approved":
        from access_flow.demo_delivery import prepare

        prepare(request_id)
    return decision
