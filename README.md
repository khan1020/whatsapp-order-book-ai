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
│   ├── private_message_ai.py # Private model intent classification and transaction parsing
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
│   ├── index.js           # Baileys bridge and local QR pairing UI
│   ├── contact-names.test.js # Contact-name and phone alias resolution tests
│   └── package.json
├── classifier/
│   ├── Dockerfile         # Self-hosted Ollama service for private message processing
│   └── start.sh           # Starts Ollama and loads the configured model
├── .env.example           # Environment variables template
└── README.md
```

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- Node.js 18+ (for the free real-time WhatsApp Baileys bridge)
- A private Ollama service deployed in the same Railway project for WhatsApp intent classification and parsing
- Optional API key for OpenRouter, Google Gemini, Groq, Anthropic, or OpenAI for non-WhatsApp chat inquiries

### 1. Deploy the private language model

Create a Railway service from this repository using `classifier/Dockerfile`.
Do not add a public domain. Enable Railway private networking, and attach a
volume at `/root/.ollama` so the model does not need to be downloaded on every
deployment. Set `PRIVATE_LLM_MODEL=qwen2.5:3b` on this service.

On the backend service, set
`PRIVATE_LLM_BASE_URL=http://<classifier-private-domain>:11434` and set
`PRIVATE_LLM_MODEL` to the same model value. The private domain must end in
`.railway.internal`; the backend rejects public model URLs.

All incoming WhatsApp text is sent to this self-hosted service for semantic
classification. Non-financial messages are discarded without database logging,
conversation-memory storage, or third-party LLM calls. Financial WhatsApp
messages are parsed by the same private model; only the structured ledger
fields are saved, not the original message. If the private model is unavailable,
the webhook fails closed and returns an error rather than using a cloud model or
keyword fallback.

### 2. Backend Setup

The private Railway hostname is reachable only from services inside the Railway
private network. Deploy the backend there for WhatsApp processing. Running the
backend locally is suitable for UI/API development, but its WhatsApp classifier
will fail closed until it can reach the private model service.

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example .env
python main.py
```
Backend runs on `http://localhost:8000` - API docs at `http://localhost:8000/docs`

### 3. Frontend Setup
```bash
cd frontend
pip install -r requirements.txt
streamlit run app.py
```
Frontend runs on `http://localhost:8501`

### 4. Local WhatsApp Pairing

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

Deploy the backend, frontend, and private Ollama service to Railway, with Neon PostgreSQL configured through the backend's `DATABASE_URL`. Set the frontend's `API_BASE_URL` to the public backend URL and keep its start command as `python start.py`.

Run the WhatsApp bridge locally using [Local WhatsApp Pairing](#4-local-whatsapp-pairing). The terminal QR is not sent to the deployed UI or printed in Railway logs. Incoming WhatsApp messages use the private semantic classifier; the live WhatsApp route bypasses cloud-based agent routing and parsing.

## 👨‍💻 Author

Final Capstone Project - Full-Stack Multi-Agent AI Application
- **Course**: Python for AI (100 marks)
- **Framework**: LangGraph Supervisor Architecture
