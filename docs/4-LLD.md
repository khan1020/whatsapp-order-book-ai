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
| raw_text | String | Original text for eligible non-WhatsApp sources; blank for live WhatsApp |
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
| raw_text | String | Blank for WhatsApp messages; message content is not retained |
| status | String | `SAVED`, `IGNORED`, or `ERROR` |
| summary | String | Agent result |
| created_at | DateTime | UTC event time |

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Backend health, chat provider name, and private-classifier configuration |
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

Frontend chat uses `MemorySaver` with a request thread ID. The WhatsApp webhook
invokes a separate compiled graph without a checkpointer, so message text is not
retained in conversation memory.

## Tools

- `parse_message_structured`: Uses the private Ollama service to extract structured transaction fields; no public LLM or regex fallback.
- `is_money_message`: Uses the private Ollama service for semantic intent classification without fixed keywords.
- `save_order`: Creates customer and order rows.
- `get_unpaid_orders`: Lists pending entries and receivable/payable totals.
- `get_customer_balance`: Gets a named customer's pending balance.
- `get_sales_summary`: Returns sales and pending totals.
- `mark_order_paid` and `mark_order_pending`: Change payment status.
- `set_order_status`: Shared status update implementation.
- `delete_order`: Removes an entry.
- `get_all_orders`: Lists every entry.

## WhatsApp Bridge

`whatsapp-bridge/index.js` runs locally and uses Baileys to link the WhatsApp session. It forwards messages and live events to `API_BASE_URL/api/webhook/whatsapp`. The QR is printed only in the local terminal, and session credentials are stored in `whatsapp-bridge/auth_info/`.

The backend sends each message to a private Railway Ollama service for semantic classification. Non-financial and uncertain messages are ignored without being persisted. Financial messages are parsed by the same private service; only structured ledger fields are saved. The live WhatsApp path bypasses provider-hosted LLM routing, and the bridge does not log message content or contact identifiers. Configure `PRIVATE_LLM_BASE_URL` as a `.railway.internal` URL on the backend, with matching `PRIVATE_LLM_MODEL` values on both services. The Streamlit UI does not poll the bridge or display the QR.
