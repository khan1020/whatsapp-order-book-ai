import os
import unittest
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, Customer, Order, OrderDirection, PaymentStatus
from agents import (
    INQUIRY_TOOLS,
    _accounting_fallback,
    _keyword_route,
    _run_tool_agent,
    parsing_agent,
    supervisor_agent,
)
from tools import (
    get_ledger_summary,
    get_order_history,
    is_money_message,
    mark_customer_order_status,
    parse_message_structured,
    save_order,
)
from private_message_ai import PrivateModelError, classify_message_intent


class MoneyMessageTests(unittest.TestCase):
    def test_accepts_semantic_classifier_result_without_keyword_matching(self):
        response = Mock(intent="financial")
        with patch("tools.classify_message_intent", return_value=response):
            self.assertTrue(
                is_money_message.invoke("Could you settle the amount we agreed on?")
            )

    def test_discards_non_financial_and_uncertain_classifier_results(self):
        for intent in ("non_financial", "uncertain"):
            with self.subTest(intent=intent), patch(
                "tools.classify_message_intent",
                return_value=Mock(intent=intent),
            ):
                self.assertFalse(is_money_message.invoke("Message content"))


class PrivateIntentClientTests(unittest.TestCase):
    def test_sends_only_the_message_to_private_classifier_and_validates_label(self):
        text = "Could you settle the amount we agreed on?"
        response = Mock()
        response.json.return_value = {"message": {"content": '{"intent":"financial"}'}}
        with patch.dict(
            os.environ,
            {"PRIVATE_LLM_BASE_URL": "http://intent.railway.internal:11434"},
        ), patch("private_message_ai.requests.post", return_value=response) as post:
            result = classify_message_intent(text)

        self.assertEqual(result.intent, "financial")
        request = post.call_args.kwargs["json"]
        self.assertEqual(request["messages"][1]["content"], text)
        self.assertEqual(request["messages"][0]["role"], "system")
        self.assertEqual(request["messages"][1]["role"], "user")

    def test_refuses_a_public_classifier_url(self):
        with patch.dict(
            os.environ,
            {"PRIVATE_LLM_BASE_URL": "https://api.openrouter.ai"},
        ), patch("private_message_ai.requests.post") as post:
            with self.assertRaises(PrivateModelError):
                classify_message_intent("Some message")

        post.assert_not_called()

    def test_invalid_model_output_is_an_error_not_a_success_fallback(self):
        response = Mock()
        response.json.return_value = {"message": {"content": "not-json"}}
        with patch.dict(
            os.environ,
            {"PRIVATE_LLM_BASE_URL": "http://intent.railway.internal:11434"},
        ), patch("private_message_ai.requests.post", return_value=response):
            with self.assertRaises(PrivateModelError):
                classify_message_intent("Some message")


class LedgerSummaryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.session_patch = patch("tools.SessionLocal", self.session_factory)
        self.session_patch.start()

        with self.session_factory() as db:
            alice = Customer(name="Alice", phone="111")
            bob = Customer(name="Bob", phone="222")
            db.add_all([alice, bob])
            db.flush()
            db.add_all(
                [
                    Order(
                        customer_id=alice.id,
                        item_name="Groceries",
                        quantity="1 pc",
                        price=100,
                        payment_status=PaymentStatus.PENDING,
                        direction=OrderDirection.RECEIVABLE,
                    ),
                    Order(
                        customer_id=alice.id,
                        item_name="Loan",
                        quantity="1 pc",
                        price=40,
                        payment_status=PaymentStatus.PENDING,
                        direction=OrderDirection.PAYABLE,
                    ),
                    Order(
                        customer_id=alice.id,
                        item_name="Paid item",
                        quantity="1 pc",
                        price=30,
                        payment_status=PaymentStatus.PAID,
                        direction=OrderDirection.RECEIVABLE,
                    ),
                    Order(
                        customer_id=bob.id,
                        item_name="Groceries",
                        quantity="1 pc",
                        price=60,
                        payment_status=PaymentStatus.PENDING,
                        direction=OrderDirection.RECEIVABLE,
                    ),
                ]
            )
            db.commit()

    def tearDown(self):
        self.session_patch.stop()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_summarizes_amounts_entry_counts_and_contact_counts(self):
        result = get_ledger_summary.invoke({})

        self.assertIn("Rs. 160 across 2 entries and 2 contacts", result)
        self.assertIn("Rs. 40 across 1 entries and 1 contacts", result)
        self.assertIn("Alice: receivable Rs. 100 (1 entries); payable Rs. 40 (1 entries)", result)

    def test_filters_a_named_payable_balance(self):
        result = get_ledger_summary.invoke(
            {"customer_name": "Ali", "direction": "PAYABLE"}
        )

        self.assertIn("Pending receivable (others owe you): Rs. 0", result)
        self.assertIn("Pending payable (you owe others): Rs. 40", result)
        self.assertIn("- Alice:", result)
        self.assertNotIn("- Bob:", result)

    def test_inquiry_fallback_answers_named_payable_questions_from_ledger(self):
        state = {"messages": []}
        result = _accounting_fallback(
            state,
            "How much do I owe Alice?",
            [],
            "InquiryAgent",
        )

        self.assertIn("Pending payable (you owe others): Rs. 40", result["messages"][0].content)
        self.assertIn("- Alice:", result["messages"][0].content)
        self.assertNotIn("- Bob:", result["messages"][0].content)

    def test_inquiry_fallback_understands_who_has_to_give_me(self):
        result = _accounting_fallback(
            {"messages": []},
            "How much Alice has to give me",
            [],
            "InquiryAgent",
        )

        self.assertIn("Pending receivable (others owe you): Rs. 100", result["messages"][0].content)
        self.assertIn("- Alice:", result["messages"][0].content)
        self.assertNotIn("- Bob:", result["messages"][0].content)

    def test_pending_contact_balance_query_filters_by_contact(self):
        result = _accounting_fallback(
            {"messages": []},
            "Show pending balance of Alice",
            [],
            "InquiryAgent",
        )

        self.assertIn("Pending receivable (others owe you): Rs. 100", result["messages"][0].content)
        self.assertIn("Pending payable (you owe others): Rs. 40", result["messages"][0].content)
        self.assertNotIn("- Bob:", result["messages"][0].content)

    def test_highest_balance_query_includes_top_contact(self):
        result = _accounting_fallback(
            {"messages": []},
            "Show highest balance",
            [],
            "InquiryAgent",
        )

        self.assertIn("Highest receivable contact: Alice (Rs. 100)", result["messages"][0].content)

    def test_inquiry_fallback_understands_how_much_i_owe_to_contact(self):
        result = _accounting_fallback(
            {"messages": []},
            "How much I owe to Alice",
            [],
            "InquiryAgent",
        )

        self.assertIn("Pending payable (you owe others): Rs. 40", result["messages"][0].content)
        self.assertIn("- Alice:", result["messages"][0].content)
        self.assertNotIn("- Bob:", result["messages"][0].content)

    def test_top_contact_query_returns_highest_receivable(self):
        result = _accounting_fallback(
            {"messages": []},
            "Who do owe me highest money",
            [],
            "InquiryAgent",
        )

        self.assertIn("Highest receivable contact: Alice (Rs. 100)", result["messages"][0].content)

    def test_missing_requested_direction_shows_contact_opposite_balance(self):
        result = get_ledger_summary.invoke(
            {"customer_name": "Bob", "direction": "PAYABLE"}
        )

        self.assertIn("No pending payable balance found for Bob.", result)
        self.assertIn("Bob: receivable Rs. 60", result)

    def test_inquiry_fallback_reports_both_sides_when_both_are_asked(self):
        result = _accounting_fallback(
            {"messages": []},
            "How many payable or receivable balances do I have?",
            [],
            "InquiryAgent",
        )

        self.assertIn("Pending receivable (others owe you): Rs. 160", result["messages"][0].content)
        self.assertIn("Pending payable (you owe others): Rs. 40", result["messages"][0].content)

    def test_order_history_reports_paid_and_pending_counts_and_rows(self):
        result = get_order_history.invoke(
            {"payment_status": "ALL", "direction": "ALL"}
        )

        self.assertIn("Matching entries: 4; pending 3 (Rs. 200); paid 1 (Rs. 30)", result)
        self.assertIn("Groceries (1 pc)", result)
        self.assertIn("Paid item (1 pc)", result)

    def test_order_history_filters_by_contact_and_paid_status(self):
        result = get_order_history.invoke(
            {"customer_name": "Ali", "payment_status": "PAID"}
        )

        self.assertIn("Matching entries: 1; pending 0 (Rs. 0); paid 1 (Rs. 30)", result)
        self.assertIn("Alice | Paid item", result)
        self.assertNotIn("Bob", result)

    def test_order_history_returns_more_page_when_matches_exceed_limit(self):
        result = get_order_history.invoke({"limit": 1, "offset": 1})

        self.assertIn("Showing entries 2-2 of 4", result)
        self.assertIn("request offset=2 to continue", result)

    def test_order_history_reports_zero_counts_for_no_matches(self):
        result = get_order_history.invoke(
            {"customer_name": "Unknown", "payment_status": "PAID"}
        )

        self.assertIn("Matching entries: 0; pending 0 (Rs. 0); paid 0 (Rs. 0)", result)

    def test_mark_contact_paid_changes_only_a_single_matching_entry(self):
        result = mark_customer_order_status.invoke(
            {"customer_name": "Bob", "payment_status": "PAID"}
        )

        self.assertIn("marked as PAID", result)
        with self.session_factory() as db:
            bob_order = db.query(Order).join(Customer).filter(Customer.name == "Bob").one()
            self.assertEqual(bob_order.payment_status, PaymentStatus.PAID)

    def test_mark_contact_paid_requests_id_when_multiple_entries_match(self):
        result = mark_customer_order_status.invoke(
            {"customer_name": "Alice", "payment_status": "PAID"}
        )

        self.assertIn("Please specify an order ID", result)
        with self.session_factory() as db:
            alice_orders = db.query(Order).join(Customer).filter(Customer.name == "Alice").all()
            self.assertEqual(
                sum(order.payment_status == PaymentStatus.PAID for order in alice_orders),
                1,
            )

    def test_parser_uses_semantic_result_and_keeps_saved_contact_name(self):
        parsed_message = {
            "customer_name": "Unknown",
            "items": [{"item_name": "Amount", "quantity": "1 pc", "price": 500}],
            "payment_status": "PENDING",
            "direction": "PAYABLE",
            "is_transaction": True,
            "confidence": 0.9,
            "clarification": None,
        }
        with patch("tools.parse_transaction_message", return_value=parsed_message) as parse:
            parsed = parse_message_structured(
                "Bhai, I need the 500 back when you can.",
                sender_name="Alice",
                from_me=False,
            )

        self.assertEqual(parsed["direction"], "PAYABLE")
        self.assertEqual(parsed["customer_name"], "Alice")
        parse.assert_called_once_with(
            "Bhai, I need the 500 back when you can.",
            sender_name="Alice",
            from_me=False,
        )

    def test_chat_greeting_does_not_require_private_model(self):
        with patch(
            "tools.parse_transaction_message",
            side_effect=PrivateModelError("private model unavailable"),
        ):
            parsed = parse_message_structured("hi", source="chat")

        self.assertFalse(parsed["is_transaction"])
        self.assertIn("greeting", parsed["clarification"].lower())

    def test_live_whatsapp_still_requires_private_model(self):
        with patch(
            "tools.parse_transaction_message",
            side_effect=PrivateModelError("private model unavailable"),
        ):
            with self.assertRaises(PrivateModelError):
                parse_message_structured("500 dedo", source="whatsapp_live")

    def test_save_order_renames_numeric_customer_for_same_phone(self):
        with self.session_factory() as db:
            db.add(Customer(name="447700900126", phone="447700900126"))
            db.commit()

        save_order.invoke(
            {
                "customer_name": "Muneeb",
                "items": [{"item_name": "Loan", "quantity": "1 pc", "price": 500}],
                "phone": "447700900126",
            }
        )

        with self.session_factory() as db:
            customer = db.query(Customer).filter(Customer.phone == "447700900126").one()
            self.assertEqual(customer.name, "Muneeb")

    def test_inquiry_fallback_returns_a_named_contact_history(self):
        result = _accounting_fallback(
            {"messages": []},
            "Alice history",
            [],
            "InquiryAgent",
        )

        self.assertIn("Alice | Groceries", result["messages"][0].content)
        self.assertNotIn("Bob |", result["messages"][0].content)

    def test_inquiry_fallback_returns_contact_data_request_from_database(self):
        result = _accounting_fallback(
            {"messages": []},
            "give Alice data and other",
            [],
            "InquiryAgent",
        )

        self.assertIn("Alice | Groceries", result["messages"][0].content)
        self.assertNotIn("Bob |", result["messages"][0].content)

    def test_inquiry_fallback_returns_money_details_for_named_contact(self):
        result = _accounting_fallback(
            {"messages": []},
            "give Alice money detail",
            [],
            "InquiryAgent",
        )

        self.assertIn("Alice | Groceries", result["messages"][0].content)
        self.assertNotIn("Bob |", result["messages"][0].content)

    def test_inquiry_fallback_answers_paid_order_count(self):
        result = _accounting_fallback(
            {"messages": []},
            "How many paid orders do I have?",
            [],
            "InquiryAgent",
        )

        self.assertIn("Matching entries: 1; pending 0 (Rs. 0); paid 1 (Rs. 30)", result["messages"][0].content)

    def test_inquiry_fallback_answers_paid_count_without_order_noun(self):
        result = _accounting_fallback(
            {"messages": []},
            "How many are paid?",
            [],
            "InquiryAgent",
        )

        self.assertIn("Matching entries: 1; pending 0 (Rs. 0); paid 1 (Rs. 30)", result["messages"][0].content)

    def test_inquiry_agent_executes_history_tool_against_saved_orders(self):
        tool_response = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_order_history",
                    "args": {"customer_name": "Alice"},
                    "id": "history-call",
                }
            ],
        )
        final_response = AIMessage(content="Alice has three saved entries.")
        bound_llm = Mock()
        bound_llm.invoke.side_effect = [tool_response, final_response]
        llm = Mock()
        llm.bind_tools.return_value = bound_llm

        with patch("agents.has_llm_key", return_value=True), patch(
            "agents.get_llm", return_value=llm
        ):
            result = _run_tool_agent(
                {"messages": [HumanMessage(content="Show Alice's history")]},
                INQUIRY_TOOLS,
                "Use the history tool.",
                "InquiryAgent",
            )

        tool_messages = [message for message in result["messages"] if isinstance(message, ToolMessage)]
        self.assertEqual(len(tool_messages), 1)
        self.assertIn("Alice |", tool_messages[0].content)
        self.assertNotIn("Bob |", tool_messages[0].content)

    def test_inquiry_agent_fills_named_balance_tool_arguments_from_question(self):
        tool_response = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_ledger_summary",
                    "args": {},
                    "id": "balance-call",
                }
            ],
        )
        bound_llm = Mock()
        bound_llm.invoke.side_effect = [
            tool_response,
            AIMessage(content="Alice owes you Rs. 100."),
        ]
        llm = Mock()
        llm.bind_tools.return_value = bound_llm

        with patch("agents.has_llm_key", return_value=True), patch(
            "agents.get_llm", return_value=llm
        ):
            result = _run_tool_agent(
                {"messages": [HumanMessage(content="How much Alice has to give me?")]},
                INQUIRY_TOOLS,
                "Use ledger tools.",
                "InquiryAgent",
            )

        tool_message = next(
            message for message in result["messages"] if isinstance(message, ToolMessage)
        )
        self.assertIn("Pending receivable (others owe you): Rs. 100", tool_message.content)
        self.assertIn("- Alice:", tool_message.content)
        self.assertNotIn("- Bob:", tool_message.content)

    def test_inquiry_agent_corrects_top_query_with_llm_bad_contact_argument(self):
        tool_response = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_customer_balance",
                    "args": {"customer_name": "me highest money"},
                    "id": "top-call",
                }
            ],
        )
        bound_llm = Mock()
        bound_llm.invoke.side_effect = [
            tool_response,
            AIMessage(content="Alice owes you the most."),
        ]
        llm = Mock()
        llm.bind_tools.return_value = bound_llm

        with patch("agents.has_llm_key", return_value=True), patch(
            "agents.get_llm", return_value=llm
        ):
            result = _run_tool_agent(
                {"messages": [HumanMessage(content="Who do owe me highest money?")]},
                INQUIRY_TOOLS,
                "Use ledger tools.",
                "InquiryAgent",
            )

        tool_message = next(
            message for message in result["messages"] if isinstance(message, ToolMessage)
        )
        self.assertIn("Highest receivable contact: Alice (Rs. 100)", tool_message.content)

    def test_inquiry_agent_corrects_name_for_money_detail_tool_call(self):
        tool_response = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_order_history",
                    "args": {"customer_name": "Alice money"},
                    "id": "detail-call",
                }
            ],
        )
        bound_llm = Mock()
        bound_llm.invoke.side_effect = [
            tool_response,
            AIMessage(content="Alice's saved details are listed."),
        ]
        llm = Mock()
        llm.bind_tools.return_value = bound_llm

        with patch("agents.has_llm_key", return_value=True), patch(
            "agents.get_llm", return_value=llm
        ):
            result = _run_tool_agent(
                {"messages": [HumanMessage(content="Give Alice money detail")]},
                INQUIRY_TOOLS,
                "Use history tools.",
                "InquiryAgent",
            )

        tool_message = next(
            message for message in result["messages"] if isinstance(message, ToolMessage)
        )
        self.assertIn("Alice | Groceries", tool_message.content)
        self.assertNotIn("Bob |", tool_message.content)


