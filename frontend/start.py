import os
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent


if __name__ == "__main__":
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
