# What I learned building a GAIA agent

Final project of the Hugging Face Agents Course. I started from the course template,
whose agent returned the same fixed sentence for every question, and added one idea
at a time. Each step records the idea, what I saw when I tested it, and the lesson.

Benchmark answers are left out on purpose, so that this repo does not leak them.

| Step | Idea | Status |
| --- | --- | --- |
| 1 | A real agent, no tools | Tested |
| 2 | Answer format | Tested, with and without the prompt |
| 3 | Web search and page reading | Tested |
| 4 | Wikipedia | Tested: failed, fixed, then correct |
| 5 | Attachments: Excel and Python files | Correct, but the Excel question is not fully stable |
| 6 | Images, audio and video | Tested: 4 of 5 look right, chess does not |
| 7 | App: separate run and submit, saved answers, owner only | Tested: 19 out of 20 |
| 8 | Deploy to the Space | Done |
| 9 | Tracing with Langfuse | Tested |

## Step 1: a real agent, no tools

**Idea.** An agent is a model in a loop: it writes code, sees the result, and repeats
until it calls `final_answer`.

**Built.** `agent.py`, with a smolagents `CodeAgent` running on Gemini Flash-Lite, and
`try_one.py`, to run a single question from the terminal.

**Test A: a logic puzzle on a table. Correct.**
The agent copied the table into a dictionary and compared every pair with a loop. It
took two steps: one to compute and print, one to read the result and answer.

**Test B: a baseball statistics question. Wrong, but convincing.**
The agent first noticed that it had no web access and replied with prose instead of
code, which caused a parsing error. It recovered at the next step, but by typing the
players' statistics from memory and running `max()` on them.

**Lessons**

- `CodeAgent` is strong when the question contains all the data, because it computes
  instead of guessing.
- Correct code on made-up data gives a confident wrong answer. Read where the numbers
  come from, not only the final answer.
- A failed step is not a failed run: the error goes back to the model, which can correct
  itself.
- Every step resends the whole history, so long runs cost more and more tokens.

**Design choices**

- A new `CodeAgent` for each question, so that nothing carries over between questions.
- `max_steps` stops an agent that goes in circles.
- `requests_per_minute` keeps the agent under the free tier's limit.
- The API key is read from an environment variable and never written in the code.

## Step 2: answer format

**Idea.** Grading is by exact text match, so `The answer is 42.` fails where `42` passes.

**Built.** `INSTRUCTIONS`, which tells the model how to write its answer, and
`clean_answer`, which removes leftovers such as `FINAL ANSWER:` or a final period.

**Design choices**

- Two layers: the prompt prevents most format problems, and the code catches the rest.
- `clean_answer` can be tested alone, without calling the model or using any quota.

**Test: a question written backwards. Correct, and in the right format.**
The agent reversed the text with `[::-1]` instead of trying to read it backwards. Its
first attempt was a syntax error, because the question contains double quotes and the
agent had wrapped it in double quotes. It read the error, switched to single quotes and
succeeded, then answered with a single word.

**Lessons**

- Clear error messages matter: the agent fixed its code because the error showed the
  exact line and position.
- One correct answer does not prove that the prompt helped, so I ran the comparison below.

**Experiment: the same question with three versions of the prompt. Always correct.**

| | Full instructions | No instructions | Without the "decode" line |
| --- | --- | --- | --- |
| Correct | Yes | Yes | Yes |
| Steps | 3 | 1 | 1 |
| Input tokens at step 1 | 2,295 | 2,185 | 2,281 |

Without instructions, the model read the backwards text directly and answered at once.
With the full version, it probably followed the line "decode it first", used code, and hit
the quote bug on the way. Removing only that line brought it back to one step.

**Decision.** Keep the format rules, remove the "decode" line.

**Lessons from the experiment**

- An instruction can make an easy question longer. Each line of the prompt should earn
  its place, and it is paid for at every step (96 tokens for the version I kept).
- This question does not test the format rules, because its answer is a single word either
  way. Lists and numbers are needed to judge those.
