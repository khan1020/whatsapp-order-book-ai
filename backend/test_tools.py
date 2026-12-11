import unittest

from tools import is_money_message


class MoneyMessageTests(unittest.TestCase):
    def test_recognizes_roman_urdu_amount_transfer(self):
        self.assertTrue(is_money_message.invoke("500 de"))

    def test_still_ignores_non_financial_text(self):
        self.assertFalse(is_money_message.invoke("Hey"))
        self.assertFalse(is_money_message.invoke("Call me at 5"))
        self.assertFalse(is_money_message.invoke("500 dekh"))


if __name__ == "__main__":
    unittest.main()
