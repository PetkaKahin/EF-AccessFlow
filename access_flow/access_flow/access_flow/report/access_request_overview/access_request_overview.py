import frappe
from frappe import _
from frappe.utils import add_days, getdate


def execute(filters=None):
    frappe.only_for(("Access Flow Manager", "System Manager"))
    filters = frappe._dict(filters or {})
    scope = filters.get("scope") or "all"
    if scope not in ("all", "assigned_to_me"):
        frappe.throw(_("Choose a supported request scope."))

    to_date = getdate(filters.get("to_date"))
    from_date = getdate(filters.get("from_date") or add_days(to_date, -29))
    if from_date > to_date:
        frappe.throw(_("From Date must be on or before To Date."))

    data = frappe.db.sql(
        """
        SELECT DATE_FORMAT(creation, '%%Y-%%m') AS period,
            COUNT(CASE WHEN status = 'Pending' THEN 1 END) AS pending,
            COUNT(CASE WHEN status = 'Approved' THEN 1 END) AS approved,
            COUNT(CASE WHEN status = 'Rejected' THEN 1 END) AS rejected,
            SUM(decision_seconds) AS decision_seconds,
            COUNT(decision_seconds) AS decision_count
        FROM (
            SELECT creation, status,
                CASE WHEN status IN ('Approved', 'Rejected') AND decision_at >= creation
                    THEN TIMESTAMPDIFF(SECOND, creation, decision_at)
                END AS decision_seconds
            FROM `tabAccess Request`
            WHERE creation >= %(from_date)s AND creation < %(until)s
                AND (%(approver)s IS NULL OR approver = %(approver)s)
        ) AS requests
        GROUP BY period
        ORDER BY period DESC
        """,
        {
            "from_date": from_date,
            "until": add_days(to_date, 1),
            "approver": frappe.session.user if scope == "assigned_to_me" else None,
        },
        as_dict=True,
    )
    decision_count = sum(row.decision_count for row in data)
    decision_seconds = sum(row.decision_seconds or 0 for row in data)
    for row in data:
        count = row.pop("decision_count")
        seconds = row.pop("decision_seconds")
        row.decision_hours = average_hours(seconds, count)

    duration_label = _("Average Time to Decision (Hours)")
    status_columns = [
        ("pending", _("In Progress"), "Orange"),
        ("approved", _("Approved"), "Green"),
        ("rejected", _("Rejected"), "Red"),
    ]
    columns = [
        {"fieldname": "period", "label": _("Month"), "fieldtype": "Data", "width": 130},
        *[
            {"fieldname": field, "label": label, "fieldtype": "Int", "width": 120}
            for field, label, _indicator in status_columns
        ],
        {"fieldname": "decision_hours", "label": duration_label, "fieldtype": "Float", "width": 250},
    ]
    summary = [
        {
            "value": sum(row[field] for row in data),
            "label": label,
            "indicator": indicator,
            "datatype": "Int",
        }
        for field, label, indicator in status_columns
    ]
    if decision_count:
        summary.append({
            "value": average_hours(decision_seconds, decision_count),
            "label": duration_label,
            "datatype": "Float",
        })
    return columns, data, None, None, summary


def average_hours(seconds, count):
    return round(seconds / (3600 * count), 2) if count else None
