import os
import unittest
from unittest.mock import patch

from llm import get_llm, has_llm_key


class OpenRouterTests(unittest.TestCase):
    def test_openrouter_key_enables_llm_and_configures_openai_compatible_client(self):
        with patch.dict(
            os.environ,
            {
                "OPENROUTER_API_KEY": "test-openrouter-token",
                "OPENROUTER_MODEL": "provider/model",
                "GEMINI_API_KEY": "test-gemini-token",
            },
            clear=True,
        ):
            self.assertTrue(has_llm_key())
            with patch("langchain_openai.ChatOpenAI") as chat_openai:
                model = get_llm()

        self.assertIs(model, chat_openai.return_value)
        chat_openai.assert_called_once_with(
            model="provider/model",
            api_key="test-openrouter-token",
            base_url="https://openrouter.ai/api/v1",
            temperature=0,
        )

    def test_openrouter_key_uses_default_model_without_optional_model_setting(self):
        with patch.dict(
            os.environ,
            {"OPENROUTER_API_KEY": "test-openrouter-token"},
            clear=True,
        ):
            with patch("langchain_openai.ChatOpenAI") as chat_openai:
                get_llm()

        chat_openai.assert_called_once_with(
            model="openai/gpt-4o-mini",
            api_key="test-openrouter-token",
            base_url="https://openrouter.ai/api/v1",
            temperature=0,
        )


if __name__ == "__main__":
    unittest.main()
