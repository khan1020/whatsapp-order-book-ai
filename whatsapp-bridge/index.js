const {
  default: makeWASocket,
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} = require("@whiskeysockets/baileys");
const pino = require("pino");
const qrcode = require("qrcode-terminal");

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";
const WEBHOOK_URL = `${API_BASE_URL}/api/webhook/whatsapp`;
const ALLOW_GROUPS = process.env.ALLOW_GROUPS === "true";

// Cache contact names by JID so outgoing (fromMe) messages resolve the recipient's name
const contactNames = new Map();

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
      console.log("\nScan this QR code with WhatsApp -> Linked Devices:\n");
      qrcode.generate(qr, { small: true });
    }
    if (connection === "close") {
      const statusCode = lastDisconnect?.error?.output?.statusCode;
      const shouldReconnect = statusCode !== DisconnectReason.loggedOut;
      console.log(`Connection closed (code ${statusCode}). Reconnecting: ${shouldReconnect}`);
      if (shouldReconnect) {
        setTimeout(startBridge, 3000);
      } else {
        console.log("Logged out. Delete ./auth_info and restart to scan a new QR code.");
      }
    } else if (connection === "open") {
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

startBridge().catch((err) => {
  console.error("Failed to start WhatsApp bridge:", err);
  process.exit(1);
});
