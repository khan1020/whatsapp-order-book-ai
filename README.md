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
│   ├── api_client.py      # FastAPI HTTP Client
│   ├── .streamlit/
│   │   └── config.toml    # Light/Dark WhatsApp Theme
│   ├── app_pages/
│   │   ├── chat.py        # Chat, Batch Import & Agent Trace
│   │   ├── dashboard.py   # KPIs, ECharts, Order Cards & Table
│   │   └── settings.py    # API Health, WhatsApp linking & Thread Memory
│   └── requirements.txt
├── whatsapp-bridge/
│   ├── index.js           # Local Baileys WhatsApp bridge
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

### 3. Real-Time WhatsApp Bridge (Free, via Baileys)
```bash
cd whatsapp-bridge
npm install
npm start
```
In the Streamlit app, open **Settings → Connect WhatsApp → Open local QR pairing page**. On your phone, open **WhatsApp → Linked devices → Link a device** and scan the QR code. The local pairing page is served only on the computer running the bridge at `http://127.0.0.1:3001`; the QR is not exposed through the public backend. You can also scan the QR shown in the bridge terminal.

The Settings page embeds this local pairing page in the UI. Set `BRIDGE_UI_URL` in frontend environment variables or Streamlit secrets if the bridge runs on a custom host or port.

Keep the bridge process running after linking. Incoming and outgoing messages are forwarded to `http://localhost:8000/api/webhook/whatsapp`, parsed by LangGraph, and saved to the database. If the backend is hosted remotely, set `API_BASE_URL` for the bridge to that backend's HTTPS URL before running `npm start` (in PowerShell: `$env:API_BASE_URL = "https://your-backend.example.com"`).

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

## 📦 Deployment Notes & Free Demo Setup

For free cloud deployment (Railway, Neon Postgres, and Streamlit):
1. **Database**: Use Neon PostgreSQL and set `DATABASE_URL` in the backend environment.
2. **Backend (FastAPI)**: Deploy the backend to Railway. Set the build command to `pip install -r requirements.txt` and the start command to `python main.py`.
3. **Frontend (Streamlit)**: Deploy the frontend and set `API_BASE_URL` to the public Railway backend URL.
4. **WhatsApp Bridge**: Run locally (`cd whatsapp-bridge && npm start`) and point it to your deployed backend. Scan the QR code.
   - *Note on Baileys sessions*: If you get a `MessageCounterError` during session sync, clear local auth state with `rm -rf auth_info` and restart.
5. **Privacy & Security**: Incoming webhook messages pass through an early financial classifier (`is_money_message`), dropping casual or private chats to protect sensitive user data. Customer phone numbers are automatically linked to orders.

## 👨‍💻 Author

Final Capstone Project - Full-Stack Multi-Agent AI Application
- **Course**: Python for AI (100 marks)
- **Framework**: LangGraph Supervisor Architecture
