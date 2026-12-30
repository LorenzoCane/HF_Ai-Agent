"""Client for the course scoring API, plus attachment download."""
import os
import tempfile
from pathlib import Path

import requests
from huggingface_hub import hf_hub_download

API_URL = "https://agents-course-unit4-scoring.hf.space"
FILES_DIR = Path(tempfile.gettempdir()) / "gaia_files"


def get_questions() -> list[dict]:
    r = requests.get(f"{API_URL}/questions", timeout=30)
    r.raise_for_status()
    return r.json()


def get_attachment(task: dict) -> str | None:
    """Return a local path to the task's attachment, or None if it has none.

    /files/{task_id} has long answered 404 for every task, so fall back to the
    original dataset. It is gated: accept its terms once and set HF_TOKEN.
    """
    name = os.path.basename(task.get("file_name") or "")
    if not name:
        return None
    try:
        r = requests.get(f"{API_URL}/files/{task['task_id']}", timeout=30)
        if r.ok and r.content:
            FILES_DIR.mkdir(parents=True, exist_ok=True)
            path = FILES_DIR / name
            path.write_bytes(r.content)
            return str(path)
    except requests.RequestException:
        pass
    return hf_hub_download(
        repo_id="gaia-benchmark/GAIA",
        repo_type="dataset",
        filename=f"2023/validation/{name}",
        token=os.getenv("HF_TOKEN") or None,
    )


def submit(username: str, agent_code: str, answers: dict[str, str]) -> dict:
    payload = {
        "username": username.strip(),
        "agent_code": agent_code,
        "answers": [{"task_id": t, "submitted_answer": a} for t, a in answers.items()],
    }
    r = requests.post(f"{API_URL}/submit", json=payload, timeout=120)
    if not r.ok:
        raise RuntimeError(f"Scoring API answered {r.status_code}: {r.text[:300]}")
    return r.json()