# try_one.py

import sys
import requests
from agent import GaiaAgent

questions = requests.get("https://agents-course-unit4-scoring.hf.space/questions", timeout=30).json()
q = questions[int(sys.argv[1])]["question"]
print("QUESTION:", q)
print("ANSWER:", GaiaAgent()(q))