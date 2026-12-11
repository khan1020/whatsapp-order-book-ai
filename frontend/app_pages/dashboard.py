from collections import defaultdict
import re

import pandas as pd
import streamlit as st

from api_client import (
    chat,
    create_order,
    get_orders,
    get_stats,
    get_webhook_events,
    remove_order,
    set_status,
)


def rupees(value) -> str:
    return f"Rs. {float(value or 0):,.0f}"


def _flip_status(order_id: int, key: str) -> None:
    new_status = "PAID" if st.session_state[key] else "PENDING"
    res = set_status(order_id, new_status)
    if not res.get("ok"):
        st.session_state["dashboard_error"] = res.get("message", "Could not update order status.")


with st.container(horizontal=True, vertical_alignment="center"):
    st.title("Order & udhari dashboard", icon=":material/dashboard:")
    live_sync = st.toggle(
        "Live WhatsApp sync (5s)",
        value=True,
        key="live_sync_toggle",
        help="Automatically refresh every 5 seconds to show incoming/outgoing WhatsApp entries.",
    )

st.caption("Real-time receivables (Lena hai), payables (Dena hai), payment analytics, and live WhatsApp feed.")

if err := st.session_state.pop("dashboard_error", None):
    st.error(err, icon=":material/error:")


def _render_live_ledger() -> None:
    stats = get_stats()
    with st.grid(4, gap="medium"):
        st.metric(
            "To receive (Lena hai)",
            rupees(stats.get("total_receivable")),
            border=True,
            height="stretch",
            help="Pending amount others owe you (orders, easy load, udhari).",
        )
        st.metric(
            "To pay (Dena hai)",
            rupees(stats.get("total_payable")),
            border=True,
            height="stretch",
            help="Pending amount you owe others.",
        )
        st.metric(
            "Today's total",
            rupees(stats.get("total_sales_today")),
            border=True,
            height="stretch",
            help="Sum of all entries created today (UTC).",
        )
        st.metric(
            "Unpaid contacts",
            str(stats.get("unpaid_customer_count", 0)),
            border=True,
            height="stretch",
            help="Distinct contacts with at least one pending entry.",
        )

    all_orders = get_orders()

    if all_orders:
        paid_total = sum(
            float(o.get("total_price") or 0) for o in all_orders if o.get("payment_status") == "PAID"
        )
        pending_total = sum(
            float(o.get("total_price") or 0) for o in all_orders if o.get("payment_status") != "PAID"
        )

        customer_totals: dict[str, float] = defaultdict(float)
        for o in all_orders:
            customer_totals[o.get("customer_name", "Unknown")] += float(o.get("total_price") or 0)
        top_customers = sorted(customer_totals.items(), key=lambda x: x[1], reverse=True)[:6]

        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            with st.container(border=True):
                st.markdown("**Payment breakdown**")
                st.caption("Total paid vs pending (Rs.)")
                donut_option = {
                    "tooltip": {"trigger": "item", "formatter": "{b}: Rs. {c} ({d}%)"},
                    "legend": {"bottom": 0},
                    "series": [
                        {
                            "name": "Payment status",
                            "type": "pie",
                            "radius": ["48%", "74%"],
                            "avoidLabelOverlap": True,
                            "label": {"show": False},
                            "data": [
                                {"value": round(paid_total, 2), "name": "Paid"},
                                {"value": round(pending_total, 2), "name": "Pending"},
                            ],
                        }
                    ],
                }
                st.echarts_chart(
                    donut_option,
                    height=230,
                    alt=f"Payment breakdown: Rs. {paid_total:,.0f} paid and Rs. {pending_total:,.0f} pending",
                )

        with chart_col2:
            with st.container(border=True):
                st.markdown("**Top contacts by volume**")
                st.caption("Highest cumulative amount (Rs.)")
                cust_df = pd.DataFrame(
                    [{"customer": name, "amount": round(val, 2)} for name, val in reversed(top_customers)]
                )
                bar_option = {
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": "4%", "right": "8%", "top": "8%", "bottom": "8%", "containLabel": True},
                    "dataset": {"source": cust_df},
                    "xAxis": {"type": "value"},
                    "yAxis": {"type": "category"},
                    "series": [{"type": "bar", "encode": {"x": "amount", "y": "customer"}, "barMaxWidth": 26}],
                }
                st.echarts_chart(
                    bar_option,
                    height=230,
                    alt="Horizontal bar chart of top contacts by total amount in rupees",
                )

    with st.container(horizontal=True, vertical_alignment="bottom"):
        status_filter = st.segmented_control(
            "Status",
            ["all", "PENDING", "PAID"],
            default="all",
            key="order_status_filter",
            bind="query-params",
        )
        direction_filter = st.segmented_control(
            "Direction",
            ["all", "RECEIVABLE", "PAYABLE"],
            default="all",
            key="order_direction_filter",
        )
        view_mode = st.segmented_control(
            "View",
            ["Cards", "Table"],
            default="Cards",
            key="order_view_mode",
        )

    orders = all_orders
    if status_filter not in (None, "all"):
        orders = [o for o in orders if o.get("payment_status") == status_filter]
    if direction_filter not in (None, "all"):
        orders = [o for o in orders if o.get("direction", "RECEIVABLE") == direction_filter]

    st.subheader(f"{len(orders)} entr{'ies' if len(orders) != 1 else 'y'}", anchor=False)

    if not orders:
        st.info("No entries match this filter. Send a WhatsApp message or add one below.", icon=":material/inbox:")
    elif view_mode == "Table":
        rows = []
        for o in orders:
            items = o.get("items") or []
            item_line = ", ".join(
                f"{it.get('quantity', '')} {it.get('item_name', '')}".strip() for it in items
            )
            dir_val = o.get("direction", "RECEIVABLE")
            rows.append(
                {
                    "ID": o["id"],
                    "Contact": o.get("customer_name", "Unknown"),
                    "Type": "Lena hai" if dir_val == "RECEIVABLE" else "Dena hai",
                    "Details": item_line,
                    "Amount (Rs.)": float(o.get("total_price") or 0),
                    "Status": o.get("payment_status", "PENDING"),
                    "Source": o.get("source", "chat"),
                    "Date": (o.get("created_at") or "")[:10],
                }
            )
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            width="stretch",
            alt="Filtered table of orders and udhari entries",
            column_config={
                "ID": st.column_config.NumberColumn("ID", format="#%d", width="small"),
                "Amount (Rs.)": st.column_config.NumberColumn("Amount", format="Rs. %.0f"),
            },
        )
    else:
        contact_groups: dict[str, list[dict]] = defaultdict(list)
        for order in orders:
            phone = re.sub(r"\D", "", str(order.get("customer_phone") or ""))
            name = str(order.get("customer_name") or "Unknown").strip()
            contact_key = f"phone:{phone}" if phone else f"name:{name.casefold()}"
            contact_groups[contact_key].append(order)

        with st.grid(2, gap="medium"):
            for contact_orders in sorted(
                contact_groups.values(),
                key=lambda group: sum(float(order.get("total_price") or 0) for order in group),
                reverse=True,
            ):
                names = [
                    str(order.get("customer_name") or "").strip()
                    for order in contact_orders
                    if order.get("customer_name")
                    and str(order.get("customer_name")).strip().casefold() != "unknown"
                    and not str(order.get("customer_name")).strip().lstrip("+").isdigit()
                ]
                contact_name = names[0] if names else str(contact_orders[0].get("customer_name") or "Unknown")
                pending_receivable = sum(
                    float(order.get("total_price") or 0)
                    for order in contact_orders
                    if order.get("payment_status") != "PAID"
                    and order.get("direction", "RECEIVABLE") == "RECEIVABLE"
                )
                pending_payable = sum(
                    float(order.get("total_price") or 0)
                    for order in contact_orders
                    if order.get("payment_status") != "PAID"
                    and order.get("direction", "RECEIVABLE") == "PAYABLE"
                )
                with st.container(border=True):
                    with st.container(horizontal=True, vertical_alignment="center"):
                        st.markdown(f"**{contact_name}**")
                        st.badge(
                            f"{len(contact_orders)} transaction{'s' if len(contact_orders) != 1 else ''}",
                            icon=":material/receipt_long:",
                        )
                    with st.container(horizontal=True):
                        st.metric("Owed to you", rupees(pending_receivable))
                        st.metric("You owe", rupees(pending_payable))
                    net_balance = pending_receivable - pending_payable
                    if net_balance > 0:
                        st.caption(f"Net: you should receive {rupees(net_balance)}")
                    elif net_balance < 0:
                        st.caption(f"Net: you owe {rupees(abs(net_balance))}")
                    else:
                        st.caption("Net balance: settled")

                    with st.expander(
                        f"Transaction history ({len(contact_orders)})",
                        icon=":material/history:",
                    ):
                        for order in contact_orders:
                            paid = order.get("payment_status") == "PAID"
                            dir_val = order.get("direction", "RECEIVABLE")
                            items = order.get("items") or []
                            item_line = ", ".join(
                                f"{item.get('quantity', '')} {item.get('item_name', '')}".strip()
                                for item in items
                            )
                            created = (order.get("created_at") or "")[:10]
                            with st.container(border=True):
                                st.markdown(
                                    f"**{item_line or 'Entry'} · {rupees(order.get('total_price'))}**"
                                )
                                st.caption(
                                    f"#{order['id']} · {created} · "
                                    f"{'Lena hai' if dir_val == 'RECEIVABLE' else 'Dena hai'} · "
                                    f"{order.get('source', 'chat')}"
                                )
                                st.badge(
                                    "Paid" if paid else "Pending",
                                    icon=":material/check_circle:" if paid else ":material/schedule:",
                                    color="green" if paid else "red",
                                )
                                toggle_key = f"paid_{order['id']}"
                                if toggle_key not in st.session_state:
                                    st.session_state[toggle_key] = paid
                                with st.container(horizontal=True, vertical_alignment="center"):
                                    st.toggle(
                                        "Paid",
                                        key=toggle_key,
                                        help="Flip between paid and pending",
                                        on_change=_flip_status,
                                        args=(order["id"], toggle_key),
                                    )
                                    delete = st.button(
                                        "",
                                        icon=":material/delete:",
                                        key=f"del_{order['id']}",
                                        help="Delete this entry",
                                    )
                                if delete:
                                    del_res = remove_order(order["id"])
                                    if del_res.get("ok"):
                                        st.toast(
                                            del_res.get("message", "Entry deleted."),
                                            icon=":material/delete:",
                                        )
                                        st.rerun()
                                    else:
                                        st.error(
                                            del_res.get("message", "Could not delete entry."),
                                            icon=":material/error:",
                                        )

    events = get_webhook_events(limit=15)
    with st.expander(f"Live WhatsApp webhook feed ({len(events)})", icon=":material/cell_tower:"):
        if not events:
            st.caption("No live WhatsApp webhook events yet. Start `whatsapp-bridge` and send or receive a message.")
        else:
            for ev in events:
                direction_tag = "OUT" if ev.get("from_me") else "IN"
                ev_status = ev.get("status", "IGNORED")
                ev_color = "green" if ev_status == "SAVED" else ("red" if ev_status == "ERROR" else "gray")
                with st.container(border=True):
                    with st.container(horizontal=True, vertical_alignment="center"):
                        st.markdown(f"**{ev.get('sender_name', 'Unknown')}** (`{ev.get('phone', '')}`)")
                        st.badge(direction_tag, color="blue" if direction_tag == "OUT" else "violet")
                        st.badge(ev_status, color=ev_color)
                    st.caption(ev.get("raw_text", ""))
                    if ev.get("summary"):
                        st.caption(f"Result: {ev['summary']}")


