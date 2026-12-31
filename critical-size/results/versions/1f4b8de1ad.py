
"""Version 2. Improved solve() with robust code extraction, multiple strategies, and better fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Extract a python code block from a small-model reply, or return the raw text."""
    if not reply:
        return ""
    for marker in ("```python", "```py", "```"):
        if marker in reply:
            try:
                after = reply.split(marker, 1)[1]
                code = after.split("```", 1)[0]
                if code.strip():
                    return code.strip()
            except Exception:
                pass
    return reply.strip()


def run_code(env, code):
    """Run code, return stdout stripped or None."""
    try:
        res = env.python(code)
    except Exception:
        return None
    if not isinstance(res, dict):
        return None
    if res.get("stderr"):
        return None
    out = res.get("stdout") or ""
    out = out.strip()
    return out if out else None


def solve(task, env):
    # Strategy 1: ask small model to write a full program that prints the answer.
    prompt1 = (
        "You are an expert problem solver. Write a complete, runnable Python 3 program "
        "(standard library only) that solves the task below and prints ONLY the final "
        "answer string to stdout, with no extra text, labels, or punctuation beyond what "
        "the task asks for.\n\n"
        "Task:\n" + task + "\n\n"
        "Return only the Python code in a ```python code block."
    )
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    ans = run_code(env, code1)
    if ans:
        return ans

    # Strategy 2: retry with a more explicit, minimal-code instruction.
    prompt2 = (
        "Write minimal Python 3 code (no explanation, no markdown) that computes and "
        "prints the exact final answer for this task. Standard library only.\n\n"
        "Task:\n" + task
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    if code2 and code2 != code1:
        ans = run_code(env, code2)
        if ans:
            return ans

    # Strategy 3: direct answer from small model, then clean it.
    prompt3 = (
        "Solve the task and reply with ONLY the final answer, nothing else.\n\n"
        "Task:\n" + task
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
    if reply3:
        text = reply3.strip()
        # Strip common wrappers like "Answer:" or surrounding quotes/backticks.
        for prefix in ("Answer:", "answer:", "Final answer:", "Final Answer:"):
            if text.startswith(prefix):
                text = text[len(prefix):].strip()
        if text.startswith("`") and text.endswith("`"):
            text = text.strip("`").strip()
        if text.startswith('"') and text.endswith('"') and len(text) >= 2:
            text = text[1:-1]
        if text:
            return text

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: The small model is weak at mental arithmetic, spelling, and "
        "cipher decoding, but decent at writing short Python programs. Prefer having it "
        "write and run Python via env.python for arithmetic, base conversion, string "
        "reversal, Caesar ciphers, and logic puzzles. Extract code robustly from markdown "
        "fences. Use up to 3 env.small calls with distinct strategies (code-gen, minimal "
        "code-gen, direct answer) and fall back gracefully. Clean the final answer "
        "(strip whitespace, labels, quotes). Keep total env.python runs within budget.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
