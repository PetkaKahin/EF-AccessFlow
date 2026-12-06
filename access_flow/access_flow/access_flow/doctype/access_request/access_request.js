frappe.ui.form.on("Access Request", {
    setup() {
        const field = frappe.meta.get_docfield("Access Request Service", "demo_delivery_state");
        field.formatter = (value) => __(value, null, "Access Request Service");
    },
    refresh(frm) {
        const failed = (frm.doc.services || []).filter(row => row.demo_delivery_state === "Failed");
        if (frm.doc.status !== "Approved" || !failed.length || !frappe.user.has_role("System Manager")) {
            return;
        }
        frm.add_custom_button(__("Retry Demo Delivery"), () => {
            frappe.prompt(
                {
                    fieldname: "service", label: __("Service"), fieldtype: "Select", reqd: 1,
                    options: failed.map(row => ({ value: row.name, label: row.service })),
                },
                async ({ service }) => {
                    await frappe.call({
                        method: "access_flow.demo_delivery.retry",
                        args: { request_id: frm.doc.name, row: service },
                        freeze: true,
                    });
                    await frm.reload_doc();
                },
                __("Retry Demo Delivery"),
            );
        });
    },
});