class InquiryRoutingTests(unittest.TestCase):
    def test_routes_balance_and_direction_paraphrases_to_inquiry(self):
        examples = (
            "How much do I owe Ahmad?",
            "How many receivables do I have?",
            "Show my total payable balance",
            "Who owes me money?",
            "Who should I pay?",
            "Muneeb history",
            "How many paid orders do I have?",
            "How many are paid?",
            "Show unpaid orders",
            "give muneeb data and other",
            "Muneeb's data please",
            "show data for Muneeb",
            "How much Muneeb has to give me",
            "How much I owe to Muneeb",
            "Who do owe me highest money",
            "give Finch money detail",
        )
        for question in examples:
            with self.subTest(question=question):
                self.assertEqual(_keyword_route(question, None), "InquiryAgent")

    def test_routes_contact_payment_status_request_to_accounting(self):
        self.assertEqual(_keyword_route("Make Muneeb paid", None), "AccountingAgent")

    def test_explicit_contact_data_request_is_not_overridden_by_router_llm(self):
        state = {
            "messages": [HumanMessage(content="give muneeb data and other")],
            "pending_order": None,
        }
        with patch("agents.has_llm_key", return_value=True), patch("agents.get_llm") as get_llm:
            result = supervisor_agent(state)

        self.assertEqual(result["next_agent"], "InquiryAgent")
        get_llm.assert_not_called()


