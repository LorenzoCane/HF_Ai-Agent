# agent.py

import os
from smolagents import CodeAgent, OpenAIModel

class GaiaAgent:
    def __init__(self):
        self.model = OpenAIModel(
            "gemini-3.5-flash-lite",
             api_base="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=os.environ["GEMINI_API_KEY"],
            requests_per_minute=10,
        )