- Change one thing at a time: that is what pointed to a single line of the prompt.
- One run of each is a hint, not proof: the model does not behave the same way every time.

## Step 3: web search and page reading

**Idea.** A better prompt cannot replace a missing source. Test B needs real data.

**Built.** `tools.py`, with `web_search` and `visit_webpage`.

**Design choices**

- A tool's docstring is part of the prompt: the model reads it to decide when and how to
  use the tool.
- Tools return errors as text, so the agent can try another way instead of crashing.
- `visit_webpage` has a `find` option that returns only the useful passages, to save tokens.
- Search results from huggingface.co are skipped, because many published course solutions
  contain the answers.

**Test: the baseball question again (Test B of step 1). Now correct, from a real source.**

| | Without web (step 1) | With web (step 3) |
| --- | --- | --- |
| Correct | No | Yes |
| Source of the numbers | The model's memory | A statistics page it opened |
| Steps | 2 | 5 |
| Total input tokens | 4,966 | 28,064 |

The first site refused the request (error 403), so the agent tried another result. The page
was longer than what it had printed, so it printed the end too. It then built a table of all
the players and computed the maximum.

**Lessons**

- The model's memory was close enough to look right, and wrong enough to pick the wrong
  player. Two players were separated by a single walk.
- Returning errors as text works: the 403 cost one step, not the whole run.
- Variables survive between steps: the agent printed the rest of the page without
  downloading it again.
- Reliable answers cost more: about 6 times more input tokens here, partly because of the
  site's menus.
- Weak point: the agent retyped the whole table by hand instead of parsing the text it
  already had. It was accurate this time, but it is slow and a typo would go unnoticed.

## Step 4: Wikipedia

**Idea.** Several questions rely on Wikipedia, and one asks for a past version of a page.
A dedicated tool is more reliable than searching the web and hoping for the right page.

**Built.** `wikipedia_page`, using Wikipedia's official API. The text clean-up and the
`find` option are now shared with `visit_webpage`.

**Design choices**

- `as_of` reads the version that was live on a given date, so the answer does not change
  when the page is edited.
- If the title is not exact, the tool searches for the closest page.
- The first line of the result gives the page title and version date, so the agent can
  check that it is reading the right thing.

**First test: counting an artist's albums over ten years. Failed.**
The agent used all its steps and about 212,000 input tokens, then answered with a long
paragraph that contradicted itself. Under exact match, that scores zero whatever it says.

| What I saw | Cause | Fix |
| --- | --- | --- |
| The album table stopped halfway | The tool cut the page at 20,000 characters without saying so | Pages, with "the text continues: use page=2" |
| Much of the text was link addresses | Links were kept in Wikipedia pages | Links removed for Wikipedia |
| `find` returned the same passage twice and missed the table | Overlapping matches, and only the first 5 shown | Overlaps merged, and the tool says when some are hidden |
| Wikipedia refused with error 429 | The same page was downloaded at each call | Saved copy, plus wait and retry |
| Many searches returned nothing | The search engine failed from time to time | Automatic retry |
| It read today's page, not the 2022 one | The tool description did not say when to use `as_of` | Clearer description |
| The final answer was a paragraph | At the step limit, smolagents asks for an answer with another prompt, without my format rules | Format rules added to that prompt |

**Lessons**

- Most of the failure came from the tools, not the model. Read what the tool returned
  before blaming the model.
- A tool must say when it hides something. The agent could not know that the table went on.
- An agent that is stuck repeats itself, and each repeat costs more than the last.
- There can be more than one prompt: the last-chance answer has its own.

**Second test, with the fixed tools: correct.**

| | Before the fixes | After |
| --- | --- | --- |
| Correct and in the right format | No | Yes |
| Steps | 16, then the limit | 2 |
| Total input tokens | About 212,000 | 11,453 |

The model was the same. With the whole table in front of it, it only had to count.

**Lessons**

