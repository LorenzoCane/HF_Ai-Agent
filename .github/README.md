# 🕵🏻‍♂️ GAIA Agent

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![smolagents](https://img.shields.io/badge/smolagents-1.26-FFD21E)
![Score](https://img.shields.io/badge/course_score-19%2F20-2EA44F)
[![Hugging Face Space](https://img.shields.io/badge/🤗_Space-open-blue)](https://huggingface.co/spaces/LorenzoCane/AI_Agent_Course_Final_Assignment)

An AI agent that answers real-world questions by searching the web, reading files, listening to
recordings and watching videos. It scored **19 out of 20** on the final assignment of the
[Hugging Face Agents Course](https://huggingface.co/learn/agents-course), where the pass mark is 30%.

[Why](#why) · [Result](#result) · [How it works](#how-it-works) · [What I learned](#what-i-learned) · [Run it](#run-it) · [Links](#links)

## Why

[GAIA](https://arxiv.org/abs/2311.12983) is a benchmark for general AI assistants. Its questions are
simple for people but hard for AI: when it was published, people answered 92% of them, and GPT-4 with
plugins 15%. Knowing things is not enough. An agent has to find a source, open a file or watch a
video, combine what it finds, and give one exact answer.

I built this one step at a time from an almost empty template, testing each idea before adding the
next. The goal was to understand why an agent fails, not only to get a score. Every step, failures
included, is in **[LEARNINGS.md](../LEARNINGS.md)**. These notes were written with Claude's help while I was testing. They are a work log, not polished conclusions.


## Result

| | |
| --- | --- |
| **Score** | 19 / 20 (95%), in the submitted run of 31 December 2026 |
| **Questions** | The 20 GAIA level 1 questions chosen by the course |
| **Model** | Gemini 3.5 Flash-Lite, on the free tier |

- This is the course's own test, not a score on the official GAIA leaderboard, which covers all levels.
- It is a single run. The model does not always act the same way, so another run may score differently.
- No answer is written in the code, and this repo does not publish any.

## How it works

```mermaid
flowchart LR
    Q[Question and file] --> M[Model writes Python]
    M --> T[Tools run]
    T --> O[Result goes back to the model]
    O --> M
    M --> A[Exact answer]
```

The agent is a [smolagents](https://github.com/huggingface/smolagents) `CodeAgent`: it writes code,
sees the result, and repeats until it can answer.

| Tool | What it does |
| --- | --- |
| `web_search`, `visit_webpage` | Finds and reads web pages |
| `wikipedia_page` | Reads a Wikipedia page, today's or a past version |
| `read_file`, `run_python_file` | Opens attached files and runs scripts |
| `transcribe_audio` | Turns speech into text with Whisper, on the local machine |
| `youtube_captions`, `watch_youtube` | Reads a video's captions, or asks Gemini about it |
| `look_at_image` | Asks Gemini about a picture |

```
app.py          Interface: run, check, submit
agent.py        Model, prompt and answer clean-up
tools.py        The tools
tracing.py      Optional tracing with Langfuse
course_api.py   Questions, attachments and submission
try_one.py      Run one question from the terminal
LEARNINGS.md    What happened at each step
```

## Watching the agent think

With [Langfuse](https://langfuse.com), every question becomes a trace: each step, model request and
tool call. This is the run shown at the top of the page.

<p align="center">
  <img src="https://github.com/user-attachments/assets/4adbba3d-cef7-4a7b-af87-64ec0475355c" alt="The steps of the run as a tree, with the answer" width="99%">
</p>
<p align="center">
  <img src="https://github.com/user-attachments/assets/ff247bbb-d713-4077-90cb-d2d11d6bd10a" alt="Timeline of the run" width="25%">
  <img src="https://github.com/user-attachments/assets/841a2791-75a8-4b6d-b5a5-c81c296d3eea" alt="Every step, request and tool call, with its duration" width="73%">
</p>
<p align="center">
  <img src="https://github.com/user-attachments/assets/01c25a4c-0c4f-4765-805e-72789977b928" alt="Two scores: number of steps, and finished in time" width="49%">
  <img src="https://github.com/user-attachments/assets/15dad76b-0914-4d52-8566-695b3d75701a" alt="Technical details of the trace" width="49%">
</p>

- **Two scores** make weak runs easy to find: the number of steps, and whether the agent finished
  before its limit.
- **Real token count:** about 44k. Langfuse shows 88k because they are recorded on each request, and
  again on the whole run.
- **Optional:** set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` to turn it on.

## What I learned

- **A model's memory looks right and can be wrong.** Without web access, the agent typed statistics
  from memory and computed a confident wrong answer.
- **Better tools beat more steps.** Fixing one tool took a question from a failure after 16 steps to a
  correct answer in 2, with the same model.
- **A required argument works better than an instruction.** The agent ignored a description, but could
  not ignore a missing argument.
- **One success proves little.** The same question passed, then failed. I now repeat the tests.
- **Agents take shortcuts.** Mine once searched for the task's ID and found published solutions. It no
  longer sees the ID, and pages that mention the benchmark or the course are blocked.

## Run it

You need Python 3.12, a [Gemini API key](https://aistudio.google.com/apikey) and a Hugging Face token
with read access. Accept the terms of the
[GAIA dataset](https://huggingface.co/datasets/gaia-benchmark/GAIA) first, to get the attached files.

```bash
git clone https://github.com/LorenzoCane/HF_Ai-Agent.git
cd HF_Ai-Agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export GEMINI_API_KEY="..."
export HF_TOKEN="..."
export SPACE_ID="your-name/your-space"   # the app only accepts the owner of this Space

python try_one.py 5   # one question, from 0 to 19
python app.py         # the full interface
```

`run_python_file` runs the attached script on your computer, with a time limit but no full isolation.

## Links

- [**🤗 Code on the Space**](https://huggingface.co/spaces/LorenzoCane/AI_Agent_Course_Final_Assignment/tree/main) &nbsp;·&nbsp;
- 🎓 [Hugging Face Agents Course](https://huggingface.co/learn/agents-course) and its [student leaderboard](https://huggingface.co/spaces/agents-course/Students_leaderboard)
- 🏆 [Official GAIA leaderboard](https://huggingface.co/spaces/gaia-benchmark/leaderboard)
- 📄 [GAIA paper](https://arxiv.org/abs/2311.12983) and [dataset](https://huggingface.co/datasets/gaia-benchmark/GAIA)
- 🛠️ [smolagents](https://github.com/huggingface/smolagents)
