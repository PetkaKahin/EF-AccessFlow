app_name = "access_flow"
app_title = "Access Flow"
app_publisher = "AccessFlow"
app_description = "Access request workflow for ERPNext"

fixtures = [
    {"dt": "Role", "filters": [["name", "in", [
        "Access Flow Requester", "Access Flow Integration", "Access Flow Manager",
    ]]]},
]

doctype_js = {"User": "public/js/user.js"}

scheduler_events = {"cron": {"* * * * *": [
    "access_flow.telegram_delivery.queue_pending_notifications",
    "access_flow.demo_delivery.queue_waiting",
]}}

has_permission = {
    "Access Request": "access_flow.access_flow.doctype.access_request.access_request.has_permission",
}
