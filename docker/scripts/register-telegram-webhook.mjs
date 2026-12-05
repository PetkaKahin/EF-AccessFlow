function required(name) {
    const value = process.env[name]?.trim();
    if (!value) {
        throw new Error(`Set ${name} in the Compose environment file.`);
    }
    return value;
}

function telegramConnection() {
    const relay = process.env.TELEGRAM_RELAY_URL?.trim();
    if (relay) {
        const url = URL.parse(relay);
        if (!url || url.protocol !== "https:" || url.username || url.password
            || url.pathname !== "/" || url.search || url.hash) {
            throw new Error("TELEGRAM_RELAY_URL must be an HTTPS origin.");
        }
        const secret = required("TELEGRAM_RELAY_ADMIN_SECRET");
        if (!/^[a-f0-9]{64}$/i.test(secret)) {
            throw new Error("TELEGRAM_RELAY_ADMIN_SECRET must contain 64 hexadecimal characters.");
        }
        return { base: url.origin, authorization: `Bearer ${secret}` };
    }

    const token = required("TELEGRAM_BOT_TOKEN");
    if (!/^\d+:[\w-]+$/.test(token)) {
        throw new Error("TELEGRAM_BOT_TOKEN has an invalid format.");
    }
    return { base: `https://api.telegram.org/bot${token}` };
}

async function telegram(connection, method, parameters = {}) {
    let response;
    const headers = { "Content-Type": "application/json" };
    if (connection.authorization) {
        headers.Authorization = connection.authorization;
    }
    try {
        response = await fetch(`${connection.base}/${method}`, {
            method: "POST",
            headers,
            body: JSON.stringify(parameters),
            redirect: "error",
            signal: AbortSignal.timeout(10000),
        });
        const body = await response.json();
        if (response.ok && body.ok === true) {
            return body.result;
        }
    } catch {
        // Avoid exposing the request URL, which contains the token.
    }
    const status = response ? ` (HTTP ${response.status})` : "";
    throw new Error(`Telegram ${method} failed${status}.`);
}

async function main() {
    const username = required("TELEGRAM_BOT_USERNAME").replace(/^@/, "");
    const connection = telegramConnection();
    const check = process.argv[2] === "--check";
    if (check) {
        await verifyBot(connection, username);
        console.log(`Telegram reachable for @${username}.`);
        return;
    }

    const updatesUrl = required("TELEGRAM_UPDATES_URL");
    const secret = required("TELEGRAM_WEBHOOK_SECRET");
    if (!/^[\w-]{1,256}$/.test(secret)) {
        throw new Error("TELEGRAM_WEBHOOK_SECRET has an invalid format.");
    }

    const url = URL.parse(updatesUrl);
    if (!url || url.protocol !== "https:" || url.username || url.password
        || !/\/api\/v1\/webhooks\/[\w-]+\/sync$/.test(url.pathname)) {
        throw new Error("TELEGRAM_UPDATES_URL must be the published HTTPS webhook URL ending in /sync.");
    }

    await verifyBot(connection, username);
    await telegram(connection, "setWebhook", {
        url: updatesUrl,
        secret_token: secret,
        allowed_updates: ["message", "callback_query"],
    });
    const webhook = await telegram(connection, "getWebhookInfo");
    if (webhook?.url !== updatesUrl) {
        throw new Error("Telegram did not report the configured webhook URL.");
    }
    console.log(`Webhook registered for @${username}.`);
}

async function verifyBot(connection, username) {
    const bot = await telegram(connection, "getMe");
    if (bot?.username?.toLowerCase() !== username.toLowerCase()) {
        throw new Error("Telegram returned a different bot username.");
    }
}

try {
    await main();
} catch (error) {
    console.error(error.message);
    process.exitCode = 1;
}
