from datetime import datetime

import streamlit as st

from api_client import API_BASE_URL, health


st.title("Settings", icon=":material/settings:")
st.caption("Backend connection, conversation memory, and multi-agent architecture.")

with st.container(border=True):
    st.subheader("Connect WhatsApp", anchor=False)
    st.markdown(
        "Pair WhatsApp from a terminal on your computer. The QR appears in that terminal "
        "only; it is not shown on this deployed page."
    )
    st.markdown(
        "From the repository root, run these commands, then scan using "
        "**WhatsApp → Linked devices → Link a device**."
    )
    st.caption("Requires Node.js and npm.")
    backend_url = API_BASE_URL.rstrip("/")
    st.caption("Bash")
    st.code(
        'cd whatsapp-bridge\n'
        'npm ci\n'
        f'API_BASE_URL="{backend_url}" npm start',
        language="bash",
    )
    st.caption("Windows PowerShell")
    st.code(
        'Set-Location whatsapp-bridge\n'
        'npm ci\n'
        f'$env:API_BASE_URL="{backend_url}"\n'
        'npm start',
        language="powershell",
    )
    st.caption("The linked-device session is stored locally in `whatsapp-bridge/auth_info/`.")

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
- **WhatsApp bridge:** Local Node.js and Baileys terminal process (`whatsapp-bridge/`)
"""
    )
