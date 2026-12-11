# Project Audit & Context — WhatsApp Order Book

> **Purpose:** Complete audit and persistent context file for future sessions. If conversation history or tokens are wiped, read this file first to understand the project state, architecture, inconsistencies, and remaining tasks.

---

## 1. Full Project Audit (Where It Started vs. Current State)

### 1.1 Original Project & Capstone Requirements (`project ToDos.txt`)
- **Goal:** Full-stack multi-agent AI application (**WhatsApp Order Book**) solving a real-world problem using a **LangGraph Supervisor-Subagent** architecture.
- **Required Components:**
  1. **Multi-Agent System (LangGraph Supervisor):** Central Supervisor + >= 2 specialized sub-agents + state management + `MemorySaver` checkpointer + error handling.
  2. **Backend API (FastAPI):** Clean REST endpoints with Pydantic validation.
  3. **Frontend Application (Streamlit):** Chat interface showing active sub-agent/tool routing + order dashboard.
  4. **Code Quality & Docs:** `.env.example` (no hardcoded keys), `README.md`, and `docs/` (`1-TRD.md` through `5-UI_UX_Brief.md`).
  5. **Submission Deliverables (User-managed):** PDF (<10 MB) with GitHub link, architecture diagram, UI screenshots showing multi-agent routing, and 2–3 min video walkthrough.

### 1.2 What Was Fixed & Built During Audit
1. **Backend Bug Fixes:**
   - Fixed stale `pending_order` state leak in `backend/agents.py` (abandoning a confirmation prompt by asking another question now clears `pending_order`).
   - Trimmed `supervisor_agent` routing message history to clean text messages (`HumanMessage`/`AIMessage` without `tool_calls`).
   - Added `UNIT_WORDS` exclusion in `backend/tools.py` so unit tokens (`kg`, `liter`, `pcs`) are never misclassified as customer names.
   - Replaced deprecated `datetime.datetime.utcnow` with timezone-aware UTC (`_utc_now()`) in `backend/database.py`.
2. **Real-Time WhatsApp Integration (Free Stack):**
   - Built `whatsapp-bridge/` (`index.js` + `package.json`) using `@whiskeysockets/baileys` + `qrcode-terminal` (Node.js v22, `npm install` completed with 0 vulnerabilities).
   - Added `POST /api/webhook/whatsapp`, `GET /api/webhook/whatsapp` (Meta verification), and `GET /api/webhook/events` in `backend/main.py`.
   - Extended `backend/database.py`, `backend/schemas.py`, `backend/tools.py`, and `backend/agents.py` to support **two-way ledger tracking**:
     - `RECEIVABLE` (*Lena hai* — customer orders, outgoing easy-load/udhari).
     - `PAYABLE` (*Dena hai* — incoming udhari claims).
   - Added free LLM provider support (`GEMINI_API_KEY` and `GROQ_API_KEY`) in `backend/llm.py` alongside `ANTHROPIC_API_KEY` and `OPENAI_API_KEY`, plus an enhanced Roman Urdu regex fallback.
3. **Frontend UI Upgrades (Streamlit 1.68.0):**
   - Dual Light/Dark WhatsApp-inspired theme in `frontend/.streamlit/config.toml`.
   - Fixed stale `paid_<id>` toggle state and `nl_query` repeated LLM call bug in `frontend/app_pages/dashboard.py`.
   - Added 4-card `st.grid` KPIs (`To receive`, `To pay`, `Today's total`, `Unpaid contacts`), 2 `st.echarts_chart` analytics charts, `Cards` / `Table` view switcher, `@st.fragment(run_every="5s")` live sync, and a **Live WhatsApp webhook feed** expander.
   - Upgraded `frontend/app_pages/chat.py` with suggestion pills, nested `type="step"` agent trace, extracted order preview card, and batch-import progress bar.

---

## 2. Inconsistencies & Gaps Check (UI, Backend, Database, Docs)

### 2.1 Verified Consistent
- **Database (`backend/sql_app.db`):** Verified on disk via `sqlite3` `PRAGMA table_info`:
  - `customers`: `id`, `name`, `phone`
  - `orders`: `id`, `customer_id`, `raw_text`, `item_name`, `quantity`, `price`, `payment_status`, `created_at`, `direction`, `source`
  - `webhook_events`: `id`, `sender_name`, `phone`, `from_me`, `raw_text`, `status`, `summary`, `created_at`
