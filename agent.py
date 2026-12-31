# agent.py

import os
import re
import time

from openai import APIConnectionError, InternalServerError
from smolagents import ChatMessage, CodeAgent, MessageRole, OpenAIModel, ActionStep

from tools import visit_webpage, web_search, wikipedia_page, read_file, run_python_file, look_at_image, transcribe_audio, watch_youtube, youtube_captions
from tracing import trace_question

MAX_STEPS = 12

INSTRUCTIONS = """
You answer factual questions that are graded by exact text match.

For facts, find a source and read it. Never type data from memory.
Print tool results so that you can read them.
If a tool returns an ERROR, try another page or other words.

What you pass to final_answer:
- Only the answer: no explanation, no full sentence, no final period.
- A number: digits only, no thousands separator, no unit unless asked for.
- Text: as few words as possible, no abbreviations unless asked for.
- A list: one string, items separated by a comma and a space, in the order asked for.
"""


def clean_answer(answer) -> str:
    """Remove leftovers that would break an exact match."""
    if isinstance(answer, (list, tuple)):
        answer = ", ".join(str(a) for a in answer)
    text = str(answer).strip()
    text = re.sub(r"^(final\s+)?answer\s*:\s*", "", text, flags=re.I)
    if text.endswith(".") and text.count(".") == 1:
        text = text[:-1]
    return text


def warn_when_late(step, agent=None):
    """Tell the agent when few steps are left, while it can still run code."""
    left = MAX_STEPS - step.step_number
    if 1 <= left <= 4:
        step.observations = (step.observations or "") + (
            f"\n[{left} steps left. Stop exploring: compute the best answer from the data you have, then call final_answer.]"
        )


class RepairedModel(OpenAIModel):
    """Handles busy servers, empty replies, and several code blocks in one reply."""

    def ask(self, messages, *args, **kwargs):
        """Send a request. If the server is busy or unreachable, wait and try again."""
        for wait in (10, 20, 40, 60, None):
            try:
                return super().generate(messages, *args, **kwargs)
            except (InternalServerError, APIConnectionError) as e:
                if wait is None:
                    raise
                print(f"[server problem: {type(e).__name__}, trying again in {wait} s]")
                time.sleep(wait)

    def generate(self, messages, *args, **kwargs):
        message = self.ask(messages, *args, **kwargs)
        for _ in range(2):
            if message.content:
                break
            # The same request often gets the same empty reply, so change it a little.
            choices = getattr(message.raw, "choices", None)
            print(f"[empty reply, reason: {choices[0].finish_reason if choices else 'unknown'}]")
            nudge = "Your reply was empty. Do not make a function call. Write your thought as plain text, then one ```python code block."
            messages = list(messages) + [ChatMessage(role=MessageRole.USER, content=[{"type": "text", "text": nudge}])]
            message = self.ask(messages, *args, **kwargs)
        # Keep only the first code block, so the agent sees its result before going on.
        block = re.search(r"```(?:python|py)?[ ]*\n(.*?)\n[ ]*```", message.content or "", re.S)
        if block:
            message.content = message.content[:block.start()] + f"```python\n{block.group(1)}\n```"
        return message


class GaiaAgent:
    def __init__(self):
        self.model = RepairedModel(
            "gemini-3.5-flash-lite",
            api_base="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=os.environ["GEMINI_API_KEY"],
            requests_per_minute=10,
        )

    def __call__(self, question: str, file_path: str | None = None) -> str:
        if file_path:
            question += f"\n\nThe attached file is saved at: {file_path}"
        # A new agent for each question, so that nothing carries over.
        agent = CodeAgent(
            tools=[ web_search, visit_webpage, wikipedia_page, read_file, run_python_file,
                look_at_image, transcribe_audio, watch_youtube,youtube_captions],
            model=self.model,
            max_steps=MAX_STEPS,
            executor_kwargs={"timeout_seconds": 600},
            step_callbacks=[warn_when_late],
            instructions=INSTRUCTIONS,
            additional_authorized_imports=["pandas", "openpyxl"],
            code_block_tags="markdown",
        )
        # At the step limit, smolagents uses another prompt: add the format rules there too.
        agent.prompt_templates["final_answer"]["post_messages"] += (
            "\n" + INSTRUCTIONS + "\nYou cannot run code anymore. Reply with the answer only, as plain text."
        )
        
        with trace_question(question, self.model.model_id) as save:
            answer = agent.run(question)
            steps = sum(isinstance(step, ActionStep) for step in agent.memory.steps)
            for _ in range(2):  # code is never an answer: ask again
                if "```" not in str(answer):
                    break
                answer = agent.provide_final_answer(question).content
            answer = clean_answer(answer)
            save(answer, min(steps, MAX_STEPS), steps <= MAX_STEPS)
        return answer