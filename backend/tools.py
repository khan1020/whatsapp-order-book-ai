import re
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from database import (
    Customer,
    Order,
    OrderDirection,
    PaymentStatus,
    SessionLocal,
    fetch_stats,
)

STOPWORDS = {
    "ne",
    "li",
    "liya",
    "liye",
    "ki",
    "ke",
    "ka",
    "hai",
    "he",
    "ho",
    "hain",
    "hein",
    "tha",
    "the",
    "thi",
    "payment",
    "pending",
    "paid",
    "payed",
    "bhejo",
    "bhej",
    "bheja",
    "dein",
    "do",
    "chahiye",
    "rs",
    "rupees",
    "rupee",
    "pkr",
    "and",
    "the",
    "for",
    "of",
    "a",
    "an",
    "order",
    "please",
    "pls",
    "diya",
    "de",
    "received",
    "bhai",
    "bro",
    "yaar",
    "sir",
    "boss",
    "aapke",
    "apke",
    "mere",
    "mera",
    "mujhe",
    "maine",
    "humne",
    "pass",
    "pas",
    "hoty",
    "hote",
    "hota",
    "hoti",
    "bantay",
    "bante",
    "lena",
    "dena",
    "dene",
    "lene",
}

UNIT_WORDS = {
    "kg",
    "kilo",
    "kilos",
    "gm",
    "gram",
    "grams",
    "liter",
    "liters",
    "litre",
    "litres",
    "piece",
    "pieces",
    "dozen",
    "dozens",
    "pcs",
    "pc",
    "packet",
    "packets",
    "pack",
    "packs",
    "box",
    "boxes",
    "bottle",
    "bottles",
}

TRANSACTION_HINTS = {
    "rs",
    "rupee",
    "rupees",
    "pkr",
    "udhar",
    "udhari",
    "easy",
    "easyload",
    "load",
    "balance",
    "hoty",
    "hote",
    "bantay",
    "bante",
    "bheja",
    "li",
    "liya",
    "liye",
    "paid",
    "pending",
    "payment",
    "lena",
    "dena",
    "ki",
    "ke",
    "kg",
    "kilo",
    "liter",
    "litre",
    "dozen",
    "packet",
    "order",
}

ROMAN_URDU_AMOUNT_ACTION = re.compile(
    r"\b(?:\d+(?:,\d{3})*(?:\.\d+)?\s*(?:de|do|dedo|den|dena|bhej|bhejo|bheja|diya|diye"
    r"|kab\s+(?:do|doge|dogy|dogay|dogi|denga|dengi|dega|degi))"
    r"|(?:de|do|dedo|den|dena|bhej|bhejo|bheja|diya|diye|"
    r"kab\s+(?:do|doge|dogy|dogay|dogi|denga|dengi|dega|degi))\s*\d+(?:,\d{3})*(?:\.\d+)?)\b"
)
PAYMENT_REQUEST = re.compile(
    r"\b(?:kab\s+(?:do|doge|dogy|dogay|dogi|denga|dengi|dega|degi)|de\s+do|dedo)\b"
)


class ParsedItem(BaseModel):
    item_name: str
    quantity: str
    price: float


class ParsedOrder(BaseModel):
    customer_name: str
    items: List[ParsedItem]
    payment_status: str = "PENDING"
    direction: str = "RECEIVABLE"
    is_transaction: bool = True
    confidence: float = Field(default=0.5, ge=0, le=1)
    clarification: Optional[str] = None


def _strip_whatsapp_prefix(text: str) -> tuple[str, Optional[str]]:
    """Strip 'DD/MM/YYYY, HH:MM - Name: ' prefix if present."""
    match = re.match(
        r"^\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}(?:\s*[ap]m)?\s*-\s*([^:]+):\s*(.+)$",
        text.strip(),
        re.I,
    )
    if match:
        return match.group(2).strip(), match.group(1).strip()
    return text.strip(), None


def _payment_request_direction(lowered: str, from_me: Optional[bool]) -> Optional[str]:
    if from_me is None or not PAYMENT_REQUEST.search(lowered):
        return None
    return "RECEIVABLE" if from_me else "PAYABLE"


