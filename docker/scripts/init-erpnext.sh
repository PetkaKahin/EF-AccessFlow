#!/usr/bin/env bash
set -euo pipefail

cd /home/frappe/frappe-bench

if [[ ! "${ERPNEXT_SITE}" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; then
    printf 'Invalid ERPNext site name: %s\n' "$ERPNEXT_SITE" >&2
    exit 1
fi

ls -1 apps > sites/apps.txt
bench set-config -g db_host erpnext-db
bench set-config -gp db_port 3306
bench set-config -g redis_cache redis://erpnext-redis-cache:6379
bench set-config -g redis_queue redis://erpnext-redis-queue:6379
bench set-config -g redis_socketio redis://erpnext-redis-queue:6379
bench set-config -gp socketio_port 9000
# AccessFlow recovery jobs run every minute.
bench set-config -gp scheduler_tick_interval 60
if [[ -x /usr/lib/chromium/chromium-headless-shell ]]; then
    bench set-config -g chromium_path /usr/lib/chromium/chromium-headless-shell
fi

if [[ ! -d "sites/$ERPNEXT_SITE" ]]; then
    bench new-site "$ERPNEXT_SITE" --db-root-username root --db-root-password "$DB_ROOT_PASSWORD" \
        --mariadb-user-host-login-scope '%' --admin-password "$ADMIN_PASSWORD" \
        --install-app erpnext --set-default
    bench --site "$ERPNEXT_SITE" execute frappe.client.set_value \
        --args '["Language", "ru", "enabled", 1]' >/dev/null
    bench --site "$ERPNEXT_SITE" enable-scheduler
    bench --site "$ERPNEXT_SITE" clear-cache
else
    apps=$(bench --site "$ERPNEXT_SITE" list-apps --format json)
    if ! env/bin/python -c 'import json, sys; sys.exit("erpnext" not in json.load(sys.stdin)[sys.argv[1]])' "$ERPNEXT_SITE" <<<"$apps"; then
        bench --site "$ERPNEXT_SITE" install-app erpnext
    fi
fi

apps=$(bench --site "$ERPNEXT_SITE" list-apps --format json)
if ! env/bin/python -c 'import json, sys; sys.exit("access_flow" not in json.load(sys.stdin)[sys.argv[1]])' "$ERPNEXT_SITE" <<<"$apps"; then
    bench --site "$ERPNEXT_SITE" install-app access_flow
fi
if [[ "${ERPNEXT_ALLOW_TESTS:-0}" == 1 ]]; then
    bench --site "$ERPNEXT_SITE" set-config -p allow_tests 1
fi
