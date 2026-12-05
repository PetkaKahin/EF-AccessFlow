#!/bin/sh
set -eu

target=$1
if [ -e "$target" ]; then
    exit 0
fi

umask 077
temp=$(mktemp "$target.XXXXXX")
trap 'rm -f -- "$temp"' EXIT

while IFS= read -r line; do
    case "$line" in
        AP_ENCRYPTION_KEY=)
            secret=$(openssl rand -hex 16)
            printf '%s%s\n' "$line" "$secret"
            ;;
        ERPNEXT_DB_ROOT_PASSWORD=|ERPNEXT_ADMIN_PASSWORD=|AP_POSTGRES_PASSWORD=|AP_JWT_SECRET=|TELEGRAM_WEBHOOK_SECRET=|TELEGRAM_DELIVERY_SECRET=)
            secret=$(openssl rand -hex 32)
            printf '%s%s\n' "$line" "$secret"
            ;;
        *) printf '%s\n' "$line" ;;
    esac
done < env.example > "$temp"

if ln "$temp" "$target" 2>/dev/null; then
    printf 'Created %s\n' "$target"
else
    test -f "$target"
fi
