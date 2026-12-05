frappe.query_reports["Access Request Overview"] = {
    filters: [
        {
            fieldname: "scope",
            label: __("Request Scope"),
            fieldtype: "Select",
            options: [
                { value: "all", label: __("All Requests") },
                { value: "assigned_to_me", label: __("Assigned to Me") },
            ],
            default: "all",
            reqd: 1,
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.add_days(frappe.datetime.get_today(), -29),
            reqd: 1,
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
            reqd: 1,
        },
    ],
};