- **Backend <-> Frontend API Contract:** All endpoints called by `frontend/api_client.py` (`/health`, `/api/chat`, `/api/orders`, `/api/stats`, `/api/orders/{id}/status`, `/api/orders` `POST`, `/api/orders/{id}` `DELETE`, `/api/webhook/events`) match `backend/main.py` and `backend/schemas.py`.
- **Frontend Dependencies:** Added `pandas>=2.0.0` explicitly to `frontend/requirements.txt`.

### 2.2 Remaining Inconsistencies / Gaps to Know
1. **Free LLM Python Packages Not Installed Yet:**
   - `backend/requirements.txt` lists `langchain-google-genai>=2.0.0` and `langchain-groq>=0.2.0`, but `pip list` showed neither is currently installed in the local Python 3.13 environment. Until installed (and a `.env` key is added), `backend/llm.py` falls back to regex/heuristic mode (`has_llm_key() == False`).
2. **No `.env` File Created Yet:**
   - Neither `.env` nor `backend/.env` exists yet (`.env.example` is the template).
3. **Docs Partially Behind Newest Features:**
   - `docs/1-TRD.md`, `docs/3-HLD.md`, and `README.md` were updated for Streamlit + Baileys, **but** `docs/4-LLD.md` and `docs/5-UI_UX_Brief.md` have not yet been updated to document `direction` (`RECEIVABLE`/`PAYABLE`), `source`, `webhook_events`, `/api/webhook/whatsapp`, and the `whatsapp-bridge/` service.
4. **Settings Page (`frontend/app_pages/settings.py`):**
   - Still describes the original 4-agent + SQLite setup and does not yet display a WhatsApp Bridge status/instructions card or active LLM provider indicator.
5. **WhatsApp `.txt` Upload in `chat.py`:**
   - Attaching a `.txt` file in `st.chat_input` sends the entire file content as one `/api/chat` message (best for 1 order; multi-line exports should use the **Batch import** expander).

---

## 3. Architecture & How It Works End-to-End

```
WhatsApp (Incoming + Outgoing)
   │  (QR-linked Baileys Node.js bridge: whatsapp-bridge/index.js)
   ▼
POST /api/webhook/whatsapp  (backend/main.py)
   │
   ▼
LangGraph Supervisor (backend/agents.py, MemorySaver)
   ├─ ParsingAgent  ──▶ parse_message_structured (Gemini/Groq/Anthropic/OpenAI or Regex)
   ├─ AccountingAgent ──▶ add_order_to_db, mark_order_paid/pending, get_unpaid_orders
   └─ InquiryAgent ──▶ get_customer_balance, get_sales_summary
   │
   ▼
SQLite (backend/sql_app.db) ◀── Polled every 5s by Streamlit Dashboard (@st.fragment)
```

---

## 4. WhatsApp Ban / Block Risk Assessment

- **Is there risk?** Yes — `@whiskeysockets/baileys` uses the unofficial WhatsApp Web protocol, which is against WhatsApp's Terms of Service.
- **How risky is this setup?** **Low for personal/demo testing, NOT zero:**
  - `whatsapp-bridge/index.js` is **strictly passive/read-only** (it never sends auto-replies, bulk messages, or spam, which are the primary triggers for automated bans).
  - `ALLOW_GROUPS` defaults to `false` to keep message volume low.
- **Best practices:**
  1. Use a **secondary/test WhatsApp number** for demos if possible.
  2. **Never** add auto-reply loops or bulk messaging to `whatsapp-bridge/index.js`.
  3. For real production customers, switch to the official **Meta WhatsApp Cloud API** (supported by `GET` and `POST /api/webhook/whatsapp`).

---

## 5. What Needs To Be Done Next (Checklist)

- [ ] Install free LLM packages & configure `.env`:
  ```bash
  pip install -r backend/requirements.txt
  copy .env.example backend\.env
  # Add GEMINI_API_KEY or GROQ_API_KEY in backend\.env
  ```
- [ ] Start all 3 services and scan the Baileys QR code:
  1. `cd backend && python main.py`
  2. `cd whatsapp-bridge && npm start` (scan QR in WhatsApp → Linked Devices)
  3. `cd frontend && streamlit run app.py`
- [ ] Test real incoming & outgoing WhatsApp messages end-to-end and verify they appear in the Dashboard within 5 seconds.
- [ ] Sync `docs/4-LLD.md`, `docs/5-UI_UX_Brief.md`, and `frontend/app_pages/settings.py` with `direction`, `webhook_events`, and `whatsapp-bridge/`.
- [ ] Prepare Capstone PDF submission (GitHub link, architecture diagram, UI screenshots showing multi-agent routing, 2–3 min video walkthrough).
