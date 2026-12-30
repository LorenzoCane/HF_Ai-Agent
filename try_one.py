# try_one.py

import sys

import course_api
from agent import GaiaAgent

q = course_api.get_questions()[int(sys.argv[1])]
path = course_api.get_attachment(q)
print("QUESTION:", q["question"])
print("FILE:", path)
print("ANSWER:", GaiaAgent()(q["question"], path))