if live_sync:
    st.fragment(run_every="5s")(_render_live_ledger)()
else:
    _render_live_ledger()

with st.form("nl_search_form", border=False):
    search_col, btn_col = st.columns([5, 1], vertical_alignment="bottom")
    with search_col:
        nl_query = st.text_input(
            "Ask about balances or sales",
            placeholder="How much does Ahmad owe?",
        )
    with btn_col:
        ask_submitted = st.form_submit_button("Ask", type="primary", icon=":material/search:", width="stretch")

if ask_submitted and nl_query.strip():
    st.session_state["nl_result"] = chat(nl_query.strip(), st.session_state.thread_id)
elif ask_submitted and not nl_query.strip():
    st.session_state.pop("nl_result", None)

if nl_res := st.session_state.get("nl_result"):
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(
                nl_res.get("active_agent", "InquiryAgent"),
                icon=":material/search:",
                color="violet",
            )
            if st.button("Clear", icon=":material/close:", type="tertiary", key="clear_nl"):
                st.session_state.pop("nl_result", None)
                st.rerun()
        st.markdown(nl_res.get("response") or "No result")

with st.expander("Add entry manually", icon=":material/add_circle:"):
    with st.form("manual_order"):
        left, right = st.columns(2)
        with left:
            cust_name = st.text_input("Contact / Customer name", placeholder="e.g. Ahmad")
            item_name = st.text_input("Item or reason", placeholder="e.g. Sugar / Easy Load / Udhari")
            dir_choice = st.segmented_control(
                "Direction",
                ["RECEIVABLE", "PAYABLE"],
                default="RECEIVABLE",
                format_func=lambda v: "Lena hai (They owe me)" if v == "RECEIVABLE" else "Dena hai (I owe them)",
            )
        with right:
            quantity = st.text_input("Quantity", value="1 pc")
            price = st.number_input("Amount (Rs.)", min_value=0.0, step=10.0)
            paid_flag = st.checkbox("Mark as paid")
        submitted = st.form_submit_button("Add entry", type="primary", icon=":material/save:")
        if submitted:
            if not cust_name.strip() or not item_name.strip():
                st.error("Contact name and item/reason are required.", icon=":material/error:")
            else:
                result = create_order(
                    {
                        "customer_name": cust_name.strip(),
                        "items": [
                            {
                                "item_name": item_name.strip(),
                                "quantity": quantity.strip() or "1 pc",
                                "price": price,
                            }
                        ],
                        "payment_status": "PAID" if paid_flag else "PENDING",
                        "direction": dir_choice or "RECEIVABLE",
                        "source": "manual",
                    }
                )
                if result.get("ok"):
                    st.success(result.get("message", "Entry added."), icon=":material/check_circle:")
                    st.rerun()
                else:
                    st.error(result.get("message", "Failed to add entry."), icon=":material/error:")
