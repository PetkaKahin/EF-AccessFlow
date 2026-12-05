import assert from "node:assert/strict";
import { test } from "node:test";
import worker from "../cloudflare/telegram-relay/worker.mjs";

const config = {
    TELEGRAM_BOT_TOKEN: "123456:example-token",
    TELEGRAM_RELAY_SECRET: "a".repeat(64),
    TELEGRAM_RELAY_ADMIN_SECRET: "b".repeat(64),
};

function relay(path, { method = "POST", secret, body = "{}" } = {}) {
    const request = new Request(`https://relay.example.test/${path}`, {
        method,
        headers: secret ? { Authorization: `Bearer ${secret}` } : {},
        body: method === "POST" ? body : undefined,
    });
    return worker.fetch(request, config);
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
