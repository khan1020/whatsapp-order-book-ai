const {
  default: makeWASocket,
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} = require("@whiskeysockets/baileys");
const { createServer } = require("node:http");
const { timingSafeEqual } = require("node:crypto");
const pino = require("pino");
const QRCode = require("qrcode");

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";
const WEBHOOK_URL = `${API_BASE_URL}/api/webhook/whatsapp`;
const ALLOW_GROUPS = process.env.ALLOW_GROUPS === "true";
const BRIDGE_PORT = Number.parseInt(process.env.PORT || process.env.BRIDGE_UI_PORT || "3001", 10);
const BRIDGE_API_TOKEN = process.env.BRIDGE_API_TOKEN || "";
const AUTH_DIR = process.env.AUTH_DIR || "./auth_info";
let bridgeStatus = "Starting";
let qrDataUrl = null;
let lastError = null;
let qrGeneration = 0;

const contactNames = new Map();

function hasValidToken(header) {
  const prefix = "Bearer ";
  if (!BRIDGE_API_TOKEN || typeof header !== "string" || !header.startsWith(prefix)) {
    return false;
  }
  const provided = Buffer.from(header.slice(prefix.length));
  const expected = Buffer.from(BRIDGE_API_TOKEN);
  return provided.length === expected.length && timingSafeEqual(provided, expected);
}

function startStatusServer(port = BRIDGE_PORT) {
  if (!BRIDGE_API_TOKEN) {
    throw new Error("BRIDGE_API_TOKEN must be set before starting the bridge.");
  }

  const server = createServer((req, res) => {
    const path = new URL(req.url || "/", "http://localhost").pathname;
    const headers = {
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer",
    };

    if (req.method !== "GET") {
      res.writeHead(405, { ...headers, "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ error: "Method not allowed" }));
      return;
    }

    if (path === "/health") {
      res.writeHead(200, { ...headers, "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ status: bridgeStatus === "Connected" ? "ok" : "starting" }));
      return;
    }

    if (path === "/api/status") {
      if (!hasValidToken(req.headers.authorization)) {
        res.writeHead(401, { ...headers, "Content-Type": "application/json; charset=utf-8" });
        res.end(JSON.stringify({ error: "Unauthorized" }));
        return;
      }
      res.writeHead(200, { ...headers, "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ status: bridgeStatus, qr: qrDataUrl, error: lastError }));
      return;
    }

    res.writeHead(404, { ...headers, "Content-Type": "application/json; charset=utf-8" });
    res.end(JSON.stringify({ error: "Not found" }));
  });

  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "0.0.0.0", () => {
      server.removeListener("error", reject);
      const address = server.address();
      console.log(`Bridge status API listening on port ${address.port}`);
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
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  const { version } = await fetchLatestBaileysVersion();

  const sock = makeWASocket({
    version,
    auth: state,
    logger: pino({ level: "silent" }),
    printQRInTerminal: false,
  });

  sock.ev.on("creds.update", saveCreds);

  sock.ev.on("contacts.upsert", (contacts) => {
    for (const c of contacts) {
      const name = c.notify || c.name || c.verifiedName;
      if (c.id && name) contactNames.set(c.id, name);
    }
  });

  sock.ev.on("contacts.update", (updates) => {
    for (const c of updates) {
      const name = c.notify || c.name || c.verifiedName;
      if (c.id && name) contactNames.set(c.id, name);
    }
  });

  sock.ev.on("connection.update", ({ connection, lastDisconnect, qr }) => {
    if (qr) {
      const currentQrGeneration = ++qrGeneration;
      bridgeStatus = "Waiting for QR scan";
      lastError = null;
      QRCode.toDataURL(qr, { margin: 2, width: 320 })
        .then((dataUrl) => {
          if (currentQrGeneration === qrGeneration) qrDataUrl = dataUrl;
        })
        .catch((err) => {
          if (currentQrGeneration === qrGeneration) {
            lastError = "Could not generate the pairing QR code.";
            console.error("QR generation failed:", err);
          }
        });
    }
    if (connection === "close") {
      const statusCode = lastDisconnect?.error?.output?.statusCode;
      const shouldReconnect = statusCode !== DisconnectReason.loggedOut;
      qrGeneration += 1;
      bridgeStatus = shouldReconnect ? "Reconnecting" : "Logged out";
      qrDataUrl = null;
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
      const phone = jidToPhone(jid);

      if (!fromMe && msg.pushName) {
        contactNames.set(jid, msg.pushName);
      }

      const senderName = fromMe
        ? contactNames.get(jid) || phone
        : msg.pushName || contactNames.get(jid) || phone;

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
  startStatusServer()
    .then(startBridge)
    .catch((err) => {
      console.error("Failed to start WhatsApp bridge:", err);
      process.exit(1);
    });
}

module.exports = { startStatusServer };
