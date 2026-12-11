const assert = require("node:assert/strict");
const { after, before, test } = require("node:test");

process.env.BRIDGE_API_TOKEN = "test-bridge-token";
const { startStatusServer } = require("./index");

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
