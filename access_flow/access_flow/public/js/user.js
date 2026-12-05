frappe.ui.form.on("User", {
	refresh(frm) {
		if (frm.is_new() || !frm.doc.enabled || frm.doc.name === "Guest" ||
			!frappe.user.has_role("System Manager")) {
			return;
		}

		frm.add_custom_button(__("Issue Telegram Link"), async () => {
			const { message } = await frappe.call({
				method: "access_flow.telegram.issue_link",
				args: { user: frm.doc.name },
				freeze: true,
			});
			const dialog = new frappe.ui.Dialog({
				title: __("One-time Telegram Link"),
				fields: [{
					fieldname: "link",
					fieldtype: "Data",
					label: __("Link"),
					read_only: 1,
					description: __("Send this link privately to the selected user. It expires in 15 minutes."),
				}],
				primary_action_label: __("Copy"),
				primary_action() {
					frappe.utils.copy_to_clipboard(message.url);
					dialog.hide();
				},
			});
			dialog.show();
			dialog.set_value("link", message.url);
		}, __("Telegram"));

		frm.add_custom_button(__("Revoke Telegram Link"), () => {
			frappe.confirm(__("Disconnect Telegram and invalidate any unused link for this user?"), async () => {
				await frappe.call({
					method: "access_flow.telegram.revoke_link",
					args: { user: frm.doc.name },
					freeze: true,
				});
				frappe.show_alert(__("Telegram link revoked."));
			});
		}, __("Telegram"));
	},
});
