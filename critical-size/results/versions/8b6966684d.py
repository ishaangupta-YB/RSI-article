
"""Version 2. solve() now combines a direct small-model answer with an
executed Python script, preferring the script for computational tasks."""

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


def _pull_code(reply):
    """Extract Python code from a small-model reply."""
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0].strip()
    if "```" in reply:
        chunks = reply.split("```")
        for c in chunks:
            c = c.strip()
            if c.startswith("python"): c = c[6:].strip()
            if c and "print" in c: return c
    if "print" in reply:
        return reply.strip()
    return None


MATHY = ("0x", "+", "*", "-", "/", "hex", "cipher", "caesar", "calculate",
         "how many", "total", "sum", "convert", "binary", "decimal", "base",
         "percent", "probability", "average", "count", "legs", "solve")


def solve(task, env):
    """
    Two-pronged approach:
      1. Ask the small model directly for the final answer.
      2. Ask the small model for a Python script, run it with env.python.
    For computational-looking tasks prefer the script's output; otherwise
    prefer the direct answer. Falls back gracefully.
    """
    low = task.lower()
    computational = any(k in low for k in MATHY) and any(c.isdigit() for c in task)

    # --- Direct answer (call 1) ---
    direct = ""
    try:
        direct = env.small(
            task + "\n\nReply with ONLY the final answer, exactly in the format the task "
                   "requests (e.g. include the 0x prefix if a hexadecimal answer is asked for, "
                   "capitalize words if the task does, etc.). No explanation, no extra text.",
            temperature=0.0).strip()
    except Exception:
        pass

    # --- Script route (call 2, maybe 3) ---
    script_ans = None
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a short Python 3 script (standard library only) that computes the answer.\n"
        "Rules:\n"
        "- Hard-code any factual data the task needs (e.g. a dict of animal -> number of legs,\n"
        "  letter positions for ciphers, etc.).\n"
        "- Perform all arithmetic in the script, not in your head.\n"
        "- Print ONLY the final answer, formatted exactly as the task requests\n"
        "  (include a 0x prefix for hex, correct capitalization, no units unless asked).\n"
        "- End with a single print() of the answer."
    )
    for attempt in range(2):
        try:
            reply = env.small(code_prompt, temperature=0.0)
            code = _pull_code(reply)
            if not code:
                break
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            if out and not result.get("stderr"):
                script_ans = out.splitlines()[-1].strip()
                break
        except Exception:
            continue

    # --- Choose the answer ---
    if computational and script_ans is not None:
        return script_ans
    if script_ans is not None and not direct:
        return script_ans
    if direct:
        return direct
    if script_ans is not None:
        return script_ans
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just these examples.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nIdeas to consider: better heuristics for choosing between the direct answer and "
        "the executed script; better prompts for the small model; verifying the script ran "
        "cleanly; matching the exact requested output format (0x prefixes, capitalization); "
        "handling ciphers and word problems. Keep solve() within the tool limits "
        "(max 3 env.small calls, max 6 env.python calls).\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
