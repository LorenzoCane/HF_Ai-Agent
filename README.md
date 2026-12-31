---
title: GAIA Agent - Final Assignment
emoji: 🕵🏻‍♂️
colorFrom: indigo
colorTo: indigo
sdk: gradio
sdk_version: 5.25.2
python_version: "3.12"
app_file: app.py
pinned: false
hf_oauth: true
# optional, default duration is 8 hours/480 minutes. Max duration is 30 days/43200 minutes.
hf_oauth_expiration_minutes: 480
---

# GAIA agent

Final project of the Hugging Face Agents Course: an agent that answers 20 questions from the
GAIA benchmark by searching the web, reading files, listening to recordings and watching videos.

**Score: 19 out of 20 (95%)** in the submitted run of 31 December 2026. The course asks for 30%.
Results vary between runs, because the model does not always act the same way.

## How it works

A [smolagents](https://github.com/huggingface/smolagents) `CodeAgent` runs on Gemini 3.5
Flash-Lite. It writes Python, sees the result, and repeats until it has an answer.

| Tool | Use |
| --- | --- |
| `web_search`, `visit_webpage` | Find and read web pages |
| `wikipedia_page` | Read a Wikipedia page, today's or a past version |
| `read_file`, `run_python_file` | Open attached files and run scripts |
| `transcribe_audio` | Turn speech into text with Whisper, on the local machine |
| `youtube_captions`, `watch_youtube` | Read a video's captions, or ask Gemini about it |
| `look_at_image` | Ask Gemini about a picture |

| File | Role |
| --- | --- |
| `app.py` | Interface: run, check, submit |
| `agent.py` | Model, prompt and answer clean-up |
| `tools.py` | The tools |
| `course_api.py` | Questions, attachments and submission |
| `try_one.py` | Run one question from the terminal |

## What I learned

- **A model's memory looks right and can be wrong.** Without web access, the agent typed
  statistics from memory and computed a confident wrong answer.
- **Tools matter more than steps.** Fixing one tool took a question from 16 steps and a failure
  to 2 steps and a correct answer, with the same model.
- **A required argument works better than an instruction.** The agent ignored a description, but
  could not ignore a missing argument.
- **One success proves little.** The same question passed, then failed. I repeat the tests.
- **Agents take shortcuts.** Mine once searched for the task's ID and found published solutions.
  It no longer sees the ID, and pages that mention the benchmark or the course are blocked.

The full story, with the failures, is in [LEARNINGS.md](LEARNINGS.md).

## Run it yourself

1. Accept the terms of the [GAIA dataset](https://huggingface.co/datasets/gaia-benchmark/GAIA).
2. Set `GEMINI_API_KEY`, and `HF_TOKEN` with read access.
3. `pip install -r requirements.txt`
4. `python try_one.py 5` for one question, or `python app.py` for the interface.

The app only accepts the owner of the Space. On your own copy of the Space, that is you. On your
computer, set `SPACE_ID` to `your-name/your-space`.