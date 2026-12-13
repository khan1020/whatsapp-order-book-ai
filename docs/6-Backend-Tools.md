# Backend Tool Reference

This guide documents the database tools used by the LangGraph agents and the
WhatsApp webhook. Implementations are in [`backend/tools.py`](../backend/tools.py);
agent tool assignments and inquiry routing are in
[`backend/agents.py`](../backend/agents.py).

## Agent tools

| Tool | Agent | Purpose |
|---|---|---|
| `save_order` | AccountingAgent | Creates or reuses a customer and saves one database entry per item. |
| `get_unpaid_orders` | AccountingAgent, InquiryAgent | Lists pending entries, optionally filtered by customer name, and totals payable/receivable amounts. |
| `mark_order_paid` | AccountingAgent | Marks one entry PAID by its order ID. |
| `mark_order_pending` | AccountingAgent | Marks one entry PENDING by its order ID. |
| `mark_customer_order_status` | AccountingAgent | Updates one uniquely matched contact entry; requests an order ID when multiple entries match. |
| `get_all_orders` | AccountingAgent | Lists all entries, newest first. |
| `get_sales_summary` | AccountingAgent, InquiryAgent | Reports today's sales, paid sales, payable/receivable totals, unpaid contacts, and all-time entry count. |
| `get_customer_balance` | InquiryAgent | Reports both pending directions and entry counts for a named contact. |
| `get_ledger_summary` | InquiryAgent | Reports pending balances and counts, optionally filtered by contact and direction. |
| `get_order_history` | InquiryAgent | Searches saved history with optional contact, status, direction, and pagination filters. |

### Write tools

`save_order` accepts `customer_name`, `items`, `payment_status` (`PENDING` by
default), `raw_text`, `direction` (`RECEIVABLE` by default), `source`, and an
optional `phone`. Each item can contain `item_name`, `quantity`, and `price`.
The tool returns saved entry IDs and totals; invalid database operations return
an error message.

`mark_order_paid` and `mark_order_pending` each require `order_id`. They change
only that entry's payment status and return a not-found message for an unknown
ID. Natural-language requests such as “make Muneeb paid” can update a contact
when exactly one entry is eligible; if there are multiple eligible entries, the
agent asks the user to select an order ID rather than changing them all.

### Read tools

`get_unpaid_orders(customer_name=None)` lists only PENDING entries and shows
the totals to receive (RECEIVABLE / *lena hai*) and to pay (PAYABLE / *dena
hai*). It does not filter by direction.

`get_customer_balance(customer_name)` returns both directions for that
customer, including pending entry counts.

`get_ledger_summary(customer_name=None, direction=None,
include_top_contacts=False)` reports pending balances and counts for all
matching entries. Set `include_top_contacts=True` to include the highest
contact for the selected direction, or both directions when `direction` is
omitted. `direction` accepts `PAYABLE` (you owe the contact) or `RECEIVABLE`
(the contact owes you). When a requested
direction has no entries but the contact has a balance in the other direction,
the response says so and shows that balance rather than implying the contact
has no ledger history. A direction-filtered result is ordered by the selected
balance; without a direction, contacts are ordered by combined pending balance.

`get_order_history(customer_name=None, payment_status=None, direction=None,
limit=100, offset=0)` searches PAID and PENDING history. `payment_status`
accepts `PAID`, `PENDING`, or `ALL`; `direction` accepts `PAYABLE`,
`RECEIVABLE`, or `ALL`. The tool reports counts and totals for all matching
entries, then displays the newest entries on the requested page. `limit` must
be 1–100 and `offset` must be non-negative.

`get_all_orders()` is an unfiltered dashboard-style listing. `get_sales_summary()`
uses the database's current-day statistics and is not a lifetime sales report.

## Webhook filter and parser

`is_money_message(text)` asks the self-hosted private language model to classify
the meaning of the complete message. It does not rely on amount tokens, fixed
Roman Urdu phrases, sender role, or keyword lists. The classifier returns only
`financial`, `non_financial`, or `uncertain`; only `financial` proceeds.
`non_financial` and `uncertain` messages are ignored without being written to
the database or conversation memory. If the private model is unavailable, the
webhook fails closed instead of falling back to a cloud model or keyword rules.

`parse_message_structured(text, sender_name=None, from_me=None)` is an internal
parser helper, not an agent tool. It uses the same self-hosted model to extract
the transaction fields. For live WhatsApp messages, the app bypasses external
LLM routing and parsing, uses an ephemeral graph without conversation memory,
and does not save the original message text. Sender metadata is used only to
map the inferred debt direction to the shop owner's perspective; it is not used
to decide whether the message is financial.

The private model runs as a Railway service with no public domain. Configure
`PRIVATE_LLM_BASE_URL` to its `.railway.internal` address and set the same
`PRIVATE_LLM_MODEL` value on the model and backend services. The classifier
service has no tools and emits only a validated label. System prompts are
defense-in-depth, not a guarantee by themselves; privacy depends on private
networking, strict structured outputs, no raw-message logging, and not routing
live WhatsApp messages through provider-hosted LLMs.

## Natural-language inquiry handling

For clear named balance questions, routing extracts the contact and requested
direction from the user's wording and applies them to the database tool call,
even if the model's proposed tool arguments omit or misread them. Examples:

| User question | Database query |
|---|---|
| “How much do I owe Muneeb?” | Muneeb's PAYABLE balance |
| “How much Muneeb has to give me?” | Muneeb's RECEIVABLE balance |
| “Who owes me the most?” | Highest pending RECEIVABLE contact |
| “Show highest balance.” | Highest contact in both directions |
| “Show pending balance of Muneeb.” | Muneeb's pending balance, excluding other contacts |
| “Give Finch money details.” | Finch's saved transaction history |
| “Make Muneeb paid.” | Marks a single eligible Muneeb entry paid, or asks for an order ID |

Ranking questions use the requested direction and return the highest matching
contact; if the wording does not specify a direction, both payable and
receivable leaders are shown. Contact filters use a case-insensitive name
substring match. If names are not unique under that filter, a balance or
history result can include more than one matching customer. Balance and history
answers come from database results, not model-generated estimates.

The WhatsApp bridge resolves contact names through cached JID, phone-number,
and LID aliases, preferring a saved contact name over the WhatsApp profile name.
When Baileys supplies a phone-number JID alongside a LID, the phone-number JID
is used for the stored contact phone.

## Related internal database helpers

`set_order_status(order_id, status)` and `delete_order(order_id)` are called by
the backend API but are not exposed as LangGraph agent tools. Deletion is
therefore not available through an agent tool call.
