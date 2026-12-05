import { timingSafeEqual } from "node:crypto";

const SEND_METHODS = new Set(["sendMessage", "answerCallbackQuery", "editMessageReplyMarkup"]);
const ADMIN_METHODS = new Set(["getMe", "setWebhook", "getWebhookInfo"]);
const SECRET_FORMAT = /^[a-f0-9]{64}$/i;
const WEBHOOK_PATH = "/api/v1/webhooks/telegram/sync";
const WEBHOOK_HEADER = "X-Telegram-Bot-Api-Secret-Token";
const WEBHOOK_SECRET_FORMAT = /^[\w-]{1,256}$/;
const ACTIVEPIECES_WEBHOOK_PATH = /^(?:\/Activepieces)?\/api\/v1\/webhooks\/[\w-]+\/sync$/;
const INVALID_CALLBACK_QUERY = "Bad Request: query is too old and response timeout expired or query ID is invalid";
const encoder = new TextEncoder();

function json(body, status = 200) {
    return Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
}

function authenticated(request, secret) {
    const supplied = request.headers.get("Authorization");
    const match = supplied?.match(/^Bearer ([a-f0-9]{64})$/i);
    return Boolean(match && timingSafeEqual(encoder.encode(match[1]), encoder.encode(secret)));
}

async function forwardUpdate(request, env, origin) {
    if (request.method !== "POST") {
        return json({ ok: false, error: "post_required" }, 405);
    }

    const secret = env.TELEGRAM_WEBHOOK_SECRET;
    const upstream = URL.parse(env.TELEGRAM_UPDATES_UPSTREAM_URL ?? "");
    if (!WEBHOOK_SECRET_FORMAT.test(secret ?? "") || !upstream || upstream.protocol !== "https:"
        || upstream.username || upstream.password || upstream.search || upstream.hash
        || upstream.origin === origin || !ACTIVEPIECES_WEBHOOK_PATH.test(upstream.pathname)) {
        return json({ ok: false, error: "webhook_unconfigured" }, 503);
    }

    const supplied = request.headers.get(WEBHOOK_HEADER) ?? "";
    if (!WEBHOOK_SECRET_FORMAT.test(supplied) || supplied.length !== secret.length
        || !timingSafeEqual(encoder.encode(supplied), encoder.encode(secret))) {
        return json({ ok: false, error: "unauthorized" }, 401);
    }

    try {
        const response = await fetch(upstream.href, {
            method: "POST",
            headers: { "Content-Type": "application/json", [WEBHOOK_HEADER]: secret },
            body: await request.text(),
            redirect: "manual",
            signal: AbortSignal.timeout(25000),
        });
        if (response.ok) {
            return json({ ok: true });
        }
    } catch {
        // Leave the update eligible for Telegram to retry.
    }
    return json({ ok: false, error: "webhook_delivery_failed" }, 502);
}

export default {
    async fetch(request, env) {
        const url = new URL(request.url);
        if (request.method === "GET" && url.pathname === "/health") {
            return json({ ok: true });
        }
        if (url.pathname === WEBHOOK_PATH && !url.search) {
            return forwardUpdate(request, env, url.origin);
        }

        const method = url.pathname.slice(1);
        const admin = ADMIN_METHODS.has(method);
        if (url.search || (!admin && !SEND_METHODS.has(method))) {
            return json({ ok: false, error: "unknown_method" }, 404);
        }
        if (request.method !== "POST") {
            return json({ ok: false, error: "post_required" }, 405);
        }
        const accessSecret = admin ? env.TELEGRAM_RELAY_ADMIN_SECRET : env.TELEGRAM_RELAY_SECRET;
        if (!SECRET_FORMAT.test(accessSecret ?? "") || !/^\d+:[\w-]+$/.test(env.TELEGRAM_BOT_TOKEN ?? "")
            || env.TELEGRAM_RELAY_ADMIN_SECRET === env.TELEGRAM_RELAY_SECRET) {
            return json({ ok: false, error: "relay_unconfigured" }, 503);
        }
        if (!authenticated(request, accessSecret)) {
            return json({ ok: false, error: "unauthorized" }, 401);
        }

        let body;
        try {
            body = await request.json();
        } catch {
            return json({ ok: false, error: "invalid_json" }, 400);
        }
        if (!body || typeof body !== "object" || Array.isArray(body)) {
            return json({ ok: false, error: "invalid_json" }, 400);
        }

        try {
            const upstream = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
                redirect: "manual",
                signal: AbortSignal.timeout(8000),
            });
            const result = await upstream.json();
            if (upstream.ok && result.ok === true) {
                return json({ ok: true, result: result.result });
            }
            if (method === "answerCallbackQuery" && upstream.status === 400 && result.ok === false
                && result.error_code === 400 && result.description === INVALID_CALLBACK_QUERY) {
                return json({ ok: true, skipped: "callback_query_expired_or_invalid" });
            }
            const status = upstream.status >= 400 && upstream.status <= 599 ? upstream.status : 502;
            return json({ ok: false, error: "telegram_rejected", error_code: result.error_code }, status);
        } catch {
            return json({ ok: false, error: "telegram_unreachable" }, 502);
        }
    },
};
