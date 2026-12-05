import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const directory = process.argv[2];
if (!directory) {
    console.error("Usage: node activepieces/export-telegram-relay.mjs <output-directory>");
    process.exit(1);
}

async function load(name) {
    const url = new URL(`${name}.json`, import.meta.url);
    return JSON.parse(await readFile(url, "utf8"));
}

function useRelay(template, action, httpStep) {
    const { url, ...inputs } = action.settings.input;
    const { pieceName, pieceVersion, actionName } = httpStep.settings;
    action.displayName = "Telegram relay";
    action.valid = false;
    Object.assign(action.settings, {
        pieceName, pieceVersion, actionName,
        input: {
            ...inputs,
            url: `https://replace-me.invalid${url.url}`,
            authType: "BEARER_TOKEN",
            authFields: { token: "" },
        },
    });
    template.pieces = [...new Set(template.pieces.map((piece) =>
        piece === "@activepieces/piece-telegram-bot" ? pieceName : piece))];
}

const notification = await load("access_request_notification");
const updates = await load("telegram_update_handler");
const applyUpdate = updates.flows[0].trigger.nextAction;
useRelay(notification, notification.flows[0].trigger.nextAction, applyUpdate);
useRelay(updates, applyUpdate.nextAction.firstLoopAction, applyUpdate);

await mkdir(directory, { recursive: true });
for (const flow of [notification, updates]) {
    const destination = join(directory, `${flow.name}.relay.json`);
    await writeFile(destination, JSON.stringify(flow, null, 2) + "\n", { flag: "wx" });
    console.log(destination);
}
