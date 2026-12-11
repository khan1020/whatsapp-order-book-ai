import uuid

import streamlit as st

from api_client import chat

SUGGESTIONS = {
    ":green[:material/add_shopping_cart:] Record an order": "Ali ne 2kg sugar li 200 ki, payment pending hai",
    ":orange[:material/pending_actions:] Who is unpaid?": "Show pending orders",
    ":blue[:material/account_balance_wallet:] Customer balance": "How much does Ahmad owe?",
    ":violet[:material/trending_up:] Today's sales": "What is today's sales summary?",
}

AGENT_BADGE = {
    "Supervisor": ("blue", ":material/hub:"),
    "ParsingAgent": ("orange", ":material/translate:"),
    "AccountingAgent": ("green", ":material/account_balance:"),
    "InquiryAgent": ("violet", ":material/help:"),
}


def _append(role: str, content: str, **extra) -> dict:
    message = {
        "id": uuid.uuid4().hex,
        "role": role,
        "content": content,
        **extra,
    }
    st.session_state.messages.append(message)
    return message


def _run_agent(prompt: str, auto_save: bool = False) -> dict:
    result = chat(prompt, st.session_state.thread_id, auto_save=auto_save)
    st.session_state.awaiting_confirm = bool(result.get("needs_confirmation"))
    _append(
        "assistant",
        result.get("response") or "No response",
        agent=result.get("active_agent", "Supervisor"),
        steps=result.get("agent_trace") or [],
        data=result.get("data"),
        needs_confirmation=result.get("needs_confirmation", False),
    )
    return result


def _render_extracted_order(data: dict) -> None:
    items = data.get("items") or []
    if data.get("is_transaction") is False or not items:
        return
    total = sum(float(item.get("price") or 0) for item in items)
    status = str(data.get("payment_status", "PENDING")).upper()
    direction = str(data.get("direction", "RECEIVABLE")).upper()
    badge_color = "green" if status == "PAID" else "red"
    dir_label = "Lena hai (Receivable)" if direction == "RECEIVABLE" else "Dena hai (Payable)"
    dir_color = "blue" if direction == "RECEIVABLE" else "orange"
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**Extracted entry · {data.get('customer_name', 'Unknown')}**")
            st.badge(dir_label, color=dir_color)
            st.badge(status, color=badge_color)
        for item in items:
            st.caption(
                f"{item.get('quantity', '1 pc')} {item.get('item_name', 'Item')} — Rs. {float(item.get('price') or 0):,.0f}"
            )
        st.markdown(f"**Total: Rs. {total:,.0f}**")


st.title("Chat and parse", icon=":material/chat:")
st.caption("Paste a WhatsApp line in Roman Urdu or English, confirm the extracted order, or ask who still owes.")

if not st.session_state.messages:
    with st.container(border=True):
        st.markdown("**Welcome to WhatsApp Order Book**")
        st.caption(
            "The Supervisor automatically routes your message to ParsingAgent, AccountingAgent, or InquiryAgent."
        )

for msg in st.session_state.messages:
    role = msg["role"]
    avatar = ":material/person:" if role == "user" else ":material/smart_toy:"
    with st.chat_message(role, avatar=avatar):
        if role == "assistant":
            agent = msg.get("agent", "Supervisor")
            color, icon = AGENT_BADGE.get(agent, ("gray", ":material/smart_toy:"))
            st.badge(agent, icon=icon, color=color)
            steps = msg.get("steps") or []
            if steps:
                with st.status("Agent routing", type="compact", state="complete"):
                    for step in steps:
                        with st.status(step, type="step", state="complete"):
                            st.caption("Completed")
        st.markdown(msg["content"])
        if role == "assistant" and msg.get("data"):
            _render_extracted_order(msg["data"])
        is_latest = msg["id"] == st.session_state.messages[-1]["id"]
        if (
            role == "assistant"
            and msg.get("needs_confirmation")
            and is_latest
            and st.session_state.awaiting_confirm
        ):
            with st.container(horizontal=True):
                yes = st.button(
                    "Yes, save",
                    key=f"yes_{msg['id']}",
                    type="primary",
                    icon=":material/check:",
                )
                no = st.button(
                    "No, discard",
                    key=f"no_{msg['id']}",
                    icon=":material/close:",
                )
            if yes:
                _append("user", "yes")
                _run_agent("yes")
                st.rerun()
            if no:
                _append("user", "no")
                _run_agent("no")
                st.rerun()

