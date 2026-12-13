# Technical Requirement Document (TRD) - WhatsApp Order Book

## 1. Project Overview
The **WhatsApp Order Book** is a full-stack AI application designed to help small business owners manage orders received via WhatsApp. It uses a multi-agent system to parse chat exports (often in mixed Roman Urdu/English), structure them into a database, and provide an interface for tracking payments and customer queries.

## 2. Technical Stack
- **AI Framework**: LangGraph (Supervisor-Subagent architecture)
- **WhatsApp LLM**: Self-hosted Ollama service on Railway using `qwen2.5:3b` by default; live WhatsApp text is not sent to provider-hosted LLMs.
- **Other Chat LLMs**: Optional Gemini, Groq, Anthropic, OpenAI, or OpenRouter for non-live-WhatsApp chat workflows.
- **Backend API**: FastAPI (Python)
- **Frontend**: Streamlit (Python) with custom theming and multipage navigation
- **Database**: SQLite or PostgreSQL (for order and payment tracking)
- **State Management**: LangGraph Checkpointer (for conversation memory)
- **Deployment**: Railway backend, frontend, and private model service; local Baileys bridge

## 3. Core System Components

### 3.1 Multi-Agent System (LangGraph)
- **Supervisor Agent**: Routes user queries to the appropriate specialized sub-agent.
- **Parsing Agent**: Specialized in NLP and Roman Urdu parsing. Extracts item names, quantities, prices, direction (Receivable/Payable), and customer names from raw text.
- **Accounting/DB Agent**: Handles database operations (Create Order, Update Payment Status, Query Unpaid Orders).
- **Inquiry Agent**: Answers natural language questions about the business state (e.g., "How much does Ahmad owe?").

### 3.2 Security & Privacy Layer (Pre-Processing)
- **Financial Message Classifier**: `is_money_message` uses a self-hosted model to classify semantic intent without fixed keyword lists or sender-role classification. Only financial messages proceed to private structured parsing. Casual, personal, and uncertain messages are discarded without database logging or conversation-memory storage.
- **Private Model Boundary**: The Ollama model service is reachable only over Railway private networking and must not have a public domain. The classifier returns only a validated intent label, has no tools, and does not log raw messages. Live WhatsApp messages bypass provider-hosted supervisor and parser calls. These controls reduce exposure; system prompts alone are not a privacy guarantee.

### 3.3 Backend API (FastAPI)
- **Endpoint**: `/api/chat` (POST) - Handles interaction with the LangGraph workflow.
- **Endpoint**: `/api/webhook/whatsapp` (POST & GET) - Real-time webhook for Baileys bridge with payload validation and phone number tracking.
- **Endpoint**: `/orders` (GET) - Retrieves structured order history.
- **Validation**: Pydantic models for request and response structures.

### 3.4 Frontend Application
- **Chat Interface**: Interactive UI to upload chat text and ask questions.
- **Dashboard**: Tabular view of all extracted orders with status indicators (Paid/Pending).
- **Agent Indicators**: Visual cues showing which sub-agent is currently processing the request.

## 4. Key Functional Requirements
- Ability to handle "Roman Urdu" (e.g., "Ahmad ne 2 kilo aalo liye 200 ke").
- Accurate extraction of entities (Customer, Item, Quantity, Price).
- Persistent storage of order history.
- Payment tracking (Marking orders as paid).
- Error handling for ambiguous chat inputs.

## 5. Non-Functional Requirements
- **Security & Privacy**: 
  - Environment variables for API keys (`.env`).
  - Pre-filter classifier protects sensitive/casual private messages from being sent to external LLMs.
  - Customer contact numbers are mapped and tracked with associated order records.
- **Scalability**: Modular sub-agent design to add more tools (e.g., Receipt Generation).
- **Usability**: Clean, mobile-responsive UI for shop owners on the go.
