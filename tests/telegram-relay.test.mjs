import assert from "node:assert/strict";
import { test } from "node:test";
import worker from "../cloudflare/telegram-relay/worker.mjs";

const config = {
    TELEGRAM_BOT_TOKEN: "123456:example-token",
    TELEGRAM_RELAY_SECRET: "a".repeat(64),
    TELEGRAM_RELAY_ADMIN_SECRET: "b".repeat(64),
};
const webhookPath = "/api/v1/webhooks/telegram/sync";
const webhookHeader = "X-Telegram-Bot-Api-Secret-Token";
const webhookConfig = {
    ...config,
    TELEGRAM_WEBHOOK_SECRET: "webhook-secret",
    TELEGRAM_UPDATES_UPSTREAM_URL: "https://stand.example.test/Activepieces/api/v1/webhooks/flow-id/sync",
};

function relay(path, { method = "POST", secret, body = "{}" } = {}) {
    const request = new Request(`https://relay.example.test/${path}`, {
        method,
        headers: secret ? { Authorization: `Bearer ${secret}` } : {},
        body: method === "POST" ? body : undefined,
    });
    return worker.fetch(request, config);
}

function webhook({ secret, method = "POST", env = webhookConfig } = {}) {
    const request = new Request(`https://relay.example.test${webhookPath}`, {
        method,
        headers: {
            ...(secret && { [webhookHeader]: secret }),
            Authorization: "credential-not-for-activepieces",
        },
        body: method === "POST" ? '{"update_id":42}' : undefined,
    });
    return worker.fetch(request, env);
}

test("the public health route and rejected requests do not call Telegram", async (t) => {
    const upstream = t.mock.method(globalThis, "fetch", async () => assert.fail());
    assert.equal((await relay("health", { method: "GET" })).status, 200);
    assert.equal((await relay("sendMessage")).status, 401);
    assert.equal((await relay("sendMessage", { method: "GET" })).status, 405);
    assert.equal((await relay("getMe", { secret: config.TELEGRAM_RELAY_SECRET })).status, 401);
    assert.equal((await relay("getWebhookInfo", { secret: config.TELEGRAM_RELAY_SECRET })).status, 401);
    assert.equal((await relay("setWebhook", { secret: config.TELEGRAM_RELAY_SECRET })).status, 401);
    assert.equal((await relay("deleteWebhook", { secret: config.TELEGRAM_RELAY_ADMIN_SECRET })).status, 404);
    assert.equal((await relay("sendMessage", { secret: config.TELEGRAM_RELAY_SECRET, body: "[]" })).status, 400);
    assert.equal(upstream.mock.callCount(), 0);
});

test("authorized delivery forwards JSON only to the fixed Telegram endpoint", async (t) => {
    const payload = { chat_id: 123, text: "Test" };
    t.mock.method(globalThis, "fetch", async (url, options) => {
        assert.equal(url, "https://api.telegram.org/bot123456:example-token/sendMessage");
        assert.equal(options.redirect, "manual");
        assert.deepEqual(options.headers, { "Content-Type": "application/json" });
        assert.deepEqual(JSON.parse(options.body), payload);
        return Response.json({ ok: true, result: { message_id: 42 } });
    });
    const result = await relay("sendMessage", {
        secret: config.TELEGRAM_RELAY_SECRET, body: JSON.stringify(payload),
    });
    assert.equal(result.status, 200);
    assert.deepEqual(await result.json(), { ok: true, result: { message_id: 42 } });
});

test("the administrative credential can discover the bot and register its webhook", async (t) => {
    const seen = [];
    t.mock.method(globalThis, "fetch", async (url) => {
        seen.push(new URL(url).pathname.split("/").at(-1));
        return Response.json({ ok: true, result: true });
    });
    for (const method of ["getMe", "setWebhook", "getWebhookInfo"]) {
        assert.equal((await relay(method, { secret: config.TELEGRAM_RELAY_ADMIN_SECRET })).status, 200);
    }
    assert.deepEqual(seen, ["getMe", "setWebhook", "getWebhookInfo"]);
});