def _infer_direction(lowered: str, from_me: Optional[bool]) -> str:
    request_direction = _payment_request_direction(lowered, from_me)
    if request_direction:
        return request_direction

    # Explicit "I owe" / payable hints
    if any(p in lowered for p in ("dene hain", "dena hai", "mujhe dene", "i owe")):
        return "PAYABLE"
    if any(p in lowered for p in ("lene hain", "lena hai", "mere pass", "they owe")):
        if from_me is True:
            return "RECEIVABLE"
    # "aapke pass mere X hoty hein" -> speaker is saying "you hold my money"
    if any(p in lowered for p in ("aapke pass mere", "apke pass mere", "mere pass aapke", "udhari liye", "udhar liye", "bheja tha", "diye the")):
        if from_me is True:
            return "RECEIVABLE"
        if from_me is False:
            return "PAYABLE"
    return "RECEIVABLE"


def _parse_with_regex(
    text: str,
    sender_name: Optional[str] = None,
    from_me: Optional[bool] = None,
) -> dict:
    cleaned, prefix_sender = _strip_whatsapp_prefix(text)
    effective_sender = sender_name or prefix_sender
    lowered = cleaned.lower()
    tokens = re.findall(r"[A-Za-z]+|\d+(?:\.\d+)?", cleaned)
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", lowered)]

    has_hint = any(word in lowered for word in TRANSACTION_HINTS)
    if not numbers or (not has_hint and len(tokens) > 8):
        return {
            "customer_name": effective_sender or "Unknown",
            "items": [],
            "payment_status": "PENDING",
            "direction": "RECEIVABLE",
            "is_transaction": False,
            "confidence": 0.1,
            "clarification": "Not an order or money transaction.",
        }

    qty_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(kg|kilo|kilos|gm|gram|grams|liter|liters|litre|litres|piece|pieces|dozen|dozens|pcs|pc|packet|packets|pack|packs|box|boxes|bottle|bottles)\b",
        lowered,
    )
    quantity = f"{qty_match.group(1)} {qty_match.group(2)}" if qty_match else "1 pc"

    price_match = re.search(
        r"(?:rs\.?|rupees?|pkr|₹)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:rs\.?|rupees?|pkr|₹)|(?:ki|ke|mere)\s+(\d+(?:\.\d+)?)",
        lowered,
    )
    if price_match:
        price = float(next(g for g in price_match.groups() if g))
    else:
        qty_num = float(qty_match.group(1)) if qty_match else None
        non_qty_nums = [n for n in numbers if n != qty_num] if qty_num is not None and len(numbers) > 1 else numbers
        price = non_qty_nums[-1] if non_qty_nums else 0.0

    # Determine customer/contact name
    customer_name = "Unknown"
    if effective_sender and effective_sender.strip():
        customer_name = effective_sender.strip()
    else:
        for token in tokens:
            low = token.lower()
            if token.isalpha() and low not in STOPWORDS and low not in UNIT_WORDS:
                customer_name = token.capitalize()
                break

    qty_words = {qty_match.group(1), qty_match.group(2)} if qty_match else set()

    # Special named reasons for personal/udhari messages
    if "easy load" in lowered or "easyload" in lowered:
        item_name = "Easy Load"
    elif "udhari" in lowered or "udhar" in lowered:
        item_name = "Udhari"
    else:
        item_parts = []
        skipped_name = bool(effective_sender)
        for token in tokens:
            low = token.lower()
            if not skipped_name and token.isalpha() and low not in STOPWORDS and low not in UNIT_WORDS:
                skipped_name = True
                continue
            if low in STOPWORDS or low in qty_words or low in UNIT_WORDS:
                continue
            if re.fullmatch(r"\d+(?:\.\d+)?", token):
                continue
            if token.isalpha():
                item_parts.append(low)
        item_name = " ".join(item_parts).strip() or "Amount"

    payment_status = "PENDING"
    if any(word in lowered for word in ["paid", "payed", "clear", "settled", "wapas kar diye", "de diya"]):
        if "unpaid" not in lowered and "pending" not in lowered:
            payment_status = "PAID"

    direction = _infer_direction(lowered, from_me)

    confidence = 0.4
    if customer_name != "Unknown":
        confidence += 0.2
    if item_name not in {"Item", "Amount"}:
        confidence += 0.2
    if price > 0:
        confidence += 0.2

    return {
        "customer_name": customer_name,
        "items": [{"item_name": item_name, "quantity": quantity, "price": price}],
        "payment_status": payment_status,
        "direction": direction,
        "is_transaction": True,
        "confidence": min(confidence, 1.0),
        "clarification": None
        if customer_name != "Unknown" and price > 0
        else "Need a person name and an amount before I can save this.",
    }


