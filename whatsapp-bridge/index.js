const {
  default: makeWASocket,
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} = require("@whiskeysockets/baileys");
const { createServer } = require("node:http");
const pino = require("pino");
const qrcode = require("qrcode-terminal");
const QRCode = require("qrcode");

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";
const WEBHOOK_URL = `${API_BASE_URL}/api/webhook/whatsapp`;
const ALLOW_GROUPS = process.env.ALLOW_GROUPS === "true";
const BRIDGE_COMMAND_URL = `${API_BASE_URL}/api/bridge/command`;
const BRIDGE_ACK_URL = `${API_BASE_URL}/api/bridge/ack`;

async function pollBridgeCommand() {
  try {
    const res = await fetch(BRIDGE_COMMAND_URL);
    if (!res.ok) return;
    const data = await res.json();
    if (data.action === "reset") {
      console.log("Reset requested from UI. Clearing auth_info and restarting...");
      const fs = require("fs");
      const path = require("path");
      const authDir = path.resolve(AUTH_DIR);
      if (fs.existsSync(authDir)) {
        fs.rmSync(authDir, { recursive: true, force: true });
      }
      try {
        await fetch(BRIDGE_ACK_URL, { method: "POST" });
      } catch {}
      process.exit(0); // Railway/container restarts automatically; locally user reruns
    }
  } catch (err) {
    // ignore
  }
}
const BRIDGE_STATUS_URL = `${API_BASE_URL}/api/bridge/status`;

async function pushBridgeStatus(status, qr = null, error = null) {
  try {
    await fetch(BRIDGE_STATUS_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, qr, error }),
    });
  } catch (err) {
    console.error("Failed to push bridge status:", err.message);
  }
}
const BRIDGE_UI_PORT = Number.parseInt(process.env.BRIDGE_UI_PORT || "3001", 10);
let bridgeStatus = "Starting";
let qrDataUrl = null;
let lastError = null;
let qrGeneration = 0;

// Cache contact names by JID so outgoing (fromMe) messages resolve the recipient's name
const contactNames = new Map();
const phoneToName = new Map();
const contactNamePriority = new Map();

function cacheContactName(jids, name, priority = 1) {
  for (const jid of jids) {
    if (!jid) continue;
    const phone = jidToPhone(jid);
    for (const key of [jid, phone]) {
      if (priority < (contactNamePriority.get(key) || 0)) continue;
      contactNamePriority.set(key, priority);
      contactNames.set(key, name);
      phoneToName.set(key, name);
    }
  }
}

function cacheContacts(contacts = []) {
  for (const c of contacts) {
    if (c.name) cacheContactName([c.id, c.jid, c.lid], c.name, 3);
    else if (c.notify) cacheContactName([c.id, c.jid, c.lid], c.notify, 2);
    else if (c.verifiedName) cacheContactName([c.id, c.jid, c.lid], c.verifiedName, 1);
  }
}

function contactLookupKeys(messageKey = {}) {
  const ids = [
    messageKey.remoteJid,
    messageKey.participant,
    messageKey.senderPn,
    messageKey.senderLid,
    messageKey.participantPn,
    messageKey.participantLid,
  ].filter(Boolean);
  return [...new Set(ids.flatMap((id) => [id, jidToPhone(id)]))];
}

function resolveContactName(messageKey = {}) {
  for (const key of contactLookupKeys(messageKey)) {
    const name = contactNames.get(key) || phoneToName.get(key);
    if (name) return name;
  }
  return null;
}

function contactPhone(messageKey = {}) {
  const ids = [
    messageKey.senderPn,
    messageKey.participantPn,
    messageKey.remoteJid,
    messageKey.participant,
  ].filter(Boolean);
  const phoneJid = ids.find((id) => id.endsWith("@s.whatsapp.net"));
  return phoneJid ? jidToPhone(phoneJid) : jidToPhone(messageKey.remoteJid || "");
}

