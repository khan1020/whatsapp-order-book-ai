import base64
import binascii
import io
import os
from datetime import datetime
from pathlib import Path

import requests
import streamlit as st

from api_client import API_BASE_URL, health


def _google_login_configured() -> bool:
    required = (
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "STREAMLIT_AUTH_COOKIE_SECRET",
        "STREAMLIT_AUTH_REDIRECT_URI",
    )
    auth_file = Path(__file__).resolve().parents[1] / ".streamlit" / "secrets.toml"
    return auth_file.is_file() and all(os.getenv(name) for name in required)


def _allowed_pairing_emails() -> set[str]:
    return {
        email.strip().lower()
        for email in os.getenv("PAIRING_ALLOWED_EMAILS", "").split(",")
        if email.strip()
    }


@st.fragment(run_every="2s")
def _render_pairing_qr() -> None:
    bridge_url = os.getenv("BRIDGE_STATUS_URL", "").strip().rstrip("/")
    bridge_token = os.getenv("BRIDGE_API_TOKEN", "")
    if not bridge_url or not bridge_token:
        st.error("WhatsApp bridge is not configured in the Railway service settings.")
        return

    try:
        response = requests.get(
            f"{bridge_url}/api/status",
            headers={"Authorization": f"Bearer {bridge_token}"},
            timeout=8,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        st.error(f"Cannot reach the WhatsApp bridge: {exc}")
        return

    if not isinstance(payload, dict) or not isinstance(payload.get("status"), str):
        st.error("The WhatsApp bridge returned an invalid status response.")
        return

    status = payload["status"]
    if status == "Connected":
        st.success("WhatsApp device connected.", icon=":material/check_circle:")
    elif status == "Logged out":
        st.warning("WhatsApp was logged out. Restart the bridge service to create a new QR.")
    elif status == "Waiting for QR scan":
        st.info("Scan this QR with WhatsApp → Linked devices → Link a device.")
    else:
        st.info(f"WhatsApp bridge status: {status}")

    qr_data_url = payload.get("qr")
    if qr_data_url:
        prefix, separator, encoded = qr_data_url.partition(",")
        if prefix != "data:image/png;base64" or not separator:
            st.error("The bridge returned an invalid QR image.")
            return
        try:
            qr_image = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            st.error(f"Could not read the QR image: {exc}")
            return
        st.image(
            io.BytesIO(qr_image),
            width=320,
            alt="WhatsApp device-linking QR code",
        )

    if payload.get("error"):
        st.warning(payload["error"])


st.title("Settings", icon=":material/settings:")
st.caption("Backend connection, conversation memory, and multi-agent architecture.")

with st.container(border=True):
    st.subheader("Connect WhatsApp", anchor=False)
    st.markdown(
        "Connect the Railway-hosted Baileys bridge. QR access is restricted to approved "
        "Google accounts."
    )
    if not _google_login_configured():
        st.warning("Google sign-in is not configured for this deployment.")
    elif not _allowed_pairing_emails():
        st.warning("No approved pairing account is configured for this deployment.")
    elif not st.user.is_logged_in:
        st.caption("Sign in with the approved Google account to view the pairing QR.")
        if st.button("Sign in with Google", type="primary", key="whatsapp_google_login"):
            st.login("google")
    else:
        email = str(getattr(st.user, "email", "") or "").strip().lower()
        email_verified = bool(getattr(st.user, "email_verified", False))
        if not email_verified or email not in _allowed_pairing_emails():
            st.error("This Google account is not authorized to view the WhatsApp QR.")
        else:
            if st.button("Sign out", key="whatsapp_google_logout"):
                st.logout()
            _render_pairing_qr()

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
- **WhatsApp bridge:** Railway-hosted Node.js and Baileys service (`whatsapp-bridge/`)
"""
    )
