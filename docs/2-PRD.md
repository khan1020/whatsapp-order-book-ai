# Product Requirements Document (PRD) - WhatsApp Order Book

## 1. Introduction
Small retail shop owners in South Asia often manage their business through WhatsApp groups. Customers send messages like "1kg cheeni bhej dein" or "Ahmad - 2 doodh ke dhabay". Manually logging these into a notebook is tedious and error-prone, especially tracking who hasn't paid.

## 2. Target Audience
- Small grocery store (Kiryana) owners.
- Home-based businesses (bakers, boutique owners).
- Wholesale distributors using WhatsApp for coordination.

## 3. User Stories
- **As a shop owner**, I want to paste a chunk of WhatsApp messages so that the system automatically records the orders.
- **As a shop owner**, I want to see a list of all pending payments so I know who to follow up with.
- **As a shop owner**, I want to ask "Who hasn't paid for yesterday's orders?" and get a clear answer.
- **As a shop owner**, I want to mark an order as "Paid" once I receive the money.

## 4. Feature Requirements

### 4.1 Chat Parsing
- **Input**: Raw text or pasted chat exports.
- **Capability**: Recognize Roman Urdu, English, and mixed numbers/quantities.
- **Output**: Confirmation of detected items (e.g., "Added 2kg Flour for Salman - Rs. 300").

### 4.2 Order Management Dashboard
- **Table View**: Date, Customer, Item, Amount, Status.
- **Filters**: Filter by "Pending" or "Paid" status.
- **Actions**: Edit or Delete entries; toggle payment status.

### 4.3 AI Conversational Interface
- A chatbot that can query the database.
- Supports questions like "Total sales today?" or "Does Bilal owe anything?".

### 4.4 Privacy & Financial Message Classification
- **Semantic Pre-Processing Classifier**: A self-hosted language model classifies WhatsApp messages by meaning, including Roman Urdu, mixed-language, indirect, and varied phrasing. Classification does not depend on fixed keyword lists or sender role.
- **Privacy Protection**: The classifier runs in a private Railway service and returns only a financial/non-financial/uncertain label. Non-financial and uncertain messages are discarded without database logging or conversation-memory storage. Live WhatsApp messages bypass provider-hosted LLM routing and parsing; only structured ledger fields are retained for accepted transactions.
- **Fail-Closed Behavior**: If the private classifier or parser is unavailable, the webhook does not fall back to a public LLM or keyword rules.
- **Contact Number Association**: Associates parsed financial transactions directly with sender/receiver phone numbers.

## 5. Success Metrics
- **Accuracy**: At least 90% accuracy in entity extraction from Roman Urdu.
- **Efficiency**: Reducing manual logging time by 70%.
- **Retention**: High usage of the payment tracking feature.

## 6. Future Scope
- Support for image/voice note parsing.
- Automated WhatsApp reminders to customers with pending balances.
- Inventory integration.