test("upstream failures return status without leaking the upstream URL or request data", async (t) => {
    const upstream = t.mock.method(globalThis, "fetch", async () => {
        return Response.json({ ok: false, description: config.TELEGRAM_BOT_TOKEN, error_code: 429 }, { status: 429 });
    });
    const args = { secret: config.TELEGRAM_RELAY_SECRET };
    const rejected = await relay("sendMessage", args);
    assert.equal(rejected.status, 429);
    assert.deepEqual(await rejected.json(), { ok: false, error: "telegram_rejected", error_code: 429 });
    upstream.mock.mockImplementation(async () => Response.json(
        { ok: true }, { status: 302, headers: { Location: "https://other.example.test/" } },
    ));
    const redirect = await relay("sendMessage", args);
    assert.equal(redirect.status, 502);
    assert.deepEqual(await redirect.json(), { ok: false, error: "telegram_rejected" });
    upstream.mock.mockImplementation(async () => { throw new Error(config.TELEGRAM_BOT_TOKEN); });
    const unavailable = await relay("sendMessage", args);
    assert.equal(unavailable.status, 502);
    assert.deepEqual(await unavailable.json(), { ok: false, error: "telegram_unreachable" });
});

test("only Telegram's expired or invalid callback response is skipped", async (t) => {
    const description = "Bad Request: query is too old and response timeout expired or query ID is invalid";
    const reject = (message) => Response.json(
        { ok: false, error_code: 400, description: message }, { status: 400 },
    );
    const upstream = t.mock.method(globalThis, "fetch", async () => reject(description));
    const args = { secret: config.TELEGRAM_RELAY_SECRET };
    const expired = await relay("answerCallbackQuery", args);
    assert.equal(expired.status, 200);
    assert.deepEqual(await expired.json(), { ok: true, skipped: "callback_query_expired_or_invalid" });

    assert.equal((await relay("editMessageReplyMarkup", args)).status, 400);
    upstream.mock.mockImplementation(async () => reject("Bad Request: MESSAGE_TOO_LONG"));
    const rejected = await relay("answerCallbackQuery", args);
    assert.equal(rejected.status, 400);
    assert.deepEqual(await rejected.json(), { ok: false, error: "telegram_rejected", error_code: 400 });
});

test("the webhook requires its own secret and a fixed HTTPS Activepieces destination", async (t) => {
    const upstream = t.mock.method(globalThis, "fetch", async () => assert.fail());
    const secret = webhookConfig.TELEGRAM_WEBHOOK_SECRET;
    assert.equal((await webhook({ method: "GET" })).status, 405);
    assert.equal((await webhook()).status, 401);
    assert.equal((await webhook({ secret: config.TELEGRAM_RELAY_ADMIN_SECRET })).status, 401);
    assert.equal((await webhook({ secret, env: config })).status, 503);
    for (const url of ["https://stand.example.test/", `https://relay.example.test${webhookPath}`]) {
        const env = { ...webhookConfig, TELEGRAM_UPDATES_UPSTREAM_URL: url };
        assert.equal((await webhook({ secret, env })).status, 503);
    }
    assert.equal(upstream.mock.callCount(), 0);
});

test("the webhook forwards the update and its secret without copying other headers", async (t) => {
    const secret = webhookConfig.TELEGRAM_WEBHOOK_SECRET;
    const upstream = t.mock.method(globalThis, "fetch", async (url, options) => {
        assert.equal(url, webhookConfig.TELEGRAM_UPDATES_UPSTREAM_URL);
        assert.equal(options.method, "POST");
        assert.equal(options.redirect, "manual");
        assert.deepEqual(options.headers, { "Content-Type": "application/json", [webhookHeader]: secret });
        assert.equal(options.body, '{"update_id":42}');
        return Response.json({ internal: "not returned to Telegram" });
    });
    const response = await webhook({ secret });
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { ok: true });
    assert.equal(upstream.mock.callCount(), 1);
});

test("the webhook leaves failed deliveries eligible for Telegram to retry", async (t) => {
    const upstream = t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 503 }));
    const secret = webhookConfig.TELEGRAM_WEBHOOK_SECRET;
    assert.equal((await webhook({ secret })).status, 502);
    upstream.mock.mockImplementation(async () => Response.redirect("https://other.example.test/"));
    assert.equal((await webhook({ secret })).status, 502);
    upstream.mock.mockImplementation(async () => { throw new Error("network timeout"); });
    assert.equal((await webhook({ secret })).status, 502);
    assert.equal(upstream.mock.callCount(), 3);
    upstream.mock.mockImplementation(async (_url, options) => {
        assert.equal(options.body, '{"update_id":42}');
        return Response.json({ ok: true });
    });
    const recovered = await webhook({ secret });
    assert.equal(recovered.status, 200);
    assert.deepEqual(await recovered.json(), { ok: true });
    assert.equal(upstream.mock.callCount(), 4);
});
