const [service, status] = process.argv.slice(2);
if (!service || !/^[2-5]\d{2}$/.test(status)) {
    console.error("Usage: make mock-response SERVICE=GitLab STATUS=200");
    process.exit(2);
}

// Match urllib.parse.quote(..., safe="") in the ERPNext delivery worker.
const serviceSlug = encodeURIComponent(service).replace(/[!'()*]/g, (character) => (
    "%" + character.charCodeAt(0).toString(16).toUpperCase()
));
const path = `/accessflow-demo/service-${serviceSlug.replaceAll(".", "\\.")}`;
const id = service === "GitLab" ? "accessflow-demo-gitlab" : `accessflow-demo-service-${serviceSlug}`;

const response = await fetch("http://mockserver:1080/mockserver/expectation", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
        id,
        priority: 10,
        httpRequest: { method: "POST", path },
        httpResponse: { statusCode: Number(status) },
    }),
    signal: AbortSignal.timeout(8000),
});
if (!response.ok) {
    throw new Error(`Mock Server returned HTTP ${response.status} while setting the expectation.`);
}
console.log(`${service}: Mock Server → HTTP ${status}`);
