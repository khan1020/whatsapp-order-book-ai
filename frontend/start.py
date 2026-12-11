import json
import os
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
AUTH_ENV = {
    "redirect_uri": "STREAMLIT_AUTH_REDIRECT_URI",
    "cookie_secret": "STREAMLIT_AUTH_COOKIE_SECRET",
    "client_id": "GOOGLE_CLIENT_ID",
    "client_secret": "GOOGLE_CLIENT_SECRET",
}


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _write_auth_secrets() -> None:
    values = {key: os.getenv(name, "") for key, name in AUTH_ENV.items()}
    if not all(values.values()):
        return

    secrets_path = APP_DIR / ".streamlit" / "secrets.toml"
    secrets_path.parent.mkdir(parents=True, exist_ok=True)
    secrets_path.write_text(
        "\n".join(
            [
                "[auth]",
                f"redirect_uri = {_toml_string(values['redirect_uri'])}",
                f"cookie_secret = {_toml_string(values['cookie_secret'])}",
                "",
                "[auth.google]",
                f"client_id = {_toml_string(values['client_id'])}",
                f"client_secret = {_toml_string(values['client_secret'])}",
                'server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    if os.name != "nt":
        secrets_path.chmod(0o600)


if __name__ == "__main__":
    _write_auth_secrets()
    os.chdir(APP_DIR)
    port = os.getenv("PORT", "8501")
    os.execvp(
        "streamlit",
        [
            "streamlit",
            "run",
            "app.py",
            "--server.address=0.0.0.0",
            f"--server.port={port}",
        ],
    )
