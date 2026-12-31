"""Optional tracing with Langfuse. Without the LANGFUSE_* keys, it does nothing."""
import os
from contextlib import contextmanager

ENABLED = bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))

if ENABLED:
    from langfuse import get_client, propagate_attributes
    from openinference.instrumentation.smolagents import SmolagentsInstrumentor
    from smolagents import Tool

    import tools

    langfuse = get_client()
    SmolagentsInstrumentor().instrument()  # records every step, model request and tool call

    # Traces show the class name of a tool, which is "SimpleTool" for all of mine: use the real name.
    for item in vars(tools).values():
        if isinstance(item, Tool):
            type(item).__name__ = item.name


def show_link():
    """Print the address of the trace. A problem with Langfuse must never stop the agent."""
    try:
        print("[trace]", langfuse.get_trace_url())
    except Exception as e:
        print(f"[trace not available: {type(e).__name__}]")


@contextmanager
def trace_question(question: str, model: str):
    """Group everything the agent does for one question in one trace.

    Gives back a function to call with the answer, the number of steps, and
    whether the agent finished before the step limit.
    """
    if not ENABLED:
        yield lambda answer, steps, in_time: None
        return
    try:
        with langfuse.start_as_current_observation(as_type="agent", name="gaia-question", input=question) as span:
            def save(answer, steps, in_time):
                span.update(output=answer)
                span.score_trace(name="steps", value=steps, data_type="NUMERIC")
                span.score_trace(name="finished_in_time", value=int(in_time), data_type="BOOLEAN")

            with propagate_attributes(trace_name="gaia-question", tags=[model]):
                yield save
            show_link()
    finally:
        langfuse.flush()  # send everything now, even after an error