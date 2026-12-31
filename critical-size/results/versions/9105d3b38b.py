
"""Version 2. Improved solve() with robust code extraction, verification, and fallback strategies."""

import re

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


def _extract_code(reply):
    """Extract Python code from a model reply, handling various formats."""
    if not reply:
        return ""
    # Try markdown code blocks first
    m = re.search(r"```(?:python)?\s*\n(.*?)```", reply, re.DOTALL)
    if m:
        return m.group(1).strip()
    # Try to find code starting with import/def/print
    lines = reply.split("\n")
    start = None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith(("import ", "from ", "def ", "print(", "for ", "while ", "if ")):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:]).strip()
    return reply.strip()


def _clean_answer(s):
    """Clean up an answer string."""
    if s is None:
        return ""
    s = s.strip()
    # Remove common prefixes
    for prefix in ["Answer:", "answer:", "Total:", "total:", "Result:", "result:"]:
        if s.startswith(prefix):
            s = s[len(prefix):].strip()
    return s.strip()


def _run_code(env, code, stdin=""):
    """Run code and return stdout if successful, else None."""
    try:
        compile(code, "<gen>", "exec")
    except SyntaxError:
        return None
    try:
        r = env.python(code, stdin=stdin)
    except Exception:
        return None
    if r.get("stderr"):
        return None
    out = r.get("stdout", "")
    if out is None:
        return None
    return out.strip()


def solve(task, env):
    """Answer one task using code generation, verification, and fallback."""
    # First, try a direct answer from the small model for simple tasks
    # But prefer code-based reasoning for computation-heavy tasks
    code_prompt = (
        "You are an expert Python programmer. Write a complete Python program that solves the task below.\n"
        "Rules:\n"
        "- Use only the Python standard library.\n"
        "- The program must compute the answer and print ONLY the final answer (no labels, no explanation).\n"
        "- Be careful with base conversions, arithmetic, and list operations.\n"
        "- For counting problems, enumerate items explicitly in code.\n\n"
        f"Task: {task}\n\n"
        "Python program:"
    )

    candidates = []
    for attempt in range(2):
        try:
            reply = env.small(code_prompt, temperature=0.0 if attempt == 0 else 0.3)
        except Exception:
            break
        code = _extract_code(reply)
        if not code:
            continue
        out = _run_code(env, code)
        if out:
            candidates.append(out)
            break  # got a working script

    # If we got a candidate, return it cleaned
    if candidates:
        return _clean_answer(candidates[0])

    # Fallback: ask small model directly for the answer
    try:
        direct = env.small(
            f"Solve this task carefully and reply with ONLY the final answer, no explanation.\n\nTask: {task}\n\nAnswer:",
            temperature=0.0,
        )
        return _clean_answer(direct)
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong[:10]
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: Focus on general robustness. The small model often returns code with extra text, wrong arithmetic, or misinterprets tasks. "
        "solve() should: (1) extract code robustly from various formats, (2) validate code by compiling and checking stderr, "
        "(3) retry with different prompts if code fails, (4) clean the output (strip labels like 'Total:'), "
        "(5) fall back to direct answer if code generation fails. "
        "For counting tasks, encourage the model to enumerate items explicitly. For base conversion, encourage using int(x, base) and a custom to_base function. "
        "Keep solve() within 3 small calls and 6 python runs.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
