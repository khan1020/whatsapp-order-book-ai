import os
from typing import Any, Optional

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# Precedence: Streamlit secrets (Streamlit Cloud) -> Environment variable -> Fallback to localhost
try:
    if hasattr(st, "secrets") and "API_BASE_URL" in st.secrets:
        API_BASE_URL = st.secrets["API_BASE_URL"]
    else:
        API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
except Exception:
    API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")


def _normalize_api_base_url(value: Any) -> str:
    url = str(value or "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url or "http://localhost:8000"


API_BASE_URL = _normalize_api_base_url(API_BASE_URL)


def chat(message: str, thread_id: str, auto_save: bool = False) -> dict[str, Any]:
    try:
        response = requests.post(
            f"{API_BASE_URL}/api/chat",
            json={"message": message, "thread_id": thread_id, "auto_save": auto_save},
            timeout=60,
        )
        if response.status_code == 200:
            payload = response.json()
            payload["ok"] = True
            return payload
        return {
            "ok": False,
            "response": f"Backend error ({response.status_code}): {response.text}",
            "active_agent": "Supervisor",
            "agent_trace": [],
            "needs_confirmation": False,
            "data": None,
        }
    except requests.RequestException as exc:
        return {
            "ok": False,
            "response": (
                f"Cannot reach the API at {API_BASE_URL}. "
                f"Start the backend with `python main.py` in the backend folder. ({exc})"
            ),
            "active_agent": "Supervisor",
            "agent_trace": [],
            "needs_confirmation": False,
            "data": None,
        }


def get_orders(status: Optional[str] = None) -> list[dict[str, Any]]:
    try:
        params = {"status": status} if status and status != "all" else {}
        response = requests.get(f"{API_BASE_URL}/api/orders", params=params, timeout=10)
        if response.status_code == 200:
            return response.json().get("orders", [])
        return []
    except requests.RequestException:
        return []


def get_stats() -> dict[str, Any]:
    empty = {
        "total_sales_today": 0,
        "total_pending": 0,
        "total_receivable": 0,
        "total_payable": 0,
        "unpaid_customer_count": 0,
        "total_orders": 0,
        "paid_today": 0,
    }
    try:
        response = requests.get(f"{API_BASE_URL}/api/stats", timeout=10)
        if response.status_code == 200:
            return response.json()
        return empty
    except requests.RequestException:
        return empty


def _parse_mutation(response: requests.Response) -> dict[str, Any]:
    if response.ok:
        data = response.json()
        data["ok"] = True
        return data
    try:
        detail = response.json().get("detail", response.text)
    except ValueError:
        detail = response.text
    return {"ok": False, "message": f"Error ({response.status_code}): {detail}"}


def set_status(order_id: int, payment_status: str) -> dict[str, Any]:
    try:
        response = requests.put(
            f"{API_BASE_URL}/api/orders/{order_id}/status",
            json={"payment_status": payment_status},
            timeout=10,
        )
        return _parse_mutation(response)
    except requests.RequestException as exc:
        return {"ok": False, "message": str(exc)}


def create_order(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        response = requests.post(f"{API_BASE_URL}/api/orders", json=payload, timeout=10)
        return _parse_mutation(response)
    except requests.RequestException as exc:
        return {"ok": False, "message": str(exc)}


def remove_order(order_id: int) -> dict[str, Any]:
    try:
        response = requests.delete(f"{API_BASE_URL}/api/orders/{order_id}", timeout=10)
        return _parse_mutation(response)
    except requests.RequestException as exc:
        return {"ok": False, "message": str(exc)}


def health() -> tuple[bool, Any]:
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=5)
        if response.status_code == 200:
            return True, response.json()
        return False, {"status": response.status_code, "body": response.text}
    except requests.RequestException as exc:
        return False, str(exc)


def get_webhook_events(limit: int = 20) -> list[dict[str, Any]]:
    try:
        response = requests.get(
            f"{API_BASE_URL}/api/webhook/events", params={"limit": limit}, timeout=10
        )
        if response.status_code == 200:
            return response.json()
        return []
    except requests.RequestException:
        return []
