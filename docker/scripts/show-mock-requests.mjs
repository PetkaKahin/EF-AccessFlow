const requestId = process.argv[2] ?? "";
if (!/^AR-\d+$/.test(requestId)) {
    console.error("Usage: make mock-requests REQUEST=AR-00010");
    process.exit(2);
}

const response = await fetch("http://mockserver:1080/mockserver/retrieve?type=REQUEST_RESPONSES", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
        method: "POST",
        path: "/accessflow-demo/service-.*",
        body: { type: "JSON", json: { id: requestId }, matchType: "ONLY_MATCHING_FIELDS" },
    }),
    signal: AbortSignal.timeout(8000),
});
if (!response.ok) {
    throw new Error(`Mock Server returned HTTP ${response.status} while reading the journal.`);
}

const rows = [];
for (const { httpRequest, httpResponse } of await response.json()) {
    const body = httpRequest.body?.json ?? httpRequest.body?.string ?? httpRequest.body;
    const payload = typeof body === "string" ? JSON.parse(body) : body;
    const keyHeader = Object.entries(httpRequest.headers ?? {}).find(([name]) => (
        name.toLowerCase() === "idempotency-key"
    ));
    rows.push({
        service: payload?.service,
        delivery_id: payload?.delivery_id,
        idempotency_key: keyHeader?.[1]?.[0] ?? "—",
        http: httpResponse?.statusCode ?? "—",
    });
}
if (rows.length) {
    console.table(rows);
} else {
    console.log(`No Mock Server requests for ${requestId}.`);
}