def _parse_with_llm(
    text: str,
    sender_name: Optional[str] = None,
    from_me: Optional[bool] = None,
) -> Optional[dict]:
    from llm import get_llm, has_llm_key

    if not has_llm_key():
        return None
    try:
        llm = get_llm()
        structured = llm.with_structured_output(ParsedOrder)
        context_note = ""
        if sender_name is not None or from_me is not None:
            who = "the shop owner / user (outgoing)" if from_me else f"contact '{sender_name or 'Unknown'}' (incoming)"
            context_note = f"\nWhatsApp metadata: message sent by {who}; contact name is '{sender_name or 'Unknown'}'."
        result = structured.invoke(
            [
                {
                    "role": "system",
                    "content": (
                        "Extract orders, easy-load, or udhari (money owed) from Roman Urdu / English WhatsApp messages.\n"
                        "Rules:\n"
                        "- If casual chat with no order or money amount (e.g. 'hi', 'kya haal hai'), set is_transaction=False.\n"
                        "- direction='RECEIVABLE' if the contact owes the user (e.g. customer ordered goods, or user sent 'bhai aapke pass mere 200 hoty hein easy load bheja tha').\n"
                        "- direction='PAYABLE' if the user owes the contact (e.g. contact sent 'bro aapke pass mere 5000 hoty hein udhari liye the').\n"
                        "- payment_status must be 'PAID' or 'PENDING'.\n"
                        "- Use the WhatsApp contact name when the message says 'bhai'/'bro'/'aapke'."
                        + context_note
                    ),
                },
                {"role": "user", "content": text},
            ]
        )
        return result.model_dump()
    except Exception:
        return None


def parse_message_structured(
    text: str,
    sender_name: Optional[str] = None,
    from_me: Optional[bool] = None,
) -> dict:
    parsed = _parse_with_llm(text, sender_name=sender_name, from_me=from_me)
    if parsed is None:
        return _parse_with_regex(text, sender_name=sender_name, from_me=from_me)

    request_direction = _payment_request_direction(text.lower(), from_me)
    if request_direction:
        parsed["direction"] = request_direction
    if sender_name and not _is_phone_like_name(sender_name):
        parsed["customer_name"] = sender_name.strip()
    return parsed


def _is_phone_like_name(name: str) -> bool:
    return bool(re.fullmatch(r"[\d+\s().-]+", name.strip()))


@tool
def is_money_message(text: str) -> bool:
    """Return True if the message looks like a financial transaction.

    Heuristic:
    * Contains a currency symbol/keyword and a number
    * OR pairs a number with a common Roman Urdu transfer verb (e.g. "500 de")
    """
    lowered = text.lower()
    if not re.search(r"\d+", lowered):
        return False

    has_money_hint = "₹" in lowered or bool(
        re.search(
            r"\b(?:rs|rupees?|pkr|paid|pending|udhar(?:i)?|payment|balance|easy\s*load|load)\b",
            lowered,
        )
    )
    return has_money_hint or bool(ROMAN_URDU_AMOUNT_ACTION.search(lowered))


