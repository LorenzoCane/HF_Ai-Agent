# tools.py
import base64
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import date
from functools import lru_cache
from youtube_transcript_api import YouTubeTranscriptApi

import pandas as pd
import requests
from bs4 import BeautifulSoup
from ddgs import DDGS
from markdownify import markdownify
from smolagents import tool

HEADERS = {"User-Agent": "gaia-course-agent/1.0 (https://huggingface.co/spaces/LorenzoCane/AI_Agent_Course_Final_Assignment)"}
WIKI_API = "https://en.wikipedia.org/w/api.php"
PAGE_SIZE = 20000
# Pages that publish the benchmark or solutions to this course: reading them would be cheating.
LEAK = re.compile(r"GAIA[\W_]{0,3}(\w+[\W_]+){0,3}([Bb]enchmark|[Aa]gent|[Vv]alidation|[Ll]evel)|[Aa]gents?[ _-][Cc]ourse")


#=============================================================
# FUNCTIONS
#=============================================================

def is_leak(url: str, text: str) -> bool:
    return "huggingface.co" in url or bool(LEAK.search(url + " " + text))

def to_text(html: str, links: bool = True) -> str:
    """Convert HTML to text, without menus, scripts, images and reference marks."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "img"]) + soup.select(".navbox, .mw-editsection, sup.reference"):
        tag.decompose()
    text = markdownify(str(soup), strip=[] if links else ["a"])
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def passages(text: str, find: str, page: int) -> str:
    """Return one page of the text, or the passages around `find`. Always say what is missing."""
    if not find:
        total = max(1, -(-len(text) // PAGE_SIZE))
        page = min(max(page, 1), total)
        more = f". The text continues: use page={page + 1}" if page < total else ""
        return f"[page {page} of {total}{more}]\n" + text[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
    parts, end = [], 0
    spots = [m.start() for m in re.finditer(re.escape(find), text, re.I)]
    for s in spots:
        if s >= end:  # skip matches already shown in the previous passage
            end = s + 1500
            parts.append(text[max(0, s - 300):end])
    if not parts:
        return f"'{find}' not found."
    more = " Only the first 8 are shown: use a more precise text, or read by page." if len(parts) > 8 else ""
    return f"[{len(parts)} passages.{more}]\n" + "\n\n[...]\n\n".join(parts[:8])


def wiki_api(**params) -> dict:
    for attempt in range(4):
        r = requests.get(WIKI_API, params={"format": "json", "formatversion": 2, **params}, headers=HEADERS, timeout=30)
        if r.status_code != 429:
            break
        wait = r.headers.get("Retry-After", "")
        time.sleep(min(int(wait) if wait.isdigit() else 5 * (attempt + 1), 60))
    r.raise_for_status()
    return r.json()


@lru_cache(maxsize=50)
def wiki_text(title: str, as_of: str) -> str:
    """Download a page once; later calls with the same title and date use the saved copy."""
    when = {"rvlimit": 1, "rvstart": f"{as_of}T23:59:59Z"} if as_of else {}

    def lookup(name):
        data = wiki_api(action="query", prop="revisions", rvprop="ids|timestamp", titles=name, redirects=1, **when)
        return data["query"]["pages"][0]

    page = lookup(title)
    if "revisions" not in page:
        hits = wiki_api(action="query", list="search", srsearch=title, srlimit=1)["query"]["search"]
        if not hits:
            raise ValueError(f"no page matches '{title}'")
        page = lookup(hits[0]["title"])
        if "revisions" not in page:
            raise ValueError(f"'{hits[0]['title']}' did not exist on that date")
    revision = page["revisions"][0]
    html = wiki_api(action="parse", oldid=revision["revid"], prop="text")["parse"]["text"]
    return f"# {page['title']} (version of {revision['timestamp'][:10]})\n" + to_text(html, links=False)


@lru_cache(maxsize=50)
def web_text(url: str) -> str:
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return to_text(r.text)

#=============================================================
# TOOLS
#=============================================================


#Try to avoid solution with this little filters


@tool
def web_search(query: str) -> str:
    """Search the web. Returns titles, URLs and snippets. Open a result with visit_webpage.

    Args:
        query: Short search query, a few keywords.
    """
    for attempt in range(3):
        try:
            hits = DDGS().text(query, max_results=10)
            break
        except Exception as e:
            error = str(e)
            time.sleep(3 * (attempt + 1))
    else:
        return f"ERROR: {error} The search engine may be busy. Try other words, or open a page directly."
    hits = [h for h in hits if not is_leak(h["href"], h["title"] + " " + h["body"])]
    return "\n\n".join(f"{h['title']}\n{h['href']}\n{h['body'][:500]}" for h in hits) or "No results. Try other words."


@tool
def visit_webpage(url: str, find: str = "", page: int = 1) -> str:
    """Read a web page as text, tables included.

    Args:
        url: Full URL.
        find: Optional text to look for. Returns only the passages around it.
        page: Page of the text to read, when it is long and find is empty.
    """
    try:
        text = web_text(url)
        if is_leak(url, text):
            return "ERROR: this page publishes the benchmark, so it is blocked. Work it out from other sources."
        return passages(text, find, page)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}. Try another page."


@tool
def wikipedia_page(title: str, as_of: str, find: str = "", page: int = 1) -> str:
    """Read an English Wikipedia page, tables included.

    Args:
        title: Page title, or search words if you do not know the exact title.
        as_of: Which version to read. "today", unless the question asks for a past version of Wikipedia: then a date YYYY-MM-DD, or a year YYYY for the last version of that year.
        find: Optional text to look for, such as a section title. Returns only the passages around it.
        page: Page of the text to read, when it is long and find is empty.
    """
    try:
        day = as_of.strip().lower()
        if day == "today":
            day = ""
        elif re.fullmatch(r"\d{4}", day):
            day += "-12-31"
        else:
            date.fromisoformat(day)  # raises an error if the date is not valid
        text = wiki_text(title, day)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}. Try another title or date."
    header, body = text.split("\n", 1)
    return header + "\n" + passages(body, find, page)


@tool
def read_file(path: str) -> str:
    """Read a local text, code, CSV or Excel file. To calculate on a table, load it with pandas instead.

    Args:
        path: Local path of the file.
    """
    if (mimetypes.guess_type(path)[0] or "").startswith(("audio/", "image/", "video/")):
        return "ERROR: this is not a text file. Use transcribe_audio or look_at_image."
    try:
        if path.lower().endswith((".xlsx", ".xls")):
            sheets = pd.read_excel(path, sheet_name=None)
            return "\n\n".join(f"Sheet '{name}', {len(df)} rows:\n{df.head(100).to_markdown()}" for name, df in sheets.items())
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()[:PAGE_SIZE]
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


@tool
def run_python_file(path: str) -> str:
    """Run a local Python script and return what it prints. Read it first with read_file. Limit: 2 minutes.

    Args:
        path: Local path of the .py file.
    """
    # The script gets a nearly empty environment, so it cannot read the API keys from it.
    env = {"PATH": os.environ.get("PATH", "")}
    try:
        p = subprocess.run([sys.executable, "-I", path], capture_output=True, text=True, timeout=120, env=env, cwd=tempfile.gettempdir())
    except subprocess.TimeoutExpired:
        return "ERROR: the script did not finish in 2 minutes."
    return f"Printed:\n{p.stdout[-5000:]}\nErrors:\n{p.stderr[-2000:]}"


# Models for images, audio and video. The first is stronger but has a small free daily
# quota, so the second takes over when it refuses.
MEDIA_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


def ask_gemini(media: dict, question: str) -> str:
    """Send one image, sound or video with a question, and return the text of the answer."""
    error = ""
    for wait in (20, 40, 0):
        for model in MEDIA_MODELS:
            r = requests.post(
                GEMINI_URL.format(model),
                headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                json={"contents": [{"parts": [media, {"text": question}]}]},
                timeout=300,
            )
            if r.ok:
                parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                if text:
                    print(f"[media answered by {model}]")
                    return text
                error = "empty answer"
            else:
                error = f"{r.status_code} {r.text[:300]}"
                if r.status_code not in (404, 429, 500, 503):
                    raise RuntimeError(error)
        time.sleep(wait)
    raise RuntimeError(error)


def local_file(path: str, default_type: str) -> dict:
    """Prepare a local file for ask_gemini."""
    kind = mimetypes.guess_type(path)[0] or default_type
    with open(path, "rb") as f:
        return {"inline_data": {"mime_type": kind, "data": base64.b64encode(f.read()).decode()}}


@tool
def look_at_image(path: str, question: str) -> str:
    """Ask a question about a local image.

    Args:
        path: Local path of the image.
        question: What to find out, with all the details that matter.
    """
    try:
        return ask_gemini(local_file(path, "image/png"), question)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


@lru_cache(maxsize=1)
def whisper():
    """Load the speech model once. The first use downloads it."""
    from faster_whisper import WhisperModel
    return WhisperModel("small", device="cpu", compute_type="int8")


@tool
def transcribe_audio(path: str) -> str:
    """Write down everything that is said in a local audio file.

    Args:
        path: Local path of the audio file.
    """
    try:
        segments, _ = whisper().transcribe(path)
        return " ".join(s.text.strip() for s in segments)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


@tool
def watch_youtube(url: str, question: str) -> str:
    """Ask a question about a YouTube video. Both the picture and the sound are analysed.

    Args:
        url: Address of the YouTube video.
        question: What to find out, with all the details that matter.
    """
    try:
        return ask_gemini({"file_data": {"file_uri": url}}, question)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}. Search the web for information about this video instead."

@tool
def youtube_captions(url: str) -> str:
    """Read what is said in a YouTube video, with times in seconds. Use it first for questions about speech.

    Args:
        url: Address of the YouTube video.
    """
    try:
        video_id = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url).group(1)
        lines = YouTubeTranscriptApi().fetch(video_id, languages=["en", "en-US", "en-GB"])
        return "\n".join(f"[{line.start:.0f}s] {line.text}" for line in lines)[:PAGE_SIZE]
    except Exception as e:
        return f"ERROR: {type(e).__name__}: no captions available. Try watch_youtube instead."