class WhatsAppPrivacyFlowTests(unittest.TestCase):
    def test_live_whatsapp_bypasses_external_supervisor_llm(self):
        state = {
            "messages": [HumanMessage(content="A paraphrased message about an amount")],
            "pending_order": None,
            "source": "whatsapp_live",
        }
        with patch("agents.has_llm_key", return_value=True), patch("agents.get_llm") as get_llm:
            result = supervisor_agent(state)

        self.assertEqual(result["next_agent"], "ParsingAgent")
        get_llm.assert_not_called()

    def test_live_whatsapp_parser_does_not_store_the_original_message(self):
        message = "A private message that contains a financial agreement."
        parsed = {
            "customer_name": "Alice",
            "items": [{"item_name": "Amount", "quantity": "1 pc", "price": 500}],
            "payment_status": "PENDING",
            "direction": "PAYABLE",
            "is_transaction": True,
            "confidence": 0.9,
            "clarification": None,
        }
        state = {
            "messages": [HumanMessage(content=message)],
            "auto_save": True,
            "agent_trace": [],
            "sender_name": "Alice",
            "from_me": False,
            "source": "whatsapp_live",
            "phone": "447700900123",
        }
        with patch("agents.parse_message_structured", return_value=parsed), patch(
            "agents._invoke_tool", return_value="Saved #31 for Alice."
        ) as invoke:
            result = parsing_agent(state)

        self.assertEqual(result["messages"][0].content, "Saved #31 for Alice.")
        self.assertEqual(invoke.call_args.args[1]["raw_text"], "")


if __name__ == "__main__":
    unittest.main()
