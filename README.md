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
│   ├── 5-UI_UX_Brief.md   # UI/UX Brief
│   └── 6-Backend-Tools.md  # Backend agent tools and database operations
├── backend/
│   ├── main.py            # FastAPI Server
│   ├── agents.py          # LangGraph Supervisor & Sub-Agents
│   ├── tools.py           # Agent tools and database operations
│   ├── llm.py             # Gemini, Groq, OpenRouter, Anthropic, or OpenAI loader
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
│   ├── contact-names.test.js # Contact-name and phone alias resolution tests
│   └── package.json
├── .env.example           # Environment variables template
└── README.md
```

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- Node.js 18+ (for the free real-time WhatsApp Baileys bridge)
- API key for OpenRouter, Google Gemini, Groq, Anthropic, or OpenAI (optional; regex fallback also works)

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

### 3. Local WhatsApp Pairing

The deployed Settings page does not display a pairing QR. Run the bridge on your computer so the QR appears only in your terminal. From the repository root, set `API_BASE_URL` to your backend's public URL:

**Bash**

```bash
cd whatsapp-bridge
npm ci
API_BASE_URL="https://your-backend.up.railway.app" npm start
```

**Windows PowerShell**

```powershell
Set-Location whatsapp-bridge
npm ci
$env:API_BASE_URL = "https://your-backend.up.railway.app"
npm start
```

Scan the terminal QR using **WhatsApp → Linked devices → Link a device**. The linked-device credentials are saved under `whatsapp-bridge/auth_info/`; keep that directory private and do not commit or share the QR. For local backend development, set `API_BASE_URL=http://localhost:8000` instead.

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
Answers balances, sales, saved PAID/PENDING counts, and contact-specific transaction histories from read-only database tools.

See the [Backend Tool Reference](docs/6-Backend-Tools.md) for tool inputs,
database behavior, and natural-language inquiry routing.

## 💬 Example Interactions

| User Input | Agent Flow | Result |
|------------|------------|--------|
| `"Ahmad 2kg atta 150 pending"` | Supervisor → ParsingAgent → AccountingAgent | Order saved to DB |
| `"Show pending orders"` | Supervisor → InquiryAgent | Lists pending entries with counts and totals |
| `"Mark order #5 paid"` | Supervisor → AccountingAgent | Updates DB |
| `"How much does Bilal owe?"` | Supervisor → InquiryAgent | Returns Bilal's pending total from the database |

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
# Or use GROQ_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY, or OpenRouter:
OPENROUTER_API_KEY=your_key_here
OPENROUTER_MODEL=openai/gpt-4o-mini
DATABASE_URL=sqlite:///./sql_app.db
PORT=8000
```

## 📦 Deployment Notes

Deploy the backend and frontend to Railway, with Neon PostgreSQL configured through the backend's `DATABASE_URL`. Set the frontend's `API_BASE_URL` to the public backend URL and keep its start command as `python start.py`.

Run the WhatsApp bridge locally using [Local WhatsApp Pairing](#3-local-whatsapp-pairing). The terminal QR is not sent to the deployed UI or printed in Railway logs. Incoming webhook messages pass through `is_money_message` before agent processing.

## 👨‍💻 Author

Final Capstone Project - Full-Stack Multi-Agent AI Application
- **Course**: Python for AI (100 marks)
- **Framework**: LangGraph Supervisor Architecture
