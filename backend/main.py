import os
from typing import Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from langchain_core.messages import AIMessage, HumanMessage

from agents import app as langgraph_app, whatsapp_app as whatsapp_langgraph_app
from database import (
    fetch_orders,
    fetch_stats,
    fetch_webhook_events,
    init_db,
    record_webhook_event,
)
from private_message_ai import PrivateModelError
from schemas import (
    AgentType,
    ChatRequest,
    ChatResponse,
    OrderCreate,
    OrderListResponse,
    OrderResponse,
    StatsResponse,
    StatusUpdate,
    WebhookEventResponse,
    WhatsAppWebhookPayload,
    WhatsAppBridgeStatus,
)
from tools import delete_order, save_order, set_order_status, is_money_message
from llm import get_chat_provider_name

load_dotenv()
init_db()

api = FastAPI(
    title="WhatsApp Order Book API",
    version="1.2.0",
    description="LangGraph supervisor API for real-time WhatsApp Roman Urdu orders and udhari tracking.",
)

api.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _as_agent(value) -> AgentType:
    if isinstance(value, AgentType):
        return value
    try:
        return AgentType(str(value))
    except ValueError:
        return AgentType.SUPERVISOR


def _last_assistant_text(messages) -> str:
    for message in reversed(messages or []):
        if isinstance(message, AIMessage) and message.content:
            name = getattr(message, "name", None) or ""
            if name == "Supervisor":
                continue
            if str(message.content).startswith("Supervisor routed"):
                continue
            if getattr(message, "tool_calls", None):
                continue
            return str(message.content)
    return "No response generated."


@api.get("/")
def root():
    return {"message": "WhatsApp Order Book API is running. Docs at /docs"}


@api.get("/health")
def health():
    private_model_base = (os.getenv("PRIVATE_LLM_BASE_URL") or "").strip()
    return {
        "status": "ok",
        "chat_provider": get_chat_provider_name(),
        "private_classifier": "configured" if private_model_base else "not configured",
        "private_model": os.getenv("PRIVATE_LLM_MODEL", "qwen2.5:3b"),
    }


@api.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    try:
        config = {"configurable": {"thread_id": request.thread_id or "default"}}
        result = langgraph_app.invoke(
            {
                "messages": [HumanMessage(content=request.message)],
                "auto_save": request.auto_save,
                "agent_trace": [],
                "needs_confirmation": False,
                "sender_name": None,
                "from_me": None,
                "source": "chat",
            },
            config=config,
        )
        messages = result.get("messages", [])
        data = result.get("order_data") or result.get("pending_order")
        if isinstance(data, str):
            import json

            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {"raw": data}

        return ChatResponse(
            response=_last_assistant_text(messages),
            active_agent=_as_agent(result.get("active_agent")),
            data=data if isinstance(data, dict) else None,
            agent_trace=result.get("agent_trace") or [],
            needs_confirmation=bool(result.get("needs_confirmation")),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@api.get("/api/webhook/whatsapp")
async def verify_whatsapp_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "whatsapp_order_book_verify")
    if hub_mode == "subscribe" and hub_verify_token == expected and hub_challenge:
        return PlainTextResponse(content=hub_challenge)
    raise HTTPException(status_code=403, detail="Invalid verification token")


