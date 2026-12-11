# WhatsApp Order Book - Final Capstone Project

A full-stack AI application that transforms messy WhatsApp chat exports (Roman Urdu/English mixed) into structured order management with payment tracking.

## 🏗️ Architecture

```
┌─────────────┐     ┌─────────────┐     ┌──────────────────┐
│  Frontend   │────▶│   Backend   │────▶│  LangGraph       │
│  (Streamlit)│     │  (FastAPI)  │     │  + MemorySaver   │
└─────────────┘     └─────────────┘     └────────┬─────────┘
                                                  │
                    ┌─────────────┐     ┌─────────▼─────────┐
                    │  Database   │◀────│  Supervisor       │
                    │  (SQLite)   │     │  ├─ ParsingAgent  │
                    └─────────────┘     │  ├─ AccountingAgent│
                                        │  └─ InquiryAgent  │
                                        └──────────────────┘
```

## 📁 Project Structure

```
├── docs/
│   ├── 1-TRD.md           # Technical Requirement Document
│   ├── 2-PRD.md           # Product Requirements Document
│   ├── 3-HLD.md           # High Level Design
│   ├── 4-LLD.md           # Low Level Design & Schema
│   └── 5-UI_UX_Brief.md   # UI/UX Brief
├── backend/
│   ├── main.py            # FastAPI Server
│   ├── agents.py          # LangGraph Supervisor & Sub-Agents
│   ├── tools.py           # Agent tools and database operations
│   ├── llm.py             # Gemini, Groq, Anthropic, or OpenAI loader
│   ├── database.py        # SQLAlchemy Models & Queries
│   ├── schemas.py         # Pydantic Schemas
│   └── requirements.txt
├── frontend/
│   ├── app.py             # Streamlit Entrypoint & Navigation
│   ├── start.py           # Railway startup and OIDC config
│   ├── api_client.py      # FastAPI HTTP Client
│   ├── .streamlit/
│   │   └── config.toml    # Light/Dark WhatsApp Theme
│   ├── app_pages/
│   │   ├── chat.py        # Chat, Batch Import & Agent Trace
│   │   ├── dashboard.py   # KPIs, ECharts, Order Cards & Table
│   │   └── settings.py    # API Health, WhatsApp linking & Thread Memory
│   └── requirements.txt
├── whatsapp-bridge/
│   ├── index.js           # Railway Baileys bridge and protected QR status API
│   └── package.json
├── .env.example           # Environment variables template
└── README.md
```

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- Node.js 18+ (for the free real-time WhatsApp Baileys bridge)
- Free API Key for Google Gemini (`GEMINI_API_KEY`) or Groq (`GROQ_API_KEY`), or Anthropic/OpenAI (optional; regex fallback also works)

### 1. Backend Setup
```bash
cd backend
pip install -r requirements.txt
cp ../.env.example .env
# Edit .env and add a provider key, or leave keys unset for regex fallback
python main.py
```
Backend runs on `http://localhost:8000` - API docs at `http://localhost:8000/docs`

### 2. Frontend Setup
```bash
cd frontend
pip install -r requirements.txt
streamlit run app.py
```
Frontend runs on `http://localhost:8501`

### 3. WhatsApp Pairing on Railway

The deployed Settings page displays the live QR. Run the bridge as a separate Railway service from this repository:

1. Create a Railway service from the same GitHub repository and set its root directory to `whatsapp-bridge`. Use `npm ci` as the build command and `npm start` as the start command.
2. Attach a Railway volume mounted at `/data`. Set `AUTH_DIR=/data/auth_info` so the linked WhatsApp session survives service restarts.
3. Set these bridge-service variables:
   - `API_BASE_URL`: the public HTTPS URL of the FastAPI backend.
   - `BRIDGE_API_TOKEN`: a long random secret.
   - `AUTH_DIR=/data/auth_info`.
4. Generate a public domain for the bridge service. Its QR status endpoint is protected by `BRIDGE_API_TOKEN`.
5. In the frontend Railway service, set the start command to `python start.py` and configure:
   - `BRIDGE_STATUS_URL`: the bridge service's HTTPS domain.
   - `BRIDGE_API_TOKEN`: the same secret used by the bridge service.
   - `PAIRING_ALLOWED_EMAILS`: the Google account authorized to see the QR.
   - `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`: a Google OIDC web-client credential.
   - `STREAMLIT_AUTH_COOKIE_SECRET`: a separate long random secret.
   - `STREAMLIT_AUTH_REDIRECT_URI`: `https://<frontend-domain>/oauth2callback`.