- Better tools made more difference than more steps: about 18 times fewer input tokens.
- The right number can hide wrong reasoning. The failed run mentioned the same number, but
  it had counted an album that Wikipedia dates outside the period.
- Still wrong: the agent again read today's page instead of the 2022 version, so the
  clearer description of `as_of` was not enough.

**Third change: `as_of` is now required.** The agent must choose a date, a year or
`"today"` on every call. If it forgets, it gets an error that names the missing argument.

- To make a model consider something, build it into the tool instead of only describing it.
- The tool accepts a year alone and reads the last version of that year, so the model does
  not have to work out the date.

**Result: fixed.** The agent passed `as_of="2022"`, read the version of 9 December 2022, and
the answer was correct. That version and today's page list the same albums for the period.

**A new problem: 3 of the 6 steps were lost to badly formatted replies.** One reply was
empty, and in two the model put its code between Markdown fences, while smolagents expects
`<code>` tags by default.

- Change made: `code_block_tags="markdown"`, so that the agent is asked for the format this
  model tends to write anyway.
- Lesson: when a model keeps making the same format mistake, it can be easier to adapt the
  format than to correct the model.

**Result of the format change: no format error in the next run (6 steps out of 6 were valid).**
It was another question, so this is a good sign rather than a strict comparison.

**Another question: who nominated a given Wikipedia article for a quality label. Correct.**
The answer is not in the article. The agent searched, found Wikipedia's log of nominations
for that month, looked for the topic with `find`, and read the name next to "Nominator".

- For questions about Wikipedia itself, the useful pages are often behind the articles:
  logs, discussions and histories.
- It opened Wikipedia with `visit_webpage`, because the search results gave it the address.
  The choice of `as_of` for a past event is therefore still untested.
- The output showed repeated passages that I had already fixed: my `tools.py` was a mix of
  two versions. Replace whole files and check which version is running.

## Step 5: attachments

**Idea.** Five of the 20 questions come with a file, and the template never gives it to the
agent.

**Built.** `course_api.py`, which downloads the questions and files, and two tools:
`read_file` and `run_python_file`.

**Design choices**

- The course's file address has been reported broken for months, so the code falls back to
  the original GAIA dataset, which needs a Hugging Face token.
- The agent receives the path of the file, and pandas is allowed for calculations.
- The script tool starts scripts with a nearly empty environment and a time limit. This
  keeps the API keys out of their environment, but it is not a full sandbox.

**Test: total food sales from an Excel file, without the drinks. Correct.**
The agent listed the columns, chose the food ones by name, and let pandas do the sum. This
time it did not retype any number.

**Something odd: in its first step, it printed the same table about ten times.**
Likely cause: my switch to Markdown. With `<code>` tags, the model is stopped at the end of
its first code block. With Markdown, it is not, so it can write several blocks in one reply,
and smolagents joins them and runs them all. The agent could then answer before seeing any
result.

**Fix.** A small class around the model keeps only the first code block, accepts fences with
no language name, and asks again when a reply is empty.

**Lessons**

- A fix can bring a new problem. Read the whole output, even when the answer is right.
- The loop only works if the agent sees each result before it writes the next step.
- Leave the understanding to the model (is ice cream a drink?) and the arithmetic to pandas.

**Test with a Python file: correct.**
The agent read the script, then ran it instead of guessing. One code block per step, 3 steps.

**The Excel question again, same file: failed.**
It had the whole table at step 2, but wondered whether the numbers were dollars or
quantities, and went looking for prices. It searched the web for the file's name, which is
the task's ID, found published solutions to this course and opened one. That page showed no
content. At the step limit, it gave a piece of code as its answer.

| What I saw | Fix |
| --- | --- |
| It searched for the task's ID | The agent gets a copy named `attachment.xlsx`, so it never sees the ID |
| It opened a repository of solutions | Pages that mention the benchmark or the course are blocked, in search and in visits |
| It looked for details the question does not mention | A new instruction: take the question as written, and answer once the data is there |
| Its answer was code | The last prompt forbids code, and the agent is asked again if it still sends some |