@tool
def save_order(
    customer_name: str,
    items: List[Dict[str, Any]],
    payment_status: str = "PENDING",
    raw_text: str = "",
    direction: str = "RECEIVABLE",
    source: str = "chat",
    phone: Optional[str] = None,
) -> str:
    """Save an order/udhari entry for a customer to the database."""
    db = SessionLocal()
    try:
        clean_name = customer_name.strip() or "Unknown"
        customer = None
        if phone:
            customer = (
                db.query(Customer)
                .filter(Customer.phone == phone)
                .order_by(Customer.id.asc())
                .first()
            )
        if customer and clean_name and not _is_phone_like_name(clean_name):
            name_conflict = (
                db.query(Customer)
                .filter(Customer.name.ilike(clean_name), Customer.id != customer.id)
                .first()
            )
            if not name_conflict:
                customer.name = clean_name
        if not customer:
            customer = db.query(Customer).filter(Customer.name.ilike(clean_name)).first()
        if not customer:
            display_name = clean_name if any(c.isupper() for c in clean_name) else clean_name.title()
            customer = Customer(name=display_name, phone=phone)
            db.add(customer)
            db.commit()
            db.refresh(customer)
        elif phone and not customer.phone:
            customer.phone = phone
            db.commit()

        total_price = sum(float(item.get("price", 0) or 0) for item in items)
        status_enum = (
            PaymentStatus.PAID if str(payment_status).upper() == "PAID" else PaymentStatus.PENDING
        )
        dir_enum = (
            OrderDirection.PAYABLE
            if str(direction).upper() == "PAYABLE"
            else OrderDirection.RECEIVABLE
        )
        saved_ids = []
        for item in items:
            order = Order(
                customer_id=customer.id,
                raw_text=raw_text,
                item_name=item.get("item_name") or "Item",
                quantity=item.get("quantity") or "1 pc",
                price=float(item.get("price") or 0),
                payment_status=status_enum,
                direction=dir_enum,
                source=source,
            )
            db.add(order)
            db.flush()
            saved_ids.append(order.id)
        db.commit()
        dir_label = "Lena hai (Receivable)" if dir_enum == OrderDirection.RECEIVABLE else "Dena hai (Payable)"
        return (
            f"Saved #{', #'.join(map(str, saved_ids))} for {customer.name} "
            f"(Rs. {total_price:.0f}, {status_enum.value}, {dir_label})."
        )
    except Exception as exc:
        db.rollback()
        return f"Error saving order: {exc}"
    finally:
        db.close()


@tool
def get_unpaid_orders(customer_name: Optional[str] = None) -> str:
    """List pending (unpaid) orders and udhari balances, optionally filtered by customer name."""
    db = SessionLocal()
    try:
        query = (
            db.query(Order)
            .options(joinedload(Order.customer))
            .join(Customer)
            .filter(Order.payment_status == PaymentStatus.PENDING)
        )
        if customer_name:
            query = query.filter(Customer.name.ilike(f"%{customer_name.strip()}%"))
        orders = query.order_by(Order.created_at.desc()).all()
        if not orders:
            suffix = f" for {customer_name}" if customer_name else ""
            return f"No pending balances found{suffix}."

        lines = ["Pending entries:"]
        rec_total = 0.0
        pay_total = 0.0
        for order in orders:
            dir_val = order.direction.value if isinstance(order.direction, OrderDirection) else str(order.direction or "RECEIVABLE")
            tag = "Lena hai" if dir_val == "RECEIVABLE" else "Dena hai"
            lines.append(
                f"- #{order.id} [{tag}] {order.customer.name}: {order.item_name} "
                f"({order.quantity}) — Rs. {order.price:.0f}"
            )
            if dir_val == "PAYABLE":
                pay_total += order.price
            else:
                rec_total += order.price
        lines.append(f"\nTo receive (Lena hai): Rs. {rec_total:.0f}")
        lines.append(f"To pay (Dena hai): Rs. {pay_total:.0f}")
        return "\n".join(lines)
    finally:
        db.close()


