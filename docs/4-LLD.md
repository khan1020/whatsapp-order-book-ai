# Low-Level Design (LLD) & Database Schema - WhatsApp Order Book

## 1. Database Schema

### 1.1 `customers` Table
| Column Name | Type | Constraints | Description |
|---|---|---|---|
| `id` | Integer | Primary Key, Auto Increment | Unique Customer ID |
| `name` | String | Not Null | Customer's name |
| `phone` | String | Optional | Customer's phone number |

### 1.2 `orders` Table
| Column Name | Type | Constraints | Description |
|---|---|---|---|
| `id` | Integer | Primary Key, Auto Increment | Unique Order ID |
| `customer_id` | Integer | Foreign Key (`customers.id`) | Link to Customer |
| `raw_text` | String | Optional | Original WhatsApp chat line |
| `item_name` | String | Not Null | Name of the product |
| `quantity` | String | Not Null | E.g., "2kg", "1 dozen" |
| `price` | Float | Not Null | Price of the item |
| `payment_status` | Enum | 'PAID', 'PENDING' | Status of payment |
| `created_at` | DateTime | Default UTC Now | Order placement time |

---

## 2. API Endpoints (FastAPI)

### 2.1 Post User Query / Chat
- **URL**: `/api/chat`
- **Method**: `POST`
- **Request Body**:
```json
{
  "message": "Ali ne 2kg sugar li 200 ki, payment pending hai",
  "thread_id": "user_session_123"
}
```
- **Response**:
```json
{
  "response": "Added 2kg Sugar for Ali (Rs. 200) - Status: Pending",
  "active_agent": "ParsingAgent",
  "data": {
    "customer": "Ali",
    "item": "Sugar",
    "price": 200,
    "status": "Pending"
  }
}
```

### 2.2 Get Orders
- **URL**: `/api/orders`
- **Method**: `GET`
- **Query Params**: `status` (optional: `PAID`, `PENDING`)
- **Response**:
```json
{
  "orders": [
    {
      "id": 1,
      "customer_name": "Ali",
      "items": [
        {
          "item_name": "Sugar",
          "quantity": "2kg",
          "price": 200
        }
      ],
      "total_price": 200,
      "payment_status": "PENDING",
      "created_at": "2026-12-09T12:00:00",
      "raw_text": "Ali ne 2kg sugar li 200 ki"
    }
  ],
  "filter": "all"
}
```

### 2.3 Create Order / Update Status / Delete / Stats
- `POST /api/orders`: Create a new order manually.
- `PUT /api/orders/{order_id}/pay`: Mark an order as `PAID`.
- `PUT /api/orders/{order_id}/status`: Toggle payment status (`PAID` / `PENDING`).
- `DELETE /api/orders/{order_id}`: Delete an order.
- `GET /api/stats`: Return today's sales, total pending receivables, unpaid customer count, total orders, and paid today.
- `GET /health`: Health check endpoint.

---

## 3. LangGraph Agent States & Tools

### 3.1 LangGraph State Definition
```python
class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    next_agent: str
    order_data: Optional[Dict[str, Any]]
    pending_order: Optional[Dict[str, Any]]
    active_agent: str
    auto_save: bool
    agent_trace: List[str]
    needs_confirmation: bool
    sender_name: Optional[str]
    from_me: Optional[bool]
    source: Optional[str]
    phone: Optional[str]
```

### 3.2 Tools Definition
1. `is_money_message(text: str)`: Pre-processing heuristic classifier that checks if an incoming WhatsApp message is a financial transaction before passing to LLM/agents.
2. `parse_roman_urdu_order(text: str)`: LLM/regex tool to output structured order JSON.
3. `add_order_to_db(customer_name: str, items: list, payment_status: str, raw_text: str, phone: str)`: Saves parsed order to SQLite/PostgreSQL with customer phone mapping.
4. `get_unpaid_orders(customer_name: str = None)`: Queries the DB for unpaid amounts.
5. `get_customer_balance(customer_name: str)`: Returns how much a named customer owes.
6. `get_sales_summary()`: Returns today's sales, pending receivables, and unpaid customer count.
7. `mark_order_paid(order_id: int)` / `mark_order_pending(order_id: int)`: Toggles order payment status.
8. `get_all_orders()`: Retrieves all orders for listing.
