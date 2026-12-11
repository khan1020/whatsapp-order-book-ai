from datetime import datetime

import streamlit as st

from api_client import health

st.set_page_config(
    page_icon=":material/chat:",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.session_state.setdefault("messages", [])
st.session_state.setdefault("thread_id", f"session_{datetime.now().timestamp()}")
st.session_state.setdefault("awaiting_confirm", False)

page = st.navigation(
    [
        st.Page(
            "app_pages/chat.py",
            title="Chat",
            icon=":material/chat:",
            default=True,
        ),
        st.Page(
            "app_pages/dashboard.py",
            title="Dashboard",
            icon=":material/dashboard:",
        ),
        st.Page(
            "app_pages/settings.py",
            title="Settings",
            icon=":material/settings:",
        ),
    ],
    position="top",
)

with st.sidebar:
    st.markdown("### WhatsApp Order Book")
    st.caption("Roman Urdu orders, payment tracking, multi-agent routing.")

    with st.container(horizontal=True, vertical_alignment="center"):
        if st.session_state.get("awaiting_confirm"):
            st.badge("Waiting to save", icon=":material/pending:", color="orange")
        else:
            st.badge("Ready", icon=":material/check_circle:", color="green")

        api_ok, _ = health()
        if api_ok:
            st.badge("API online", icon=":material/cloud_done:", color="green")
        else:
            st.badge("API offline", icon=":material/cloud_off:", color="red")

    if st.button("New chat thread", icon=":material/edit_square:", width="stretch"):
        st.session_state.messages = []
        st.session_state.awaiting_confirm = False
        st.session_state.thread_id = f"session_{datetime.now().timestamp()}"
        st.rerun()

    st.caption("Multi-agent pipeline")
    with st.container(border=True):
        st.markdown(
            ":blue-badge[:material/hub: Supervisor] Routes intent\n\n"
            ":orange-badge[:material/translate: ParsingAgent] Roman Urdu NLP\n\n"
            ":green-badge[:material/account_balance: AccountingAgent] DB & payments\n\n"
            ":violet-badge[:material/help: InquiryAgent] Balances & sales"
        )

page.run()