@tool
def get_ledger_summary(
    customer_name: Optional[str] = None,
    direction: Optional[str] = None,
    include_top_contacts: bool = False,
) -> str:
    """Report exact pending balances and counts, overall or for a customer.

    direction can be PAYABLE (you owe them) or RECEIVABLE (they owe you).
    """
    normalized_direction = direction.upper() if direction else None
    if normalized_direction and normalized_direction not in {"PAYABLE", "RECEIVABLE"}:
        return "Invalid direction. Use PAYABLE or RECEIVABLE."

    db = SessionLocal()
    try:
        query = (
            db.query(Order)
            .options(joinedload(Order.customer))
            .join(Customer)
            .filter(Order.payment_status == PaymentStatus.PENDING)
        )
        if customer_name:
            query = query.filter(Customer.name.ilike(f"%{customer_name.strip()}%"))
        if normalized_direction:
            query = query.filter(Order.direction == OrderDirection(normalized_direction))

        orders = query.order_by(Order.created_at.desc()).all()
        if not orders:
            if customer_name and normalized_direction:
                complete_balance = get_ledger_summary.invoke(
                    {"customer_name": customer_name}
                )
                if not complete_balance.startswith("No pending balances found"):
                    return (
                        f"No pending {normalized_direction.lower()} balance found for "
                        f"{customer_name.strip()}.\n{complete_balance}"
                    )
            scope = f" for {customer_name}" if customer_name else ""
            return f"No pending balances found{scope}."

        balances: dict[str, dict[str, float | int]] = {}
        for order in orders:
            name = order.customer.name if order.customer else "Unknown"
            balance = balances.setdefault(
                name,
                {"receivable": 0.0, "payable": 0.0, "receivable_count": 0, "payable_count": 0},
            )
            direction_value = (
                order.direction.value
                if isinstance(order.direction, OrderDirection)
                else str(order.direction or OrderDirection.RECEIVABLE.value)
            )
            key = "payable" if direction_value == OrderDirection.PAYABLE.value else "receivable"
            balance[key] += float(order.price or 0)
            balance[f"{key}_count"] += 1

        receivable_total = sum(float(item["receivable"]) for item in balances.values())
        payable_total = sum(float(item["payable"]) for item in balances.values())
        receivable_count = sum(int(item["receivable_count"]) for item in balances.values())
        payable_count = sum(int(item["payable_count"]) for item in balances.values())
        receivable_contacts = sum(
            1 for item in balances.values() if int(item["receivable_count"]) > 0
        )
        payable_contacts = sum(
            1 for item in balances.values() if int(item["payable_count"]) > 0
        )
        lines = [
            f"Pending receivable (others owe you): Rs. {receivable_total:,.0f} "
            f"across {receivable_count} entries and {receivable_contacts} contacts.",
            f"Pending payable (you owe others): Rs. {payable_total:,.0f} "
            f"across {payable_count} entries and {payable_contacts} contacts.",
        ]
        if include_top_contacts:
            direction_keys = (
                [normalized_direction.lower()]
                if normalized_direction
                else ["receivable", "payable"]
            )
            for direction_key in direction_keys:
                top_name, top_balance = max(
                    balances.items(),
                    key=lambda item: float(item[1][direction_key]),
                )
                top_amount = float(top_balance[direction_key])
                if top_amount:
                    lines.append(
                        f"Highest {direction_key} contact: {top_name} "
                        f"(Rs. {top_amount:,.0f})."
                    )
        for name, balance in sorted(
            balances.items(),
            key=lambda item: (
                float(item[1][normalized_direction.lower()])
                if normalized_direction
                else float(item[1]["receivable"]) + float(item[1]["payable"])
            ),
            reverse=True,
        ):
            lines.append(
                f"- {name}: receivable Rs. {float(balance['receivable']):,.0f} "
                f"({int(balance['receivable_count'])} entries); payable Rs. "
                f"{float(balance['payable']):,.0f} ({int(balance['payable_count'])} entries)."
            )
        return "\n".join(lines)
    finally:
        db.close()


