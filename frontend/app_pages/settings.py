from datetime import datetime

import streamlit as st

import requests

from api_client import API_BASE_URL, health

BRIDGE_PAIRING_URL = "http://127.0.0.1:3001/"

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
    # Display QR code pushed to backend by local bridge
    try:
        resp = requests.get(f"{API_BASE_URL}/api/bridge/status", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            status = data.get("status", "Starting")
            qr = data.get("qr")
            error = data.get("error")
            st.markdown(f"**Bridge Status:** `{status}`")
            if qr:
                st.image(qr, caption="Scan with WhatsApp → Linked devices → Link a device")
            if error:
                st.error(error)
            if status == "Connected":
                st.success("WhatsApp is linked! Keep the bridge running to receive messages.", icon=":material/check_circle:")
                if st.button("Disconnect WhatsApp", type="secondary"):
                    requests.post(f"{API_BASE_URL}/api/bridge/reset", timeout=5)
                    st.success("Reset requested. Restart the bridge to scan a new QR code.")
                    st.rerun()
        else:
            st.warning("Bridge status not available.")
    except Exception:
        st.warning("Cannot reach backend bridge status endpoint.")

    st.link_button(
        "Open pairing page in a new tab (local bridge)",
        BRIDGE_PAIRING_URL,
        width="stretch",
    )
    st.caption(
        "Run `npm start` in `whatsapp-bridge` on your computer. "
        "The QR code is rendered directly above in the dashboard without authentication."
    )

with st.container(border=True):
    st.subheader("API connection", anchor=False)
    st.caption(f"Backend URL: `{API_BASE_URL}`")
    ok, payload = health()
    if ok:
        st.success("Backend connected and healthy.", icon=":material/check_circle:")
        st.json(payload)
        st.markdown(
            f"**Chat provider:** `{payload.get('chat_provider', 'Unknown')}`  \n"
            f"**Private WhatsApp classifier:** `{payload.get('private_classifier', 'Unknown')}`  "
            f"(`{payload.get('private_model', 'qwen2.5:3b')}`)"
        )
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
"""
    )