**Lessons**

- One success is not proof. The same question passed, then failed, so I now repeat the tests.
- An agent looks for shortcuts nobody asked for. Fair results need barriers in the tools,
  not only good intentions in the prompt.
- Anything the agent can see can change what it does, even a file name.

**Control: the previous version again, without the latest fixes.**

| Excel question | Version | Correct | Steps |
| --- | --- | --- | --- |
| Run 1 | Before the reply repair | Yes | 3 |
| Run 2 | With the reply repair | No | 12, then the limit |
| Run 3 | Before the reply repair | Yes | 10 |

Run 3 had the same doubt as run 2 (dollars or quantities?), but read the question again and
settled it. So the doubt comes from the model, not from the reply repair. The Python question
was correct again, in 3 steps.

- Keeping the old version for a control run showed what the change did not cause.

**Test after the fixes: failed again.**
The task's ID was hidden this time and no solution was found. But the agent had the same
doubt, ignored the new instruction, used its 12 steps without ever adding up the columns, and
gave an invented number at the end.

**The likely root cause: the model hardly thinks.**
Google's documentation says that Gemini 3.5 Flash-Lite uses "minimal" thinking by default,
and advises "medium" or "high" for reasoning in several steps.

- `reasoning_effort="medium"`: more thinking per request, for the same number of requests.
- A countdown: from 4 steps before the limit, the agent is told to compute and answer while
  it can still run code.
- The instruction that did not work was removed.

**Lessons**

- I had been treating symptoms. Read the model's documentation early: the defaults may not
  suit an agent.
- A wrong number that looks right is worse than an error, because nothing signals it.

**Test with more thinking: interrupted, so no conclusion yet.**
Google's server was busy (error 503) at step 7 and the program stopped. Before that, two of
the six steps were empty replies, even after three identical tries, and the agent was still
checking the file instead of adding up the columns.

- Busy server: the agent now waits 10, 20, 40, then 60 seconds and tries again.
- Empty replies: the second try now adds a short reminder, and the reason given by the server
  is printed.
- `openpyxl` is allowed. The agent asked for it in several runs, and pandas does not show the
  number format of a cell, such as a dollar sign.

**Lessons**

- Sending the same request again is a poor way to fix a bad reply. Change something.
- Record why something fails before guessing at a fix.
- A blocked tool that the agent keeps asking for is worth a look: the request may be sensible.
- Keep the goal in view: the pass mark is 6 questions out of 20. One stubborn question must
  not take all the time.

**Last test: correct, in 9 steps, and the cause of the empty replies is known.**
The server gave the reason: `MALFORMED_FUNCTION_CALL`. The model tries to use Gemini's own
function calling, while a `CodeAgent` expects Python code. The reminder worked in three of the
four steps where it was needed. The agent added up the columns at step 7, before the countdown
started.

- Printing the reason took one line, and replaced several guesses.
- Each empty reply uses a request, so it costs part of the daily quota.
- The question was correct in 3 of the 5 runs that finished. I keep this version and move on.

## Step 6: images, audio and video

**Idea.** Five questions need eyes or ears: one image, two recordings and two videos.

**Built.** `look_at_image`, `transcribe_audio` and `watch_youtube`, which all use one function
that sends the media to Gemini with a question.

**Design choices**

- The agent's model does not see the media itself. It asks a tool and gets text back, as with
  any other tool.
- The tools try a stronger model first. It has a small free daily quota, but there are few
  media questions. The usual model takes over when the first one refuses.
- I also told the model never to use a function call, the cause of the empty replies. It made
  no difference, so I removed that line.

**Then: speech without Gemini.** Whisper now runs on my computer for recordings, and YouTube
captions give the words of a video. Gemini is kept for what has to be seen.

**First audio test: failed, with an invented answer.**
The recording was never transcribed. The agent searched the web for the fictional professor,
tried to read the sound file as text, and made up page numbers at the end.