6. Create a Google OAuth client of type **Web application** and add the exact redirect URI to its authorized redirect URIs.

Open **Settings → Connect WhatsApp**, sign in with the approved Google account, and scan the QR from **WhatsApp → Linked devices → Link a device**. The UI refreshes pairing status automatically. Keep the bridge service and its volume in Railway; do not commit authentication files or secrets.

## 🤖 Multi-Agent System

### Supervisor Agent
Routes incoming requests to the appropriate specialized agent based on intent classification.

### ParsingAgent
Specialized in extracting structured order data from Roman Urdu / mixed language WhatsApp text.
- Handles: "Ali ne 2kg sugar li 200 ki"
- Extracts: customer, item, quantity, price, payment status

### AccountingAgent
Performs database operations:
- Save new orders
- Mark orders as PAID
- Query pending/unpaid orders
- Show all orders (dashboard)

### InquiryAgent
Answers balances and sales questions with its own tools (`get_customer_balance`, `get_sales_summary`).

## 💬 Example Interactions

| User Input | Agent Flow | Result |
|------------|------------|--------|
| `"Ahmad 2kg atta 150 pending"` | Supervisor → ParsingAgent → AccountingAgent | Order saved to DB |
| `"Show pending orders"` | Supervisor → AccountingAgent | Lists unpaid orders |
| `"Mark order #5 paid"` | Supervisor → AccountingAgent | Updates DB |
| `"How much does Bilal owe?"` | Supervisor → InquiryAgent → AccountingAgent | Returns Bilal's pending total |

## 📊 Features

- ✅ **Roman Urdu Parsing**: Handles mixed-language WhatsApp text
- ✅ **Multi-Agent Architecture**: LangGraph Supervisor with specialized sub-agents
- ✅ **Persistent Memory**: Conversation state via LangGraph Checkpointer
- ✅ **Payment Tracking**: Toggle between PAID/PENDING
- ✅ **Dashboard UI**: KPI cards, ECharts analytics, Cards/Table view, paid/pending toggles, natural-language search, Light/Dark theme
- ✅ **Confirmation loop**: Parser asks before saving a new order
- ✅ **Checkpointer**: LangGraph `MemorySaver` keyed by `thread_id`
- ✅ **REST API**: FastAPI backend with OpenAPI docs
- ✅ **Extensible Design**: Easy to add new agents/tools

## 📝 Documentation Requirements (Capstone)

All required documents are in the `docs/` folder:
1. Technical Requirement Document (TRD)
2. Product Requirements Document (PRD)
3. High Level Design (HLD) with Architecture Diagram
4. Low Level Design (LLD) with Database Schema & API Specs
5. UI/UX Brief

## 🎯 Grading Rubric Alignment

| Rubric Criteria | Implementation |
|-----------------|----------------|
| LangGraph Supervisor & Sub-Agents (35%) | `backend/agents.py` - Supervisor plus 3 specialist agents |
| FastAPI Backend & State/Memory (25%) | `backend/main.py` - REST API + LangGraph checkpointer |
| Frontend UI & Integration (20%) | `frontend/app.py` - Streamlit with agent indicators |
| GitHub Repo, Docs & Video (20%) | This repo + `docs/` folder |

## 🔧 Configuration

Copy `.env.example` to `.env` and configure:
```env
GEMINI_API_KEY=your_key_here
# Or use GROQ_API_KEY, ANTHROPIC_API_KEY, or OPENAI_API_KEY
DATABASE_URL=sqlite:///./sql_app.db
PORT=8000
```

## 📦 Deployment Notes

Deploy the backend and frontend to Railway, with Neon PostgreSQL configured through the backend's `DATABASE_URL`. Set the frontend's `API_BASE_URL` to the public backend URL.

The WhatsApp QR flow requires a separate Railway service rooted at `whatsapp-bridge`. Configure its persistent volume and shared `BRIDGE_API_TOKEN`, then configure the frontend OIDC and allowlisted Google email variables as described in [WhatsApp Pairing on Railway](#3-whatsapp-pairing-on-railway). Set the frontend service start command to `python start.py`.

The Settings page displays the QR only after Google sign-in by an approved account. The QR status endpoint is token-protected, and the WhatsApp session credentials must remain on a Railway persistent volume. Incoming webhook messages pass through `is_money_message` before agent processing.

## 👨‍💻 Author

Final Capstone Project - Full-Stack Multi-Agent AI Application
- **Course**: Python for AI (100 marks)
- **Framework**: LangGraph Supervisor Architecture
