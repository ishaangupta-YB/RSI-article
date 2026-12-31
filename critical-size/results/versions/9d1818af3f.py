
"""Version 1: solve() tries to answer tasks by writing and running a Python
program (good for arithmetic, lists, strings, counting), and falls back to
asking the small model directly when that fails."""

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


CODE_PROMPT = """Write a complete Python 3 program that reads nothing from stdin and computes the answer to the task below, then prints ONLY the final answer (nothing else) with print().

Rules:
- The program must do the computation itself, not just print a guess. Do all arithmetic in code.
- If the task involves counting (e.g. animal legs, objects), encode the needed facts (e.g. number of legs per animal) as data in the program.
- If the task asks for a specific format (e.g. comma-separated list, single word), print the answer in exactly that format.
- Print exactly one line: the final answer, nothing else. No labels, no explanation.
- Standard library only.

Task:
"""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a program, run it.
    try:
        code = env.small(CODE_PROMPT + task + "\n\nReply with one ```python code block containing the program.",
                         temperature=0.0, max_tokens=400)
        parts = code.split(FENCE + "python")
        body = None
        if len(parts) > 1:
            body = parts[1].split(FENCE, 1)[0]
        else:
            body = code
        if body.strip():
            out = env.python(body)
            ans = (out.get("stdout") or "").strip()
            if ans and not out.get("stderr"):
                # sanity: answer should be short-ish and not an unevaluated expression
                if len(ans) < 300:
                    return ans
    except Exception:
        pass

    # Strategy 2: ask the small model directly with a focused prompt.
    try:
        ans = env.small(
            "Answer this task. Think briefly, then give ONLY the final answer on the last line, "
            "in exactly the format requested (no explanation, no restating the question).\n\n"
            + task,
            temperature=0.0, max_tokens=350)
        lines = [l.strip() for l in ans.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1]
        return ans.strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r.get("got")) for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        new = extract(env.big(prompt))
        compile(new, "agent.py", "exec")
        if "def solve" in new and "def improve" in new:
            return new
    except Exception:
        pass
    return source