@api.post("/api/webhook/whatsapp")
async def whatsapp_webhook(payload: WhatsAppWebhookPayload):
    text_body = (payload.text or "").strip()
    sender = (payload.sender_name or payload.phone or "Unknown").strip()
    if not text_body:
        return {"status": "ignored", "reason": "empty message"}

    try:
        is_financial = is_money_message.invoke(text_body)
    except PrivateModelError as exc:
        raise HTTPException(
            status_code=503,
            detail="Private message classifier is unavailable; this message was not processed.",
        ) from exc

    if not is_financial:
        return {"status": "ignored", "reason": "non-financial message"}

    try:
        state = {
            "messages": [HumanMessage(content=text_body)],
            "auto_save": True,
            "agent_trace": [],
            "needs_confirmation": False,
            "sender_name": sender,
            "from_me": payload.from_me,
            "source": "whatsapp_live",
            "phone": payload.phone,
        }
        result = whatsapp_langgraph_app.invoke(state)
        reply = _last_assistant_text(result.get("messages", []))
        order_data = result.get("order_data") or {}
        saved = bool(
            isinstance(order_data, dict)
            and order_data.get("is_transaction", True)
            and reply.startswith("Saved ")
        )
        event_status = "SAVED" if saved else "IGNORED"
        event = record_webhook_event(
            sender_name=sender,
            phone=payload.phone,
            from_me=payload.from_me,
            raw_text="",
            status=event_status,
            summary=reply,
        )
        return {
            "status": event_status.lower(),
            "active_agent": _as_agent(result.get("active_agent")).value,
            "summary": reply,
            "event": event,
        }
    except Exception as exc:
        record_webhook_event(
            sender_name=sender,
            phone=payload.phone,
            from_me=payload.from_me,
            raw_text="",
            status="ERROR",
            summary=str(exc),
        )
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# In-memory bridge status (single bridge instance pushes updates)
_bridge_status: dict = {"status": "Starting", "qr": None, "error": None}
_bridge_command: dict = {"action": None}


@api.post("/api/bridge/status")
async def update_bridge_status(payload: WhatsAppBridgeStatus):
    global _bridge_status
    _bridge_status = {
        "status": payload.status,
        "qr": payload.qr,
        "error": payload.error,
    }
    return {"ok": True}


@api.get("/api/bridge/status", response_model=WhatsAppBridgeStatus)
async def get_bridge_status():
    return WhatsAppBridgeStatus(**_bridge_status)


@api.get("/api/bridge/command")
async def get_bridge_command():
    return _bridge_command


@api.post("/api/bridge/reset")
async def reset_bridge():
    global _bridge_command, _bridge_status
    _bridge_command = {"action": "reset"}
    _bridge_status = {"status": "Resetting", "qr": None, "error": None}
    return {"ok": True}


@api.post("/api/bridge/ack")
async def ack_bridge_command():
    global _bridge_command
    _bridge_command = {"action": None}
    return {"ok": True}


@api.get("/api/webhook/events", response_model=list[WebhookEventResponse])
async def get_webhook_events(limit: int = 25):
    try:
        return [WebhookEventResponse(**row) for row in fetch_webhook_events(limit)]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@api.get("/api/orders", response_model=OrderListResponse)
async def get_orders(status: Optional[str] = None, direction: Optional[str] = None):
    try:
        filter_value = status.upper() if status else "all"
        if status and status.upper() not in {"PAID", "PENDING"}:
            raise HTTPException(status_code=400, detail="status must be PAID or PENDING")
        if direction and direction.upper() not in {"RECEIVABLE", "PAYABLE"}:
            raise HTTPException(status_code=400, detail="direction must be RECEIVABLE or PAYABLE")
        rows = fetch_orders(status, direction)
        return OrderListResponse(
            orders=[OrderResponse(**row) for row in rows],
            filter=filter_value,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@api.get("/api/stats", response_model=StatsResponse)
async def get_stats():
    try:
        return StatsResponse(**fetch_stats())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@api.post("/api/orders", response_model=dict)
async def create_order(payload: OrderCreate):
    try:
        message = save_order.invoke(
            {
                "customer_name": payload.customer_name,
                "items": [item.model_dump() for item in payload.items],
                "payment_status": payload.payment_status.value,
                "raw_text": payload.raw_text or "",
                "direction": payload.direction.value,
                "source": payload.source,
            }
        )
        if message.startswith("Error"):
            raise HTTPException(status_code=400, detail=message)
        return {"message": message}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@api.put("/api/orders/{order_id}/status")
async def update_status(order_id: int, payload: StatusUpdate):
    try:
        result = set_order_status(order_id, payload.payment_status.value)
        if "not found" in result:
            raise HTTPException(status_code=404, detail=result)
        return {"message": result}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@api.delete("/api/orders/{order_id}")
async def remove_order(order_id: int):
    try:
        result = delete_order(order_id)
        if "not found" in result:
            raise HTTPException(status_code=404, detail=result)
        return {"message": result}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    uvicorn.run("main:api", host=host, port=port, reload=False)
