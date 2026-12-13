import os

from dotenv import load_dotenv

load_dotenv()

_PLACEHOLDERS = {
    "",
    "your_gemini_api_key_here",
    "your_groq_api_key_here",
    "your_anthropic_api_key_here",
    "your_openai_api_key_here",
    "your_openrouter_api_key_here",
    "dummy",
}


def _valid_key(name: str) -> str | None:
    val = (os.getenv(name) or "").strip()
    return val if val and val not in _PLACEHOLDERS else None


def get_llm():
    """Return the configured chat model, including OpenRouter's OpenAI-compatible API."""
    if openrouter_key := _valid_key("OPENROUTER_API_KEY"):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
            api_key=openrouter_key,
            base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            temperature=0,
        )

    if gemini_key := (_valid_key("GEMINI_API_KEY") or _valid_key("GOOGLE_API_KEY")):
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            google_api_key=gemini_key,
            temperature=0,
        )

    if groq_key := _valid_key("GROQ_API_KEY"):
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            api_key=groq_key,
            temperature=0,
        )

    if _valid_key("ANTHROPIC_API_KEY"):
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model="claude-3-5-sonnet-20241022", temperature=0)

    if _valid_key("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model="gpt-4o", temperature=0)

    raise RuntimeError(
        "No LLM API key found. Set OPENROUTER_API_KEY, GEMINI_API_KEY, GROQ_API_KEY, "
        "ANTHROPIC_API_KEY, or OPENAI_API_KEY in .env."
    )


def has_llm_key() -> bool:
    return any(
        _valid_key(name) is not None
        for name in (
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "GROQ_API_KEY",
            "ANTHROPIC_API_KEY",
            "OPENAI_API_KEY",
            "OPENROUTER_API_KEY",
        )
    )


def get_chat_provider_name() -> str:
    if _valid_key("OPENROUTER_API_KEY"):
        return "OpenRouter"
    if _valid_key("GEMINI_API_KEY") or _valid_key("GOOGLE_API_KEY"):
        return "Google Gemini"
    if _valid_key("GROQ_API_KEY"):
        return "Groq"
    if _valid_key("ANTHROPIC_API_KEY"):
        return "Anthropic"
    if _valid_key("OPENAI_API_KEY"):
        return "OpenAI"
    return "Not configured"