@tool
def get_order_history(
    customer_name: Optional[str] = None,
    payment_status: Optional[str] = None,
    direction: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> str:
    """Read-only search of saved order history by contact, payment status, or direction.

    payment_status may be PAID, PENDING, or ALL; direction may be PAYABLE,
    RECEIVABLE, or ALL.
    Returns counts and totals for all matches plus a page of newest matching entries.
    """
    normalized_status = payment_status.upper().strip() if payment_status else None
    normalized_direction = direction.upper().strip() if direction else None
    if normalized_status == "ALL":
        normalized_status = None
    if normalized_direction == "ALL":
        normalized_direction = None
    if normalized_status and normalized_status not in {"PAID", "PENDING"}:
        return "Invalid payment_status. Use PAID or PENDING."
    if normalized_direction and normalized_direction not in {"PAYABLE", "RECEIVABLE"}:
        return "Invalid direction. Use PAYABLE or RECEIVABLE."
    if not 1 <= limit <= 100:
        return "limit must be between 1 and 100."
    if offset < 0:
        return "offset must be zero or greater."

    db = SessionLocal()
    try:
        query = db.query(Order).join(Customer)
        if customer_name and customer_name.strip():
            query = query.filter(Customer.name.ilike(f"%{customer_name.strip()}%"))
        if normalized_status:
            query = query.filter(Order.payment_status == PaymentStatus(normalized_status))
        if normalized_direction:
            query = query.filter(Order.direction == OrderDirection(normalized_direction))

        status_totals = query.with_entities(
            Order.payment_status,
            func.count(Order.id),
            func.coalesce(func.sum(Order.price), 0.0),
        ).group_by(Order.payment_status).all()
        totals = {
            status.value if isinstance(status, PaymentStatus) else str(status): (
                int(count),
                float(amount or 0),
            )
            for status, count, amount in status_totals
        }
        matched_count = sum(count for count, _ in totals.values())
        if not matched_count:
            scope = f" for {customer_name.strip()}" if customer_name and customer_name.strip() else ""
            return (
                "Matching entries: 0; pending 0 (Rs. 0); paid 0 (Rs. 0). "
                f"No saved transactions found{scope}."
            )

        orders = (
            query.options(joinedload(Order.customer))
            .order_by(Order.created_at.desc(), Order.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        shown_start = offset + 1 if orders else 0
        shown_end = offset + len(orders)
        pending_count, pending_amount = totals.get(PaymentStatus.PENDING.value, (0, 0.0))
        paid_count, paid_amount = totals.get(PaymentStatus.PAID.value, (0, 0.0))
        lines = [
            f"Matching entries: {matched_count}; pending {pending_count} "
            f"(Rs. {pending_amount:,.0f}); paid {paid_count} (Rs. {paid_amount:,.0f}).",
            f"Showing entries {shown_start}-{shown_end} of {matched_count} "
            f"(newest first; limit {limit}, offset {offset}).",
        ]
        for order in orders:
            direction_value = (
                order.direction.value
                if isinstance(order.direction, OrderDirection)
                else str(order.direction or OrderDirection.RECEIVABLE.value)
            )
            status_value = (
                order.payment_status.value
                if isinstance(order.payment_status, PaymentStatus)
                else str(order.payment_status or PaymentStatus.PENDING.value)
            )
            created = order.created_at.strftime("%Y-%m-%d") if order.created_at else "date unknown"
            contact = order.customer.name if order.customer else "Unknown"
            lines.append(
                f"- #{order.id} | {created} | {contact} | {order.item_name} "
                f"({order.quantity}) | Rs. {order.price:,.0f} | {direction_value} | {status_value}"
            )
        if shown_end < matched_count:
            lines.append(f"More matches are available; request offset={shown_end} to continue.")
        return "\n".join(lines)
    finally:
        db.close()


@tool
def get_customer_balance(customer_name: str) -> str:
    """Return a named customer's pending payable and receivable totals and entry counts."""
    return get_ledger_summary.invoke({"customer_name": customer_name})


@tool
def mark_customer_order_status(customer_name: str, payment_status: str = "PAID") -> str:
    """Update one uniquely matched customer's pending/paid entry by contact name.

    If multiple entries or contacts match, ask for a specific order ID instead of
    changing multiple records.
    """
    normalized_status = payment_status.upper().strip()
    if normalized_status not in {"PAID", "PENDING"}:
        return "Invalid payment_status. Use PAID or PENDING."

    current_status = (
        PaymentStatus.PENDING if normalized_status == "PAID" else PaymentStatus.PAID
    )
    db = SessionLocal()
    try:
        contact_matches = (
            db.query(Customer)
            .filter(Customer.name.ilike(customer_name.strip()))
            .all()
        )
        if not contact_matches:
            contact_matches = (
                db.query(Customer)
                .filter(Customer.name.ilike(f"%{customer_name.strip()}%"))
                .all()
            )
        if not contact_matches:
            return f"No contact found matching {customer_name.strip()}."
        if len(contact_matches) > 1:
            matches = ", ".join(sorted(customer.name for customer in contact_matches))
            return f"More than one contact matches {customer_name.strip()}: {matches}. Please specify one."

        customer = contact_matches[0]
        orders = (
            db.query(Order)
            .filter(
                Order.customer_id == customer.id,
                Order.payment_status == current_status,
            )
            .order_by(Order.created_at.desc(), Order.id.desc())
            .all()
        )
        if not orders:
            return f"No {current_status.value} entries found for {customer.name}."
        if len(orders) > 1:
            options = "\n".join(
                f"- #{order.id}: {order.item_name} — Rs. {order.price:,.0f}"
                for order in orders
            )
            return (
                f"Multiple {current_status.value.lower()} entries match {customer.name}. "
                f"Please specify an order ID:\n{options}"
            )

        order = orders[0]
        order.payment_status = PaymentStatus(normalized_status)
        db.commit()
        return (
            f"Order #{order.id} ({order.item_name} for {customer.name}) "
            f"marked as {normalized_status}."
        )
    except Exception as exc:
        db.rollback()
        return f"Error updating order status: {exc}"
    finally:
        db.close()


@tool
def get_sales_summary() -> str:
    """Today's sales, pending receivables, payables, and unpaid customer count."""
    stats = fetch_stats()
    return (
        f"Today's sales: Rs. {stats['total_sales_today']:.0f}\n"
        f"Paid today: Rs. {stats['paid_today']:.0f}\n"
        f"To receive (Lena hai): Rs. {stats['total_receivable']:.0f}\n"
        f"To pay (Dena hai): Rs. {stats['total_payable']:.0f}\n"
        f"Unpaid contacts: {stats['unpaid_customer_count']}\n"
        f"All-time entries: {stats['total_orders']}"
    )


@tool
def mark_order_paid(order_id: int) -> str:
    """Mark a specific order as PAID by its ID."""
    return set_order_status(order_id, "PAID")


@tool
def mark_order_pending(order_id: int) -> str:
    """Mark a specific order as PENDING by its ID."""
    return set_order_status(order_id, "PENDING")


def set_order_status(order_id: int, status: str) -> str:
    db = SessionLocal()
    try:
        order = (
            db.query(Order)
            .options(joinedload(Order.customer))
            .filter(Order.id == order_id)
            .first()
        )
        if not order:
            return f"Order ID {order_id} not found."
        order.payment_status = PaymentStatus(status.upper())
        db.commit()
        return (
            f"Order #{order_id} ({order.item_name} for {order.customer.name}) "
            f"marked as {order.payment_status.value}."
        )
    except Exception as exc:
        db.rollback()
        return f"Error: {exc}"
    finally:
        db.close()


def delete_order(order_id: int) -> str:
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            return f"Order ID {order_id} not found."
        db.delete(order)
        db.commit()
        return f"Deleted order #{order_id}."
    except Exception as exc:
        db.rollback()
        return f"Error: {exc}"
    finally:
        db.close()


@tool
def get_all_orders() -> str:
    """Retrieve all orders for a dashboard-style listing."""
    db = SessionLocal()
    try:
        orders = (
            db.query(Order)
            .options(joinedload(Order.customer))
            .order_by(Order.created_at.desc())
            .all()
        )
        if not orders:
            return "No orders found."
        lines = ["All entries:"]
        for order in orders:
            flag = "PAID" if order.payment_status == PaymentStatus.PAID else "PENDING"
            dir_val = order.direction.value if isinstance(order.direction, OrderDirection) else str(order.direction or "RECEIVABLE")
            created = order.created_at.strftime("%Y-%m-%d") if order.created_at else ""
            lines.append(
                f"#{order.id} | {order.customer.name} | {order.item_name} "
                f"({order.quantity}) | Rs. {order.price:.0f} | {dir_val} | {flag} | {created}"
            )
        return "\n".join(lines)
    finally:
        db.close()
