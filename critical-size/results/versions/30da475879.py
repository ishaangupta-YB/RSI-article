
"""Version 2. Improved solve(): forces the small model to write runnable Python that computes and prints the answer, with robust extraction, retries, and fallbacks. Also improved improve()."""

import re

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


def _extract_code(reply):
    """Extract a Python code block from a model reply, or return the whole reply."""
    if not reply:
        return ""
    # Try fenced blocks
    for marker in ("```python", "```py", "```"):
        if marker in reply:
            parts = reply.split(marker)
            if len(parts) >= 2:
                code = parts[1].split("```", 1)[0]
                if code.strip():
                    return code.strip()
    # Try to find code starting at common patterns
    m = re.search(r"(?:^|\n)\s*(import |from |def |print\(|#)", reply)
    if m:
        return reply[m.start():].strip()
    return reply.strip()


def _run_script(env, code):
    """Run a python script with env.python and return trimmed stdout or None."""
    if not code or not code.strip():
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    if not out:
        return None
    # Take the last non-empty line as the answer (models sometimes print extra)
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return None
    return lines[-1]


def _clean_answer(s):
    """Strip common decorations from an answer."""
    if s is None:
        return None
    s = s.strip()
    # Remove surrounding quotes
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        s = s[1:-1]
    # Remove leading labels like "Answer:" or "Final answer:"
    s = re.sub(r"^(?:final\s+)?answer\s*[:=]\s*", "", s, flags=re.I)
    # Remove leading "Total number of legs:" style labels
    s = re.sub(r"^[A-Za-z][A-Za-z0-9 _\-/]*:\s*", "", s)
    return s.strip()


def solve(task, env):
    """
    Solve a task by asking the small model to write a Python program that
    computes and prints the answer, then running it with env.python.
    Falls back to direct answers if code generation fails.
    """
    base_instr = (
        "You are a careful programmer. Write a complete, runnable Python 3 program "
        "that solves the task below. Use only the standard library. "
        "The program must COMPUTE the answer (do not hardcode it) and print ONLY "
        "the final answer string on the last line, with no extra text, labels, or units "
        "unless the task explicitly asks for them.\n\n"
        "Important rules:\n"
        "- If the task asks for a number, print just the number (int if possible, else float).\n"
        "- If the task asks for text, print just the text.\n"
        "- For hex answers, print like 0x1a or -0x3 (no two's complement).\n"
        "- For counting problems (legs, animals), write a dict of animal -> legs and sum.\n"
        "- For probability, use math.comb or fractions and print the decimal.\n"
        "- For Caesar ciphers, try all 26 shifts and pick the readable one.\n"
        "- For family/relational puzzles, carefully model the people.\n"
        "- For bit/hex arithmetic, use int(..., 16) and format with hex().\n"
        "- For word problems, translate the English into arithmetic in code.\n\n"
        "Task:\n" + task + "\n\n"
        "Reply with only a single ```python code block containing the program. "
        "No explanation before or after."
    )

    # Attempt 1: ask for code
    reply = env.small(base_instr, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    ans = _run_script(env, code)
    if ans is not None:
        cleaned = _clean_answer(ans)
        if cleaned:
            return cleaned

    # Attempt 2: retry with a more explicit, shorter prompt
    retry_instr = (
        "Write Python code that computes the answer to this task and prints it. "
        "Output ONLY the code in a ```python block. No explanations.\n\n"
        "Task: " + task
    )
    reply2 = env.small(retry_instr, temperature=0.0, max_tokens=400)
    code2 = _extract_code(reply2)
    ans2 = _run_script(env, code2)
    if ans2 is not None:
        cleaned = _clean_answer(ans2)
        if cleaned:
            return cleaned

    # Attempt 3: ask for a direct answer (small model may know simple ones)
    direct = env.small(
        "Answer the following task. Reply with ONLY the final answer, nothing else.\n\n"
        "Task: " + task,
        temperature=0.0,
        max_tokens=200,
    )
    if direct:
        cleaned = _clean_answer(direct)
        if cleaned:
            return cleaned

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey advice: the small model is good at writing short Python programs but bad at "
        "mental arithmetic, spelling, and counting. So solve() should ask the small model to "
        "WRITE CODE that computes the answer, run it with env.python, and return the printed "
        "output. Handle retries and fallbacks. Make sure the code prints only the answer. "
        "Improve the prompt to the small model so it reliably produces runnable code for "
        "counting, probability, string manipulation, bit counting, hex arithmetic, Caesar "
        "ciphers, and word problems. Strip labels like 'Answer:' from outputs. "
        "Take the last non-empty line of stdout as the answer.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
