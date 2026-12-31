
"""Version 3: always run code, add verification, better prompts."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
    """Pull a python code block out of a reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    return reply.strip()


def _format_hints(task):
    """Detect formatting instructions."""
    hints = []
    t = task.lower()
    if "comma-separated" in t or "comma separated" in t:
        hints.append("Format: comma-separated list with space after each comma.")
    if "reduced fraction" in t or "fraction" in t:
        hints.append("Format: reduced fraction like 1/60.")
    if "as your final answer" in t or "give the result" in t:
        hints.append("Print ONLY the numeric answer, no units or extra text.")
    if "how many times" in t or "count" in t:
        hints.append("Print the count as a number.")
    return hints


def solve(task, env):
    """Answer by running a program written by the small model."""
    hints = _format_hints(task)
    hint_text = ("\n" + "\n".join(hints)) if hints else ""

    # Strategy 1: ask for a program
    prompt = (
        task.strip()
        + "\n\nWrite a short Python 3 program that computes and prints the answer. "
        + "Print ONLY the answer to stdout, nothing else. "
        + "Be careful with exact arithmetic and output format." 
        + hint_text
        + "\nPut the program in one ```python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        code = extract_code(reply)
        compile(code, "prog.py", "exec")
        res = env.python(code, stdin="")
        out = res.get("stdout", "").strip()
        if out:
            lines = [l for l in out.splitlines() if l.strip()]
            if lines:
                ans = lines[-1].strip()
                # Post-process format
                if "comma-separated" in task.lower() and "," not in ans:
                    ans = ", ".join(ans.split())
                return ans
    except Exception:
        pass

    # Strategy 2: ask model to write program differently
    try:
        prompt2 = (
            "Problem: " + task.strip()
            + "\n\nWrite Python code to solve this. Print the final answer only."
            + hint_text
            + "\n```python"
        )
        reply2 = env.small(prompt2, max_tokens=400)
        code2 = extract_code(reply2)
        compile(code2, "prog2.py", "exec")
        res2 = env.python(code2, stdin="")
        out2 = res2.get("stdout", "").strip()
        if out2:
            lines = [l for l in out2.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass

    # Strategy 3: direct answer
    try:
        direct = task.strip() + "\n\nReply with only the final answer." + hint_text
        return env.small(direct, max_tokens=200).strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r.get("got", "")) +
        (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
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