prompt = st.chat_input(
    placeholder="Paste a WhatsApp order or ask a question",
    accept_file=True,
    file_type=["txt"],
    submit_mode="disable",
)

if not st.session_state.messages:
    suggestions = st.empty()
    selected = suggestions.pills(
        "Try asking",
        list(SUGGESTIONS.keys()),
        label_visibility="collapsed",
    )
    if selected:
        prompt = SUGGESTIONS[selected]
    if prompt:
        suggestions.empty()

if prompt:
    if hasattr(prompt, "text"):
        text = (prompt.text or "").strip()
        if prompt.files:
            uploaded = prompt.files[0].read()
            decoded = uploaded.decode("utf-8", errors="ignore")
            text = f"{text}\n{decoded}".strip() if text else decoded.strip()
    else:
        text = str(prompt).strip()

    if text:
        _append("user", text)
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(text)
        with st.chat_message("assistant", avatar=":material/smart_toy:"):
            with st.status(":shimmer[Supervisor routing]", type="compact") as status:
                st.write("Reading message and selecting a specialist agent.")
                result = chat(text, st.session_state.thread_id, auto_save=False)
                for step in result.get("agent_trace") or []:
                    with st.status(step, type="step", state="complete"):
                        st.caption("Completed")
                status.update(label="Agents finished", state="complete")
            agent = result.get("active_agent", "Supervisor")
            color, icon = AGENT_BADGE.get(agent, ("gray", ":material/smart_toy:"))
            st.badge(agent, icon=icon, color=color)
            st.markdown(result.get("response") or "No response")
        st.session_state.awaiting_confirm = bool(result.get("needs_confirmation"))
        _append(
            "assistant",
            result.get("response") or "No response",
            agent=agent,
            steps=result.get("agent_trace") or [],
            data=result.get("data"),
            needs_confirmation=result.get("needs_confirmation", False),
        )
        st.rerun()

with st.expander("Batch import WhatsApp chat export", icon=":material/playlist_add:"):
    st.caption("Paste one order per line. Each valid order is saved directly without confirmation.")
    batch_key = "batch_paste"
    if st.session_state.pop("clear_batch", False):
        st.session_state[batch_key] = ""

    batch_text = st.text_area(
        "Chat log",
        height=130,
        placeholder="Ahmad 2kg atta 150\nBilal 1 liter doodh 120 paid",
        key=batch_key,
    )
    with st.container(horizontal=True, vertical_alignment="center"):
        process = st.button("Process batch", type="primary", icon=":material/playlist_add:")
        clear_paste = st.button("Clear text", icon=":material/backspace:")

    if clear_paste:
        st.session_state.clear_batch = True
        st.rerun()

    if process:
        lines = [line.strip() for line in (batch_text or "").splitlines() if line.strip()]
        if not lines:
            st.warning("Paste at least one line first.", icon=":material/info:")
        else:
            progress = st.progress(0, text="Processing lines...")
            ok_count = 0
            for idx, line in enumerate(lines, start=1):
                _append("user", line)
                res = _run_agent(line, auto_save=True)
                if res.get("ok", True):
                    ok_count += 1
                progress.progress(idx / len(lines), text=f"Processed {idx}/{len(lines)}")
            st.toast(f"Processed {ok_count}/{len(lines)} line(s).", icon=":material/check_circle:")
            st.rerun()
