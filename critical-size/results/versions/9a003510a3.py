
"""Version 2: solve() asks the small model to write Python code, runs it, and
verifies/retries; falls back to direct answers only when code fails."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Extract the first python code block from a reply, or the whole reply if none."""
    if not reply:
        return ""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body.strip()
    if FENCE in reply:
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            return parts[1].strip()
    return reply.strip()


SOLVE_PROMPT = """You are an expert Python programmer. Write a short, self-contained Python 3 program that solves the task below.

Rules:
- Compute the answer EXACTLY using Python code. Never do mental arithmetic or counting in your head; use len(), sum(), str methods, int(x, base), etc.
- The program must print ONLY the final answer to stdout (no extra text, no labels, no explanations).
- Use only the Python standard library.
- If the answer is a float, print it with repr() so precision is preserved.
- If the answer is a list, print it as a Python literal, e.g. print(lst) -- NOT joined by spaces.
- If the answer is a bool, print True or False.
- If the answer is a string, print it directly (no quotes).
- If the task asks for a specific format (e.g. comma-separated list with a space after the comma), follow it exactly.
- If the task asks to respond only with a word, print just that word.
- Be careful with off-by-one errors and with reading the task literally.
- Do not include any explanation, only the code in one ```python block.

TASK:
{task}
"""


def run_code(code, env):
    if not code or not code.strip():
        return None, ""
    try:
        res = env.python(code)
    except Exception as e:
        return None, str(e)
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    return (out if out else None), err


def solve(task, env):
    """Answer one task by asking the small model to write code and running it."""
    prompt = SOLVE_PROMPT.format(task=task)
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out, err = run_code(code, env)
    if out is not None and out != "":
        return out

    # Retry once: show the previous code + error and ask for a fixed program.
    prompt2 = (
        prompt
        + "\n\nYour previous attempt failed or printed nothing.\n"
        + "Previous code:\n```python\n" + code + "\n```\n"
        + ("Error output:\n" + err + "\n" if err else "")
        + "Write a complete, corrected program that definitely prints the final answer to stdout.\n"
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    out2, err2 = run_code(code2, env)
    if out2 is not None and out2 != "":
        return out2

    # Last resort: ask the small model directly for the answer.
    reply3 = env.small(
        task + "\n\nThink step by step, then reply with ONLY the final answer.",
        temperature=0.0,
        max_tokens=400,
    )
    return (reply3 or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey advice: the small model is good at writing short Python programs but bad at mental arithmetic, "
          "spelling, and counting. So solve() should ask the small model to WRITE CODE that computes the answer, "
          "run it with env.python, and return the printed output. Handle retries and fallbacks. "
          "Make sure the code prints only the answer. Improve the prompt to the small model so it reliably produces "
          "runnable code for counting, probability, string manipulation, bit counting, base conversion, etc. "
          "Also make the prompt instruct the model to follow the requested output format exactly "
          "(e.g. comma-separated lists, single words, ordering).\n\n"
          "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
