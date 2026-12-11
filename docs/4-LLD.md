# Low-Level Design

## Database

The application supports SQLite locally and PostgreSQL, including Neon, through `DATABASE_URL`.

### customers
| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| name | String | Unique customer name |
| phone | String | Optional WhatsApp phone |

### orders
| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| customer_id | Integer | Foreign key to customers |
| raw_text | String | Original message |
| item_name | String | Item or transaction reason |
| quantity | String | Quantity or unit |
| price | Float | Amount in Pakistani rupees |
| payment_status | Enum | `PAID` or `PENDING` |
| direction | Enum | `RECEIVABLE` or `PAYABLE` |
| source | String | `chat`, `manual`, or `whatsapp_live` |
| created_at | DateTime | UTC creation time |

### webhook_events
| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| sender_name | String | Sender display name |
| phone | String | Sender phone |
| from_me | Boolean | Outgoing message flag |
| raw_text | String | Incoming or outgoing text |
| status | String | `SAVED`, `IGNORED`, or `ERROR` |
| summary | String | Agent result |
| created_at | DateTime | UTC event time |

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Backend health |
| POST | `/api/chat` | Send a message through LangGraph |
| GET | `/api/orders` | List orders by status and direction |
| POST | `/api/orders` | Create a manual entry |
| PUT | `/api/orders/{order_id}/status` | Set `PAID` or `PENDING` |
| DELETE | `/api/orders/{order_id}` | Delete an entry |
| GET | `/api/stats` | Dashboard totals |
| GET or POST | `/api/webhook/whatsapp` | Webhook verification or WhatsApp bridge events |
| GET | `/api/webhook/events` | Recent WhatsApp event feed |

## LangGraph State

The workflow uses `AgentState` with chat messages, `next_agent`, parsed order data, pending confirmation data, active agent, agent trace, WhatsApp sender fields, source, phone, and auto-save mode.

`MemorySaver` uses the request `thread_id` or the WhatsApp phone-derived thread ID.

## Tools

- `parse_message_structured`: Parses text with an configured LLM or regex fallback.
- `is_money_message`: Filters casual or non-financial WhatsApp messages.
- `save_order`: Creates customer and order rows.
- `get_unpaid_orders`: Lists pending entries and receivable/payable totals.
- `get_customer_balance`: Gets a named customer's pending balance.
- `get_sales_summary`: Returns sales and pending totals.
- `mark_order_paid` and `mark_order_pending`: Change payment status.
- `set_order_status`: Shared status update implementation.
- `delete_order`: Removes an entry.
- `get_all_orders`: Lists every entry.

## WhatsApp Bridge

`whatsapp-bridge/index.js` runs as a Railway service and uses Baileys to link the WhatsApp session. It forwards financial messages and live events to `API_BASE_URL/api/webhook/whatsapp`. Set `AUTH_DIR` to a directory on the service's persistent volume so credentials survive restarts.

The bridge exposes `/health` and a bearer-token-protected `GET /api/status`. The latter returns the current connection state and temporary QR image. The Streamlit server polls it using `BRIDGE_STATUS_URL` and `BRIDGE_API_TOKEN`; the browser never receives the bridge token. QR display requires Google OIDC sign-in and an allowlisted email (`PAIRING_ALLOWED_EMAILS`).