const pairingPage = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="referrer" content="no-referrer">
  <title>WhatsApp Order Book - Link device</title>
  <style>
    body { font: 16px system-ui, sans-serif; background: #f3f6f4; color: #17231d; margin: 0; padding: 2rem; }
    main { max-width: 34rem; margin: 2rem auto; padding: 2rem; background: white; border-radius: 1rem; text-align: center; box-shadow: 0 8px 28px #173a2917; }
    h1 { font-size: 1.6rem; } #status { font-weight: 700; color: #176b48; }
    #qr { width: min(100%, 20rem); height: auto; margin: 1rem auto; }
    #qr[hidden] { display: none; } #error { color: #a12c2c; }
  </style>
</head>
<body>
  <main>
    <h1>Link WhatsApp device</h1>
    <p id="status" role="status">Connecting to bridge…</p>
    <img id="qr" alt="WhatsApp device linking QR code" hidden>
    <p id="instructions">Start the bridge and this page will show the QR code when ready.</p>
    <p id="error" role="alert"></p>
  </main>
  <script>
    async function refreshStatus() {
      try {
        const response = await fetch('/api/status', { cache: 'no-store' });
        if (!response.ok) throw new Error('Bridge status request failed.');
        const data = await response.json();
        document.getElementById('status').textContent = data.status;
        const qr = document.getElementById('qr');
        qr.hidden = !data.qr;
        if (data.qr) qr.src = data.qr;
        document.getElementById('instructions').textContent = data.qr
          ? 'On your phone, open WhatsApp → Linked devices → Link a device, then scan this code.'
          : data.status === 'Connected'
            ? 'WhatsApp is linked. Keep the bridge process running to receive messages.'
            : 'Waiting for the bridge to provide a pairing code…';
        document.getElementById('error').textContent = data.error || '';
      } catch (error) {
        document.getElementById('status').textContent = 'Bridge unavailable';
        document.getElementById('error').textContent = error.message;
      }
    }
    refreshStatus();
    setInterval(refreshStatus, 2000);
  </script>
</body>
</html>`;

function startPairingUi(port = BRIDGE_UI_PORT) {
  const server = createServer((req, res) => {
    const path = new URL(req.url || "/", "http://127.0.0.1").pathname;
    const headers = {
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer",
    };

    if (req.method !== "GET") {
      res.writeHead(405, { ...headers, "Content-Type": "text/plain; charset=utf-8" });
      res.end("Method not allowed");
      return;
    }
    if (path === "/api/status") {
      res.writeHead(200, { ...headers, "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ status: bridgeStatus, qr: qrDataUrl, error: lastError }));
      return;
    }
    if (path === "/") {
      res.writeHead(200, {
        ...headers,
        "Content-Security-Policy": "default-src 'self' data:; img-src 'self' data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'",
        "Content-Type": "text/html; charset=utf-8",
      });
      res.end(pairingPage);
      return;
    }
    res.writeHead(404, { ...headers, "Content-Type": "text/plain; charset=utf-8" });
    res.end("Not found");
  });

  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => {
      server.removeListener("error", reject);
      const address = server.address();
      console.log(`Local WhatsApp pairing UI: http://127.0.0.1:${address.port}`);
      resolve(server);
    });
  });
}

function extractText(message) {
  if (!message) return "";
  return (
    message.conversation ||
    message.extendedTextMessage?.text ||
    message.imageMessage?.caption ||
    message.videoMessage?.caption ||
    ""
  ).trim();
}

function jidToPhone(jid = "") {
  return jid.split("@")[0].split(":")[0];
}

