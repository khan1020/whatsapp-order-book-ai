const assert = require("node:assert/strict");
const { after, before, test } = require("node:test");

process.env.BRIDGE_API_TOKEN = "test-bridge-token";
const { printTerminalQr, startStatusServer, validateBackendUrl } = require("./index");

let server;
let baseUrl;

before(async () => {
  server = await startStatusServer(0);
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()));
  });
});

test("QR status requires a valid bearer token", async () => {
  const response = await fetch(`${baseUrl}/api/status`);
  assert.equal(response.status, 401);
  assert.deepEqual(await response.json(), { error: "Unauthorized" });
});

test("authorized QR status returns pairing state", async () => {
  const response = await fetch(`${baseUrl}/api/status`, {
    headers: { Authorization: "Bearer test-bridge-token" },
  });
  assert.equal(response.status, 200);
  const payload = await response.json();
  assert.equal(payload.status, "Starting");
  assert.equal(payload.qr, null);
});

test("public health check does not return the QR", async () => {
  const response = await fetch(`${baseUrl}/health`);
  assert.equal(response.status, 200);
  const payload = await response.json();
  assert.equal(payload.status, "starting");
  assert.equal(Object.hasOwn(payload, "qr"), false);
});

test("terminal QR renderer writes a scannable representation", () => {
  const originalLog = console.log;
  const output = [];
  console.log = (text) => output.push(text);

  try {
    printTerminalQr("test-pairing-payload");
  } finally {
    console.log = originalLog;
  }

  assert.equal(output.length, 1);
  assert.ok(output[0].length > 0);
});

test("Railway bridge rejects an unset or localhost backend URL", () => {
  assert.throws(() => validateBackendUrl("", true), /Set API_BASE_URL/);
  assert.throws(() => validateBackendUrl("http://localhost:8000", true), /localhost/);
  assert.throws(() => validateBackendUrl("http://127.0.0.1:8000", true), /localhost/);
});

test("Railway bridge accepts a deployed backend URL and local mode accepts localhost", () => {
  assert.doesNotThrow(() =>
    validateBackendUrl("https://whatsapp-order-book-ai-production.up.railway.app", true)
  );
  assert.doesNotThrow(() => validateBackendUrl("http://localhost:8000", false));
});
