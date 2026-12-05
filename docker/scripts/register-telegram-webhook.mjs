function required(name) {
    const value = process.env[name]?.trim();
    if (!value) {
        throw new Error(`Set ${name} in the Compose environment file.`);
    }
    return value;
}

async function telegram(token, method, parameters = {}) {
    let response;
    try {
        response = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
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
    const token = required("TELEGRAM_BOT_TOKEN");
    const updatesUrl = required("TELEGRAM_UPDATES_URL");
    const secret = required("TELEGRAM_WEBHOOK_SECRET");
    if (!/^\d+:[\w-]+$/.test(token)) {
        throw new Error("TELEGRAM_BOT_TOKEN has an invalid format.");
    }
    if (!/^[\w-]{1,256}$/.test(secret)) {
        throw new Error("TELEGRAM_WEBHOOK_SECRET has an invalid format.");
    }

    const url = URL.parse(updatesUrl);
    if (!url || url.protocol !== "https:" || url.username || url.password
        || !/\/api\/v1\/webhooks\/[\w-]+\/sync$/.test(url.pathname)) {
        throw new Error("TELEGRAM_UPDATES_URL must be the published HTTPS webhook URL ending in /sync.");
    }

    const bot = await telegram(token, "getMe");
    if (bot?.username?.toLowerCase() !== username.toLowerCase()) {
        throw new Error("TELEGRAM_BOT_TOKEN belongs to a different bot.");
    }
    await telegram(token, "setWebhook", {
        url: updatesUrl,
        secret_token: secret,
        allowed_updates: ["message", "callback_query"],
    });
    const webhook = await telegram(token, "getWebhookInfo");
    if (webhook?.url !== updatesUrl) {
        throw new Error("Telegram did not report the configured webhook URL.");
    }
    console.log(`Webhook registered for @${bot.username}.`);
}

try {
    await main();
} catch (error) {
    console.error(error.message);
    process.exitCode = 1;
}
