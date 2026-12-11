import datetime
import enum
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum as SQLEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
    func,
    text,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SQLITE = f"sqlite:///{(BASE_DIR / 'sql_app.db').as_posix()}"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_SQLITE)

# Normalize Render/Neon postgres:// URLs to postgresql:// for SQLAlchemy 2.0
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# Clean up query params that cause issues with psycopg2 (like channel_binding or mismatching endpoint options)
if "?" in DATABASE_URL:
    base_url, query = DATABASE_URL.split("?", 1)
    params = [p for p in query.split("&") if not p.startswith("channel_binding") and not p.startswith("options=")]
    if params:
        DATABASE_URL = f"{base_url}?{'&'.join(params)}"
    else:
        DATABASE_URL = base_url

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class PaymentStatus(str, enum.Enum):
    PAID = "PAID"
    PENDING = "PENDING"


class OrderDirection(str, enum.Enum):
    RECEIVABLE = "RECEIVABLE"  # Lena hai (they owe me)
    PAYABLE = "PAYABLE"        # Dena hai (I owe them)


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    phone = Column(String, nullable=True)

    orders = relationship("Order", back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    raw_text = Column(String, nullable=True)
    item_name = Column(String, nullable=False)
    quantity = Column(String, nullable=False)
    price = Column(Float, nullable=False)
    payment_status = Column(SQLEnum(PaymentStatus), default=PaymentStatus.PENDING)
    direction = Column(SQLEnum(OrderDirection), default=OrderDirection.RECEIVABLE)
    source = Column(String, default="chat")
    created_at = Column(DateTime, default=_utc_now)

    customer = relationship("Customer", back_populates="orders")


class WebhookEvent(Base):
    __tablename__ = "webhook_events"

    id = Column(Integer, primary_key=True, index=True)
    sender_name = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    from_me = Column(Boolean, default=False)
    raw_text = Column(String, nullable=False)
    status = Column(String, default="IGNORED")  # SAVED | IGNORED | ERROR
    summary = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utc_now)


def init_db():
    Base.metadata.create_all(bind=engine)
    if DATABASE_URL.startswith("sqlite"):
        with engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(orders)")).fetchall()}
            if "direction" not in cols:
                conn.execute(
                    text("ALTER TABLE orders ADD COLUMN direction VARCHAR(20) DEFAULT 'RECEIVABLE'")
                )
            if "source" not in cols:
                conn.execute(text("ALTER TABLE orders ADD COLUMN source VARCHAR(32) DEFAULT 'chat'"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def order_to_dict(order: Order) -> dict:
    direction_val = (
        order.direction.value
        if isinstance(order.direction, OrderDirection)
        else str(order.direction or OrderDirection.RECEIVABLE.value)
    )
    return {
        "id": order.id,
        "customer_name": order.customer.name if order.customer else "Unknown",
        "items": [
            {
                "item_name": order.item_name,
                "quantity": order.quantity,
                "price": float(order.price),
            }
        ],
        "total_price": float(order.price),
        "payment_status": order.payment_status.value
        if isinstance(order.payment_status, PaymentStatus)
        else str(order.payment_status),
        "direction": direction_val,
        "source": order.source or "chat",
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "raw_text": order.raw_text,
    }


def fetch_orders(status: str | None = None, direction: str | None = None) -> list[dict]:
    db = SessionLocal()
    try:
        query = db.query(Order).join(Customer).order_by(Order.created_at.desc())
        if status:
            status_enum = PaymentStatus(status.upper())
            query = query.filter(Order.payment_status == status_enum)
        if direction:
            dir_enum = OrderDirection(direction.upper())
            query = query.filter(Order.direction == dir_enum)
        return [order_to_dict(order) for order in query.all()]
    finally:
        db.close()


def fetch_stats() -> dict:
    db = SessionLocal()
    try:
        today = _utc_now().date()
        start = datetime.datetime.combine(today, datetime.time.min)

        total_sales_today = (
            db.query(func.coalesce(func.sum(Order.price), 0.0))
            .filter(Order.created_at >= start)
            .scalar()
        )
        total_pending = (
            db.query(func.coalesce(func.sum(Order.price), 0.0))
            .filter(Order.payment_status == PaymentStatus.PENDING)
            .scalar()
        )
        total_receivable = (
            db.query(func.coalesce(func.sum(Order.price), 0.0))
            .filter(
                Order.payment_status == PaymentStatus.PENDING,
                Order.direction == OrderDirection.RECEIVABLE,
            )
            .scalar()
        )
        total_payable = (
            db.query(func.coalesce(func.sum(Order.price), 0.0))
            .filter(
                Order.payment_status == PaymentStatus.PENDING,
                Order.direction == OrderDirection.PAYABLE,
            )
            .scalar()
        )
        unpaid_customers = (
            db.query(func.count(func.distinct(Order.customer_id)))
            .filter(Order.payment_status == PaymentStatus.PENDING)
            .scalar()
        )
        total_orders = db.query(func.count(Order.id)).scalar()
        paid_today = (
            db.query(func.coalesce(func.sum(Order.price), 0.0))
            .filter(Order.payment_status == PaymentStatus.PAID, Order.created_at >= start)
            .scalar()
        )
        return {
            "total_sales_today": float(total_sales_today or 0),
            "total_pending": float(total_pending or 0),
            "total_receivable": float(total_receivable or 0),
            "total_payable": float(total_payable or 0),
            "unpaid_customer_count": int(unpaid_customers or 0),
            "total_orders": int(total_orders or 0),
            "paid_today": float(paid_today or 0),
        }
    finally:
        db.close()


def record_webhook_event(
    sender_name: str,
    phone: str,
    from_me: bool,
    raw_text: str,
    status: str,
    summary: str,
) -> dict:
    db = SessionLocal()
    try:
        event = WebhookEvent(
            sender_name=sender_name,
            phone=phone,
            from_me=from_me,
            raw_text=raw_text,
            status=status,
            summary=summary,
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return {
            "id": event.id,
            "sender_name": event.sender_name,
            "phone": event.phone,
            "from_me": event.from_me,
            "raw_text": event.raw_text,
            "status": event.status,
            "summary": event.summary,
            "created_at": event.created_at.isoformat() if event.created_at else None,
        }
    finally:
        db.close()


def fetch_webhook_events(limit: int = 25) -> list[dict]:
    db = SessionLocal()
    try:
        rows = (
            db.query(WebhookEvent)
            .order_by(WebhookEvent.created_at.desc(), WebhookEvent.id.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": r.id,
                "sender_name": r.sender_name,
                "phone": r.phone,
                "from_me": r.from_me,
                "raw_text": r.raw_text,
                "status": r.status,
                "summary": r.summary,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    finally:
        db.close()
