from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PaymentStatus(str, Enum):
    PAID = "PAID"
    PENDING = "PENDING"


class OrderDirection(str, Enum):
    RECEIVABLE = "RECEIVABLE"
    PAYABLE = "PAYABLE"


class AgentType(str, Enum):
    SUPERVISOR = "Supervisor"
    PARSING = "ParsingAgent"
    ACCOUNTING = "AccountingAgent"
    INQUIRY = "InquiryAgent"


class ChatRequest(BaseModel):
    message: str
    thread_id: Optional[str] = "default"
    auto_save: bool = False


class ChatResponse(BaseModel):
    response: str
    active_agent: AgentType
    data: Optional[Dict[str, Any]] = None
    agent_trace: List[str] = Field(default_factory=list)
    needs_confirmation: bool = False


class OrderItem(BaseModel):
    item_name: str
    quantity: str
    price: float


class OrderCreate(BaseModel):
    customer_name: str
    items: List[OrderItem]
    payment_status: PaymentStatus = PaymentStatus.PENDING
    direction: OrderDirection = OrderDirection.RECEIVABLE
    source: str = "manual"
    raw_text: Optional[str] = None


class OrderResponse(BaseModel):
    id: int
    customer_name: str
    customer_phone: Optional[str] = None
    items: List[OrderItem]
    total_price: float
    payment_status: PaymentStatus
    direction: OrderDirection = OrderDirection.RECEIVABLE
    source: str = "chat"
    created_at: Optional[datetime] = None
    raw_text: Optional[str] = None


class OrderListResponse(BaseModel):
    orders: List[OrderResponse]
    filter: str = "all"


class StatsResponse(BaseModel):
    total_sales_today: float
    total_pending: float
    total_receivable: float = 0.0
    total_payable: float = 0.0
    unpaid_customer_count: int
    total_orders: int
    paid_today: float


class StatusUpdate(BaseModel):
    payment_status: PaymentStatus


class WhatsAppWebhookPayload(BaseModel):
    sender_name: Optional[str] = None
    phone: str
    text: str
    from_me: bool = False
    timestamp: Optional[str] = None


class WebhookEventResponse(BaseModel):
    id: int
    sender_name: str
    phone: str
    from_me: bool
    raw_text: str
    status: str
    summary: Optional[str] = None
    created_at: Optional[datetime] = None


class WhatsAppBridgeStatus(BaseModel):
    status: str = "Starting"
    qr: Optional[str] = None
    error: Optional[str] = None
