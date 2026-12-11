# High-Level Design (HLD) - WhatsApp Order Book

## 1. System Architecture Diagram

```mermaid
graph TD
    User((Shop Owner / WhatsApp)) --> Bridge[WhatsApp Baileys Bridge]
    Bridge --> Classifier{Privacy / Financial Classifier}
    Classifier -->|Non-Financial / Casual Chat| Drop[Ignored / Dropped]
    Classifier -->|Financial / Order Message| Backend[FastAPI Backend]
    
    User --> Frontend[Streamlit UI]
    Frontend --> Backend
    
    subgraph LangGraph_Supervisor_System
        Backend --> Supervisor[Supervisor Agent]
        Supervisor -->|Route| Parser[Roman Urdu Parsing Agent]
        Supervisor -->|Route| Accountant[Accounting/DB Agent]
        Supervisor -->|Route| Inquiry[Inquiry Agent]
        
        Parser --> Tools1[Entity Extraction Tools]
        Accountant --> Tools2[DB CRUD Tools]
        Inquiry --> Tools3[Balance & Sales Tools]
        
        Parser -.-> State[(LangGraph State / Memory)]
        Accountant -.-> State
        Inquiry -.-> State
        Supervisor -.-> State
    end
    
    Tools2 --> Database[(SQLite/PostgreSQL)]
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
    - Managing the LangGraph workflow.
    - Providing endpoints for the frontend.
    - Initializing the database.

### 2.3 AI Agent Layer (LangGraph)
- **Supervisor**: The "brain" that uses an LLM to decide which sub-agent should handle the user's prompt based on intent.
- **Parsing Agent**: Uses specialized prompts to handle "Roman Urdu" linguistic nuances.
- **Accounting Agent**: Interfaces with the database using predefined tools (Python functions) to read/write order data.
- **Inquiry Agent**: Answers natural-language questions about customer balances and daily sales summaries.

### 2.4 Data Layer (Persistence)
- **Relational DB**: Stores structured data about customers, orders, and payments.
- **Checkpointer**: Stores the conversation state in a persistent layer so the agent remembers previous parts of the chat.

## 3. Interaction Flow
1. User pastes: *"Ali 2kg sugar 250, paid"*
2. **Supervisor** identifies this as an "Order Entry" intent.
3. **Supervisor** calls **Parsing Agent**.
4. **Parsing Agent** extracts `{customer: "Ali", item: "sugar", qty: "2kg", price: 250, status: "paid"}`.
5. **Supervisor** (or Parsing Agent) hands off to **Accountant Agent**.
6. **Accountant Agent** saves the record to the **Database**.
7. **Supervisor** responds: *"Successfully recorded Ali's order of 2kg sugar for Rs. 250 (Paid)."*
