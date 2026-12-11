# UI/UX Brief

## Design

The interface uses a clean, mobile-friendly layout inspired by WhatsApp. Green indicates readiness or payment, red or orange indicates pending balances, and clear text and badges make financial states easy to scan.

## Pages

### Chat
- Paste one order or ask a business question.
- Show Supervisor and specialist-agent routing.
- Ask for confirmation before saving a chat message.
- Support batch imports for one order per line.

### Dashboard
- Show receivables, payables, today's totals, and unpaid contacts.
- Switch between card and table views.
- Filter by payment status and direction.
- Toggle an entry between paid and pending.
- Refresh live WhatsApp events every five seconds.
- Add entries manually.

### Settings
- Check the backend connection.
- Show the active chat thread.
- Explain local WhatsApp bridge setup.
- Open the local QR pairing page at `http://127.0.0.1:3001`.
- Embed the local QR pairing page in Settings and keep the fallback link for direct access.
- Summarize the frontend, backend, agents, database, and bridge.

## Interaction States

- `Ready` or `Waiting to save` in the sidebar.
- `API online` or `API offline` in the sidebar.
- Success, warning, and error feedback after mutations.
- Confirm or cancel before an extracted entry is saved.

## Accessibility

Use visible labels, keyboard-friendly form controls, strong status colors with text labels, and concise helper text. Streamlit badges and icons supplement text rather than replacing it.
