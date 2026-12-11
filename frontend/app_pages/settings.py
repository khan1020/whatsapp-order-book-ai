import os
from datetime import datetime

import streamlit as st

from api_client import API_BASE_URL, health

try:
    BRIDGE_PAIRING_URL = str(st.secrets["BRIDGE_UI_URL"]).strip().rstrip("/")
except Exception:
    BRIDGE_PAIRING_URL = os.getenv("BRIDGE_UI_URL", "http://127.0.0.1:3001").strip().rstrip("/")

if not BRIDGE_PAIRING_URL.startswith(("http://", "https://")):
    BRIDGE_PAIRING_URL = f"http://{BRIDGE_PAIRING_URL}"

st.title("Settings", icon=":material/settings:")
st.caption("Backend connection, conversation memory, and multi-agent architecture.")

with st.container(border=True):
    st.subheader("Connect WhatsApp", anchor=False)
    st.markdown(
        "Link the Baileys bridge to your WhatsApp account. The pairing page runs only on "
        "the computer where the bridge is started; your QR code is not sent to Railway."
    )
    st.markdown(
        """
1. On the computer where you want the bridge to run, open a terminal in the project folder.
2. Start the bridge:
   ```powershell
   cd .\\whatsapp-bridge
   npm install
   $env:API_BASE_URL = "https://whatsapp-order-book-ai-production.up.railway.app"
   npm start
   ```
3. Open the local pairing page below.
4. On your phone, open **WhatsApp → Linked devices → Link a device** and scan the QR code.
5. Leave the bridge terminal running. The page will show **Connected** when linking succeeds.
"""
    )
    st.link_button(
        "Open local QR pairing page",
        f"{BRIDGE_PAIRING_URL}/",
        type="primary",
        width="stretch",
    )
    st.iframe(
        f"{BRIDGE_PAIRING_URL}/",
        height=520,
        alt="WhatsApp QR pairing page with connection status",
    )
    st.caption(
        "If the page is unavailable, first run `npm start` in `whatsapp-bridge`. "
        "The QR and connection status are served on this computer only."
    )

with st.container(border=True):
    st.subheader("API connection", anchor=False)
    st.caption(f"Backend URL: `{API_BASE_URL}`")
    ok, payload = health()
    if ok:
        st.success("Backend connected and healthy.", icon=":material/check_circle:")
        st.json(payload)
    else:
        st.error(f"Cannot connect to backend: {payload}", icon=":material/error:")
    if st.button("Refresh status", icon=":material/refresh:"):
        st.rerun()

with st.container(border=True):
    st.subheader("Conversation memory", anchor=False)
    st.caption(
        f"Active thread `{st.session_state.thread_id}` is sent with every chat request "
        "so the LangGraph MemorySaver checkpointer remembers pending orders."
    )
    if st.button("Clear chat and start a new thread", icon=":material/restart_alt:", type="primary"):
        st.session_state.messages = []
        st.session_state.awaiting_confirm = False
        st.session_state.thread_id = f"session_{datetime.now().timestamp()}"
        st.toast("Started a new memory thread.", icon=":material/check_circle:")
        st.rerun()

with st.container(border=True):
    st.subheader("Multi-agent architecture", anchor=False)
    st.markdown(
        """
- **Frontend:** Streamlit (`Chat`, `Dashboard`, `Settings`)
- **Backend:** FastAPI + LangGraph Supervisor (`MemorySaver` checkpointer)
- **Agents:**
  - `Supervisor` — Routes incoming queries by intent
  - `ParsingAgent` — Extracts Roman Urdu / English orders with LLM or regex fallback
  - `AccountingAgent` — Saves orders, lists pending/all orders, toggles payment status
  - `InquiryAgent` — Answers customer balances and daily sales summaries
- **Database:** SQLite via SQLAlchemy (`backend/sql_app.db`)
- **Cloud database:** Neon PostgreSQL through `DATABASE_URL`
- **WhatsApp bridge:** Local Node.js and Baileys service (`whatsapp-bridge/`)
"""
    )
