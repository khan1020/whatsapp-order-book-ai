import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, Customer, Order, OrderDirection, PaymentStatus
from agents import _accounting_fallback, _keyword_route
from tools import get_ledger_summary, is_money_message


class MoneyMessageTests(unittest.TestCase):
    def test_recognizes_roman_urdu_amount_transfer(self):
        self.assertTrue(is_money_message.invoke("500 de"))

    def test_still_ignores_non_financial_text(self):
        self.assertFalse(is_money_message.invoke("Hey"))
        self.assertFalse(is_money_message.invoke("Call me at 5"))
        self.assertFalse(is_money_message.invoke("500 dekh"))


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

    def test_inquiry_fallback_reports_both_sides_when_both_are_asked(self):
        result = _accounting_fallback(
            {"messages": []},
            "How many payable or receivable balances do I have?",
            [],
            "InquiryAgent",
        )

        self.assertIn("Pending receivable (others owe you): Rs. 160", result["messages"][0].content)
        self.assertIn("Pending payable (you owe others): Rs. 40", result["messages"][0].content)


class InquiryRoutingTests(unittest.TestCase):
    def test_routes_balance_and_direction_paraphrases_to_inquiry(self):
        examples = (
            "How much do I owe Ahmad?",
            "How many receivables do I have?",
            "Show my total payable balance",
            "Who owes me money?",
            "Who should I pay?",
        )
        for question in examples:
            with self.subTest(question=question):
                self.assertEqual(_keyword_route(question, None), "InquiryAgent")


if __name__ == "__main__":
    unittest.main()
