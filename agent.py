# agent.py

import os
import re
from smolagents import CodeAgent, OpenAIModel



INSTRUCTIONS = """
You answer factual questions that are graded by exact text match.

What you pass to final_answer:
- Only the answer: no explanation, no full sentence, no final period.
- A number: digits only, no thousands separator, no unit unless asked for.
- Text: as few words as possible, no abbreviations unless asked for.
- A list: one string, items separated by a comma and a space, in the order asked for.
"""

def clean_answer(answer) -> str:
    if isinstance(answer, (list, tuple)):
        answer = ", ".join(str(a) for a in answer)
    text = str(answer).strip()
    text = re.sub(r"^(final\s+)?answer\s*:\s*", "", text, flags=re.I)
    if text.endswith(".") and text.count(".") == 1:
        text = text[:-1]
    return text



class GaiaAgent:
    def __init__(self):
        self.model = OpenAIModel(
            "gemini-3.5-flash-lite",
             api_base="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=os.environ["GEMINI_API_KEY"],
            requests_per_minute=10,
        )

    def __call__(self,question: str) -> str:
        agent = CodeAgent(tools=[], model=self.model, max_steps=10, instructions=INSTRUCTIONS)
        return str(agent.run(question))
    