async function forwardToWebhook(payload) {
  try {
    const res = await fetch(WEBHOOK_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    console.log(
      `[${payload.from_me ? "OUT" : "IN"}] ${payload.sender_name} (${payload.phone}): "${payload.text}" -> ${data.status} (${data.summary || ""})`
    );
  } catch (err) {
    console.error(`Webhook error (${WEBHOOK_URL}):`, err.message);
  }
}

async function startBridge() {
  const { state, saveCreds } = await useMultiFileAuthState("./auth_info");
  const { version } = await fetchLatestBaileysVersion();

  const sock = makeWASocket({
    version,
    auth: state,
    logger: pino({ level: "silent" }),
    printQRInTerminal: false,
  });

  sock.ev.on("creds.update", saveCreds);

  sock.ev.on("contacts.upsert", cacheContacts);
  sock.ev.on("messaging-history.set", ({ contacts }) => cacheContacts(contacts));

  sock.ev.on("contacts.update", (updates) => {
    for (const c of updates) {
      if (c.name) cacheContactName([c.id, c.jid, c.lid], c.name, 3);
      else if (c.notify) cacheContactName([c.id, c.jid, c.lid], c.notify, 2);
      else if (c.verifiedName) cacheContactName([c.id, c.jid, c.lid], c.verifiedName, 1);
    }
  });

  sock.ev.on("connection.update", ({ connection, lastDisconnect, qr }) => {
    if (qr) {
      const currentQrGeneration = ++qrGeneration;
      bridgeStatus = "Waiting for QR scan";
      lastError = null;
      QRCode.toDataURL(qr, { margin: 2, width: 320 })
        .then((dataUrl) => {
          if (currentQrGeneration === qrGeneration) {
            qrDataUrl = dataUrl;
            pushBridgeStatus("Waiting for QR scan", dataUrl, null);
          }
        })
        .catch((err) => {
          if (currentQrGeneration === qrGeneration) {
            lastError = "Could not generate the pairing QR code.";
            console.error("QR generation failed:", err);
          }
        });
      console.log("\nScan this QR code with WhatsApp -> Linked Devices:\n");
      qrcode.generate(qr, { small: true });
    }
    if (connection === "close") {
      const statusCode = lastDisconnect?.error?.output?.statusCode;
      const shouldReconnect = statusCode !== DisconnectReason.loggedOut;
      qrGeneration += 1;
      bridgeStatus = shouldReconnect ? "Reconnecting" : "Logged out";
      qrDataUrl = null;
      pushBridgeStatus(bridgeStatus, null, shouldReconnect ? null : "Logged out. Restart the bridge to link this device again.");
      console.log(`Connection closed (code ${statusCode}). Reconnecting: ${shouldReconnect}`);
      if (shouldReconnect) {
        setTimeout(startBridge, 3000);
      } else {
        lastError = "Logged out. Restart the bridge to link this device again.";
        console.log("Logged out. Delete ./auth_info and restart to scan a new QR code.");
      }
    } else if (connection === "open") {
      qrGeneration += 1;
      bridgeStatus = "Connected";
      qrDataUrl = null;
      lastError = null;
      pushBridgeStatus("Connected", null, null);
      console.log(`WhatsApp bridge connected! Forwarding messages to ${WEBHOOK_URL}`);
    }
  });

  sock.ev.on("messages.upsert", async ({ messages, type }) => {
    if (type !== "notify") return;

    for (const msg of messages) {
      const jid = msg.key?.remoteJid || "";
      if (!jid || jid === "status@broadcast") continue;
      if (!ALLOW_GROUPS && jid.endsWith("@g.us")) continue;

      const text = extractText(msg.message);
      if (!text) continue;

      const fromMe = Boolean(msg.key.fromMe);
      const phone = contactPhone(msg.key);

      if (!fromMe && msg.pushName) {
        cacheContactName([jid, msg.key.senderPn, msg.key.senderLid], msg.pushName);
      }

      const resolvedName = resolveContactName(msg.key);
      const senderName = fromMe
        ? resolvedName || phone
        : resolvedName || msg.pushName || phone;

      await forwardToWebhook({
        sender_name: senderName,
        phone,
        text,
        from_me: fromMe,
        timestamp: msg.messageTimestamp ? String(msg.messageTimestamp) : null,
      });
    }
  });
}

if (require.main === module) {
  startPairingUi()
    .then(startBridge)
    .catch((err) => {
      console.error("Failed to start WhatsApp bridge:", err);
      process.exit(1);
    });
}

module.exports = {
  startPairingUi,
  cacheContactName,
  cacheContacts,
  resolveContactName,
  contactPhone,
};
