# High-Level Design (HLD) - WhatsApp Order Book

## 1. System Architecture Diagram

```mermaid
graph TD
    User((Shop Owner / WhatsApp)) --> Bridge[Local WhatsApp Baileys Bridge]
    Bridge --> Backend[FastAPI Webhook]
    Backend -->|Intent classification| PrivateModel[Private Railway Ollama Model]
    PrivateModel -->|Non-Financial / Uncertain| Drop[Ignored, Not Retained]
    PrivateModel -->|Financial| ParsingAgent
    
    User --> Frontend[Streamlit UI]
    Frontend --> Backend
    
    subgraph LangGraph_Supervisor_System
        Backend --> Supervisor[Supervisor Agent]
        Supervisor -->|Frontend chat route| ParsingAgent[Semantic Parsing Agent]
        Supervisor -->|Route| Accountant[Accounting/DB Agent]
        Supervisor -->|Route| Inquiry[Inquiry Agent]
        
        ParsingAgent -->|WhatsApp field extraction| PrivateModel
        ParsingAgent --> Tools1[save_order tool]
        Accountant --> Tools2[DB CRUD Tools]
        Inquiry --> Tools3[Balance & Sales Tools]
        
        ParsingAgent -.-> State[(Frontend Chat State / Memory)]
        Accountant -.-> State
        Inquiry -.-> State
        Supervisor -.-> State
    end
    
    Tools1 --> Database[(SQLite/PostgreSQL)]
    Tools2 --> Database
    Tools3 --> Database
```

## 2. Component Descriptions

### 2.1 Frontend (Presentation Layer)
- **Framework**: Streamlit (multipage app with Chat, Dashboard, and Settings).
- **Features**: Chat bubble interface with agent routing status, KPI metric cards, ECharts analytics, Order cards/table with paid/pending toggles.
- **API Communication**: Uses `requests` (`api_client.py`) to send messages and retrieve order lists.

### 2.2 Backend (Application Layer)
- **Framework**: FastAPI.
- **Responsibilities**: 
    - Managing the LangGraph workflow and WhatsApp webhook.
    - Providing endpoints for the frontend.
    - Initializing the database.
    - Sending WhatsApp messages only to the private model service before deciding whether to save a transaction.

### 2.3 AI Agent Layer (LangGraph)
- **Supervisor**: Routes frontend chat prompts. Live WhatsApp messages bypass provider-hosted LLM routing and go directly to ParsingAgent after private semantic classification.
- **Parsing Agent**: Uses the self-hosted model to extract structured transaction fields from financial WhatsApp messages.
- **Accounting Agent**: Interfaces with the database using predefined tools (Python functions) to read/write order data.
- **Inquiry Agent**: Answers natural-language questions about customer balances and daily sales summaries.

### 2.4 Data Layer (Persistence)
- **Relational DB**: Stores structured data about customers, orders, and payments.
- **Checkpointer**: An in-memory LangGraph checkpointer supports frontend chat threads. Live WhatsApp messages use a graph without a checkpointer and are not retained as conversation history.

## 3. Interaction Flow
1. A contact sends a message through WhatsApp.
2. The local Baileys bridge forwards it to the FastAPI webhook.
3. The private Railway model classifies the meaning. Non-financial and uncertain messages are discarded without database or conversation-memory storage.
4. For a financial message, ParsingAgent uses the private model to extract contact, item, amount, payment status, and direction. It does not use keyword heuristics.
5. The backend saves structured ledger fields. The original WhatsApp text is not retained.
6. The bridge logs only whether processing succeeded; it does not print message text, contact name, or phone number.
