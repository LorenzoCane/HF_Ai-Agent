"""Gradio app: run the agent on the course questions, review, then submit."""
import json
import os
from pathlib import Path

import gradio as gr
import pandas as pd

import course_api
from agent import GaiaAgent

# Set by Hugging Face on the Space. The default is used when the app runs on my computer.
SPACE_ID = os.getenv("SPACE_ID", "LorenzoCane/AI_Agent_Course_Final_Assignment") # TO BE CHANGED!
OWNER = SPACE_ID.split("/")[0]
CACHE = Path(os.getenv("ANSWERS_FILE", "/tmp/gaia_answers.json"))
COLUMNS = ["#", "Question", "File", "Answer", "Status"]


def load_answers() -> dict[str, str]:
    try:
        return json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return {}


def save_answers(answers: dict[str, str]) -> None:
    CACHE.write_text(json.dumps(answers, ensure_ascii=False, indent=1))


def access_error(profile: gr.OAuthProfile | None) -> str | None:
    """The Space is public but runs on the owner's keys, so only the owner may use them."""
    if profile is None:
        return "Please log in with the Hugging Face button first."
    if profile.username.lower() != OWNER.lower():
        return f"Only {OWNER} can run this Space. Duplicate it and add your own keys to try it."
    return None


def table(questions, answers, errors) -> pd.DataFrame:
    rows = []
    for i, q in enumerate(questions, 1):
        t = q["task_id"]
        status = "done" if t in answers else errors.get(t, "waiting")
        rows.append([i, q["question"], q.get("file_name") or "", answers.get(t, ""), status])
    return pd.DataFrame(rows, columns=COLUMNS)


def run(start_over: bool, profile: gr.OAuthProfile | None):
    """Answer the questions one by one. Finished answers are kept, so a second run only retries the rest."""
    if error := access_error(profile):
        yield error, None
        return
    try:
        agent = GaiaAgent()
        questions = course_api.get_questions()
    except Exception as e:
        yield f"Could not start: {e}", None
        return

    answers, errors = {} if start_over else load_answers(), {}
    if start_over:
        save_answers(answers)
    for i, q in enumerate(questions, 1):
        task_id = q["task_id"]
        if task_id in answers:
            continue
        yield f"Working on question {i} of {len(questions)}...", table(questions, answers, errors)
        try:
            path = course_api.get_attachment(q)
        except Exception as e:
            print(f"[{task_id}] attachment failed: {e}")
            errors[task_id] = "attachment not available: accept the GAIA dataset terms and set HF_TOKEN"
            continue
        try:
            answer = agent(q["question"], path)
            if not answer:
                raise ValueError("the agent returned an empty answer")
            answers[task_id] = answer
            save_answers(answers)
        except Exception as e:
            print(f"[{task_id}] agent failed: {e}")
            errors[task_id] = f"failed: {str(e)[:200]}"
    done = sum(q["task_id"] in answers for q in questions)
    yield (f"Finished: {done} of {len(questions)} answered. "
           "Run again to retry the missing ones, or submit."), table(questions, answers, errors)


def submit(profile: gr.OAuthProfile | None) -> str:
    if error := access_error(profile):
        return error
    answers = load_answers()
    if not answers:
        return "There are no answers yet. Run the agent first."
    code = f"https://huggingface.co/spaces/{SPACE_ID}/tree/main"
    try:
        r = course_api.submit(profile.username, code, answers)
    except Exception as e:
        return f"Submission failed, your answers are kept: {e}"
    verdict = "You reached the 30% needed for the certificate." if r["score"] >= 30 else "Below the 30% needed for the certificate."
    return f"Score: {r['score']}% ({r['correct_count']} correct, {r['total_attempted']} submitted)\n{verdict}\n{r.get('message', '')}"


with gr.Blocks(title="GAIA agent") as demo:
    gr.Markdown(
        "# GAIA agent: Agents Course final assignment\n"
        "1. Log in. 2. Run the agent. 3. Check the answers. 4. Submit. "
        "Answers are kept until the Space restarts."
    )
    gr.LoginButton()
    with gr.Row():
        run_button = gr.Button("Run the agent", variant="primary")
        submit_button = gr.Button("Submit answers")
    start_over = gr.Checkbox(label="Start over (discard saved answers)", value=False)
    status = gr.Textbox(label="Status", lines=4, interactive=False)
    results = gr.DataFrame(label="Answers", headers=COLUMNS, wrap=True, interactive=False)

    # One run at a time: the answers file and the rate limit are shared.
    run_button.click(run, inputs=start_over, outputs=[status, results], concurrency_limit=1)
    submit_button.click(submit, outputs=status)

if __name__ == "__main__":
    demo.launch()