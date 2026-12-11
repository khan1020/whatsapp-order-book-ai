const test = require("node:test");
const assert = require("node:assert/strict");
const {
  cacheContactName,
  cacheContacts,
  resolveContactName,
  contactPhone,
} = require("./index");

test("resolves a saved contact name through a WhatsApp LID and phone alias", () => {
  cacheContacts([
    {
      id: "447700900123@s.whatsapp.net",
      lid: "162985788055625@lid",
      name: "Muneeb Saved",
      notify: "Muneeb Profile",
    },
  ]);

  assert.equal(
    resolveContactName({
      remoteJid: "162985788055625@lid",
      senderPn: "447700900123@s.whatsapp.net",
    }),
    "Muneeb Saved",
  );
});

test("uses a phone-number JID instead of a LID for the customer phone", () => {
  assert.equal(
    contactPhone({
      remoteJid: "162985788055625@lid",
      senderPn: "447700900123@s.whatsapp.net",
    }),
    "447700900123",
  );
});

test("uses the profile name when no saved name is available", () => {
  cacheContacts([
    {
      id: "447700900124@s.whatsapp.net",
      notify: "Profile Contact",
    },
  ]);

  assert.equal(
    resolveContactName({ remoteJid: "447700900124@s.whatsapp.net" }),
    "Profile Contact",
  );
});

test("does not replace a saved name with a lower-priority profile name", () => {
  cacheContactName(["447700900125@s.whatsapp.net"], "Saved Contact", 3);
  cacheContactName(["447700900125@s.whatsapp.net"], "Profile Contact", 2);

  assert.equal(
    resolveContactName({ remoteJid: "447700900125@s.whatsapp.net" }),
    "Saved Contact",
  );
});
