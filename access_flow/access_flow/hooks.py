app_name = "access_flow"
app_title = "Access Flow"
app_publisher = "AccessFlow"
app_description = "Access request workflow for ERPNext"

fixtures = [{"dt": "Role", "filters": [["name", "=", "Access Flow Requester"]]}]

has_permission = {
    "Access Request": "access_flow.access_flow.doctype.access_request.access_request.has_permission",
}
