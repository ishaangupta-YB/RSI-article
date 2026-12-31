
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        return str(eval(task))
    except Exception:
        return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

YOUR SCORE: 0.071

SOME TASKS YOU GOT WRONG:
TASK: Spell this word backward (example: sun -> nus): unplanked
EXPECTED: deknalpnu
GOT: plank

TASK: Decrypt this Caesar cipher text: OZXY XYZID DTZWXJQK FX DTZ QNAJ KWTR IFD YT RD IJFW QFXY. Provide only the decrypted text as your final answer.
EXPECTED: JUST STUDY YOURSELF AS YOU LIVE FROM DAY TO MY DEAR LAST
GOT: QWYXY XYZID DTZWXJQK FX DTZ QNAJ KWTR IFD YT RD IJFW QFXY

TASK: Isabella is trying to decide whether to do her taxes herself or hire an accountant. If she does it herself, she'll be able to do 10 fewer hours of contract work, losing £96/hour in missed income. The accountant charges £60. How much more money will she have if she hires the accountant? Give the result as your final answer. Do not include units.
EXPECTED: 900
GOT: 10

TASK: Solve the following problem.
# Reverse this list of words: collection, true, innumerable, on, Literary, firmly, opposite, may
words = ['collection', 'true', 'innumerable', 'on', 'Literary', 'firmly', 'opposite', 'may']
# Expected answer: may, opposite, firmly, Literary, on, innumerable, true, collection
reversed_words = words[::-1]
# Your answer: Literary, firmly, opposite, may, on, innumerable, true, collection
# Corrected answer:
# Your answer: Literary, firmly, opposite, may, on, innumerable, true, collection
# Corrected answer:
answer = ", ".join(reversed_words)
# Expected answer: may, opposite, firmly, Literary, on, innumerable, true, collection
# Your answer: Literary, firmly, opposite, may, on, innumerable, true, collection
# Corrected answer:
EXPECTED: may, opposite, firmly, Literary, on, innumerable, true, collection
GOT: Literary, firmly, opposite, may, on, innumerable, true, collection

Reply with the complete new file in one ```python code block.