| What I saw | Cause | Fix |
| --- | --- | --- |
| `unexpected keyword argument 'metadata_errors'` | The newest version of the `av` library no longer works with faster-whisper | `av<19` |
| `exceeded the maximum execution time of 30 seconds` | smolagents limits each step to 30 seconds, less than a model download or a long video | Limit raised to 10 minutes |
| It read an mp3 as text | `read_file` accepted any file | It now refuses media and names the right tool |

**Lessons**

- A test with a simulated part does not test that part. The tool had passed, because no real
  sound file had been decoded.
- Pin the versions of libraries that depend on each other.
- When its only source fails, this agent invents an answer. Always read how it got there.

**Second audio test: correct, in 2 steps.** Whisper gave a clear transcript. The agent kept
the page numbers and left out the problem numbers, which were the trap.

**Back to the default thinking level.** With "medium", runs had 2 to 8 empty replies and slow steps.
With the default, this run had none, and each step took a few seconds. Google advises more
thinking for work in several steps, but it did not suit this setup.

- Documentation gives a good idea to try, not a result. The test decides.

**Other media questions**

| Question | Tool | Result |
| --- | --- | --- |
| Second recording | Whisper | Correct, in 2 steps |
| What a character says in a video | Captions, then Gemini as a check | Correct, both agree |
| Counting bird species in a video | Gemini; the smaller model answered | Looks right, not checked by eye |
| Winning move from a picture of a chess board | Gemini, the stronger model | Very likely wrong |

- Speech was the easy part: a local model and captions gave the exact words within seconds.
  Questions about the picture took 1 to 4 minutes each.
- When captions were missing, the error message named the other tool, and the agent used it.
- The chess explanation was confident and detailed, and says nothing about whether it is
  right. One request had to read the board and also find the move. A better design would read
  the position first, then give it to a chess engine.
- I stop here with chess: one question is not worth a new tool today.

## Step 7: the app

**Idea.** The template answers and submits in one click, so a crash loses everything and
nothing can be checked first.

**Built.** A new `app.py` with two buttons, one to run and one to submit.

**Design choices**

- Each answer is saved as soon as it is found. A second run only retries the missing ones.
- A failed question is left out of the submission instead of sending an error message.
- Only the owner can run or submit: the Space is public, but uses my keys and my quota.
- The answers cannot be edited in the table, so the score is the agent's own.

**Result: 19 out of 20 (95%).** The app ran on my computer, answered all 20 questions and
submitted them. The course asks for 30%.

- Eight of the questions had never been tried before this run, so the tools work beyond the
  questions I used to build them.
- It is one run. Some questions had failed in earlier tests, so another run could score lower.

## Step 9: tracing with Langfuse

**Idea.** I had been debugging by reading long terminal outputs. A trace shows the same run as
a tree: each step, model request and tool call, with its duration and tokens.

**Built.** `tracing.py`, which groups everything the agent does for one question, and adds two
scores: the number of steps, and whether the agent finished before its limit.

**Design choices**

- Tracing is optional. Without the Langfuse keys, the agent works as before.
- A problem with Langfuse must never stop the agent. In a first version, asking for the link of
  the trace crashed the run when the server could not be reached, and the answer was lost.
- No API key was found in the traces during the tests.
- Traces show questions and answers, so I only share one made with a question of my own.

**Result.** For my own test question, the agent gave the right answer in 7 steps, 42 seconds and
about 44,000 tokens.

- All tools first appeared as `SimpleTool`. They now have their real names, because a trace is
  only useful if it can be read.
- The model takes most of the time: about 36 of the 42 seconds. The tools take 6.
- The saved copy of Wikipedia pages (step 4) is visible: three of the five calls took about a
  millisecond, because the page was already there.
- Requests get more expensive along the way: the last one cost 3.4 times as much as the first.
  Each step resends the whole history, which I had noticed in step 1 and can now see.
- Check the totals. The top of the trace shows 88,000 tokens, twice the real number, because the
  tokens are recorded on each request and again on the whole run. The cost is counted once.
- That cost is an estimate from list prices. On the free tier, I paid nothing.