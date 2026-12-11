# UI/UX Brief - WhatsApp Order Book

## 1. Design Philosophy
The design should be **Mobile-First** and **Business-Centric**. Shop owners are busy; they need big buttons, clear text, and high-contrast indicators for payment status.

## 2. Color Palette
- **Primary**: #25D366 (WhatsApp Green) - Evokes familiarity.
- **Secondary**: #128C7E (Dark Teal)
- **Warning**: #FF3B30 (Red) - For pending payments.
- **Success**: #34C759 (Green) - For paid orders.
- **Background**: #F0F2F5 (Light Gray) - Clean and professional.

## 3. Key Screens

### 3.1 Chat & Upload Interface
- A clean messaging UI.
- Floating Action Button (FAB) to "Upload Chat Log" or "Paste Text".
- Real-time "Agent Status" pill (e.g., "🤖 Supervisor routing...", "🔍 Parser extracting...").

### 3.2 Order Dashboard (Mobile View)
- Vertical cards instead of a wide table.
- Each card shows: Customer Name, Total Amount, Date.
- **Toggle Switch**: A simple switch to flip between "Pending" and "Paid".

### 3.3 Summary View (KPIs)
- Top bar showing:
    - Total Sales (Today)
    - Total Pending (Receivables)
    - Count of Unpaid Customers

## 4. User Interaction (UX)
- **Quick Paste**: A "Clear & Paste" button to quickly reset the input field.
- **Confirmation Loop**: After parsing, the agent asks: *"I found an order for Ahmad (Rs. 500). Save it?"* with [Yes] / [No] buttons.
- **Natural Language Search**: A search bar where users can type "How much does Ahmad owe?" instead of using complex filters.

## 5. Typography
- **Font**: Inter or System Default (Sans Serif).
- **Hierarchy**: Bold labels for Customer Names; Large font for Currency amounts.
