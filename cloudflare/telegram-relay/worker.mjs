import { timingSafeEqual } from "node:crypto";

const SEND_METHODS = new Set(["sendMessage", "answerCallbackQuery", "editMessageReplyMarkup"]);
const ADMIN_METHODS = new Set(["getMe", "setWebhook", "getWebhookInfo"]);
const SECRET_FORMAT = /^[a-f0-9]{64}$/i;
const encoder = new TextEncoder();

function json(body, status = 200) {
    return Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
}

function authenticated(request, secret) {
    const supplied = request.headers.get("Authorization");
    const match = supplied?.match(/^Bearer ([a-f0-9]{64})$/i);
    return Boolean(match && timingSafeEqual(encoder.encode(match[1]), encoder.encode(secret)));
}

export default {
    async fetch(request, env) {
        const url = new URL(request.url);
        if (request.method === "GET" && url.pathname === "/health") {
            return json({ ok: true });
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
            const status = upstream.status >= 400 && upstream.status <= 599 ? upstream.status : 502;
            return json({ ok: false, error: "telegram_rejected", error_code: result.error_code }, status);
        } catch {
            return json({ ok: false, error: "telegram_unreachable" }, 502);
        }
    },
};
