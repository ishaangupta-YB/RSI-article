
"""Version 1: self-improving solver. Strategy: detect cheap exact-answer tasks,
use env.python for computational tasks (small model writes the program),
and use step-by-step direct answers as fallback."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try ```python blocks first, then plain ``` blocks."""
    candidates = []
    for tag in (FENCE + "python", FENCE):
        parts = reply.split(tag)[1:]
        if parts:
            candidates = [p.split(FENCE, 1)[0] for p in parts]
            break
    for b in candidates:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return candidates[0].strip() if candidates else ""


def _last_line(text):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _parse_answer(text):
    """Pull the final answer out of a model reply."""
    if not text:
        return None
    m = re.findall(r"ANSWER\s*[:\-]\s*(.+)", text, re.I)
    if m:
        ans = m[-1].strip()
    else:
        ans = _last_line(text)
    ans = ans.strip().strip('`"').strip()
    return ans or None


def _extract_code(reply):
    for tag in (FENCE + "python", FENCE):
        parts = reply.split(tag)[1:]
        if parts:
            blocks = [p.split(FENCE, 1)[0] for p in parts]
            return max(blocks, key=len)
    return reply.strip()


def _run_program(task, env):
    """Ask the small model to write a program that computes the answer; run it."""
    prompt = (
        "Write a complete Python 3 program (standard library only, no input(), no files) "
        "that computes the answer to the task below and prints exactly the final answer "
        "on the last line of its output and nothing else. If the answer is a number, "
        "print it as a plain decimal number, not a fraction.\n\nTASK: " + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    if not code.strip():
        return None
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    ans = _last_line(out).strip().strip('`"').strip()
    return ans or None


def _direct(task, env):
    """Ask the small model to reason briefly and give a final answer."""
    reply = env.small(
        task + "\n\nThink step by step briefly, then give the final answer on its own "
        "last line in exactly this form:\nANSWER: <final answer>\n"
        "The final answer must be just the answer itself (a number, word, or short phrase), "
        "with no extra words.",
        temperature=0.0, max_tokens=400,
        system="You are a careful reasoner. Check your arithmetic and logic before answering. "
               "Follow the required output format exactly.",
    )
    return _parse_answer(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.strip()
    low = t.lower()

    # 1) Cheap exact tasks handled without any model call.
    m = re.search(r"spell\b[^:\n]*backward[^:\n]*:\s*([A-Za-z]+)\s*$", t, re.I)
    if m:
        return m.group(1)[::-1]

    expr = re.sub(r"^(what is|calculate|compute|evaluate)\s*", "", low, flags=re.I).rstrip("?").strip()
    if expr and re.fullmatch(r"[\d\.\+\-\*/\^\(\) ]+", expr):
        r = env.python("print(" + expr.replace("^", "**") + ")")
        out = (r.get("stdout") or "").strip()
        if out:
            return out

    # 2) Choose order: program-first for computational tasks, direct-first otherwise.
    computational = any(k in low for k in (
        "probability", "minimum", "maximum", "how many ways", "number of ways",
        "swap", "modulo", "remainder", "sum of", "count of", "how many integers",
        "largest", "smallest", "greatest", "binary", "digit", "prime", "factorial",
        "permutation", "combination", "average", "median", "total",
    ))
    attempts = [_run_program, _direct] if computational else [_direct, _run_program]

    for f in attempts:
        try:
            ans = f(t, env)
        except Exception:
            ans = None
        if ans:
            return str(ans)

    # 3) Last resort: plain direct query.
    try:
        ans = _parse_answer(env.small(t + "\n\nReply with only the final answer."))
    except Exception:
        ans = None
    return str(ans) if ans else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve "
        "the general method. Keep the parts of the current file that already work, and add new "
        "handling for the failure cases below. Constraints for solve(): at most 3 calls to "
        "env.small (max 400 tokens each) and at most 6 calls to env.python per task.\n"
        "You may also change improve(), which writes the version after that. Keep both functions "
        "and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
