
"""Version 2: solve() makes the small model write a Python program with strong
guidance (brute-force enumeration, exact fractions, correct real-world facts,
exact output format), runs it, repairs it once using the error message, and
falls back to a direct step-by-step answer. improve() asks the big model for
the next version and validates it before returning it."""

import re

FENCE = "`" * 3
BLOCK_RE = re.compile(re.escape(FENCE) + r"[^\n]*\n(.*?)" + re.escape(FENCE), re.S)


def extract(reply):
    """Return the most plausible complete file from a reply."""
    blocks = [m.group(1) for m in BLOCK_RE.finditer(reply)]
    if not blocks:
        blocks = [reply]
    ranked = [b for b in blocks if "def solve" in b and "def improve" in b] + blocks
    for b in ranked:
        try:
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]


def _blocks(reply):
    return [m.group(1) for m in BLOCK_RE.finditer(reply)]


def _last_line(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _clean(ans):
    ans = ans.strip()
    if len(ans) >= 2 and ans[0] in "\"'" and ans[-1] == ans[0]:
        ans = ans[1:-1]
    ans = ans.strip()
    if ans.endswith("."):
        ans = ans[:-1].rstrip()
    return ans


PROGRAM_PROMPT = (
    "Write a short, self-contained Python 3 program (standard library only) that computes "
    "the answer to the task below and prints exactly the final answer and nothing else, "
    "using print().\n"
    "Guidelines:\n"
    "- Do the real computation in code; never just print a hardcoded guess.\n"
    "- Read the task carefully: watch for 'at least', 'or higher', 'exactly', 'no more than', "
    "rounding, units, and the required output format.\n"
    "- For probability or counting questions, prefer exhaustive enumeration of the outcome "
    "space with itertools.product when it has at most about one million cases; count the "
    "favorable outcomes and divide by the total. Use fractions.Fraction for exact arithmetic.\n"
    "- Print probabilities as a plain decimal (e.g. 0.5) unless the task asks for a fraction; "
    "if the task asks for a fraction, print a fully reduced fraction like 3/7.\n"
    "- For questions that need real-world facts, encode the facts correctly as data: insects "
    "(flies, fireflies, bees, wasps, ants, beetles) have 6 legs; spiders 8; cows, horses, "
    "dogs, cats, pigs 4; humans, chickens, birds 2.\n"
    "- Print only the final answer: no labels, no quotes, no extra text.\n\n"
    "TASK:\n{task}\n\n"
    "You may reason briefly before the code, but give the program in one {fence}python code block."
)

REPAIR_PROMPT = (
    "A Python 3 program was written to compute the answer to a task, but it failed.\n"
    "TASK:\n{task}\n\nPROGRAM:\n{fence}python\n{code}{fence}\n\nPROBLEM:\n{problem}\n\n"
    "Rewrite the program so it runs correctly and prints exactly the final answer, nothing "
    "else. Reply with one {fence}python code block."
)


def _try_run(env, code):
    out = env.python(code)
    text = _last_line(out.get("stdout") or "")
    err = (out.get("stderr") or "").strip()
    return text, err


def _run_program(task, env):
    """Have the small model write a program, run it, repair it once. Return answer or None."""
    reply = env.small(PROGRAM_PROMPT.format(task=task, fence=FENCE))
    blocks = _blocks(reply)
    code = None
    for b in blocks:
        try:
            compile(b, "task.py", "exec")
            code = b
            break
        except (SyntaxError, ValueError):
            continue
    if code is None:
        if not blocks:
            return None
        code = blocks[0]  # let the run/repair path surface the error
    text, err = _try_run(env, code)
    if text:
        return text
    problem = err[-600:] if err else "the program ran but printed nothing"
    try:
        reply2 = env.small(REPAIR_PROMPT.format(task=task, code=code, problem=problem, fence=FENCE))
    except Exception:
        return None
    blocks2 = _blocks(reply2)
    code2 = None
    for b in blocks2:
        try:
            compile(b, "task.py", "exec")
            code2 = b
            break
        except (SyntaxError, ValueError):
            continue
    if code2 is None:
        return None
    text2, _ = _try_run(env, code2)
    return text2 or None


def _direct(task, env):
    """Fallback: ask the small model to reason step by step and state the answer."""
    prompt = (task + "\n\nSolve this step by step, then give the final answer on the last "
              "line in exactly the form the task asks for, prefixed by 'Answer: '.")
    try:
        reply = env.small(prompt).strip()
    except Exception:
        return ""
    if not reply:
        return ""
    m = None
    for m in re.finditer(r"Answer:\s*(.+)", reply):
        pass
    ans = m.group(1) if m else _last_line(reply)
    return _clean(ans)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        text = _run_program(task, env)
    except Exception:
        text = None
    if text:
        return _clean(text)
    try:
        return _direct(task, env) or ""
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right, including on kinds of tasks not "
        "in the examples. You may also change improve(), which writes the version after "
        "that. Keep both functions and their arguments.\n\n"
        "Current strategy (keep and improve it): solve() asks the small model to write a "
        "Python program that computes the answer, runs it with env.python, repairs it once "
        "using the error message, and falls back to a direct step-by-step answer. The small "
        "model is weak at mental arithmetic and spelling but decent at writing short Python "
        "programs, so running code is usually more reliable than answering directly. Respect "
        "the limits: at most 3 small calls and 6 python runs per task, 400 tokens per small "
        "call. Ideas to consider: better prompts, self-consistency (make the program verify "
        "its answer a second way and print the verified answer), adjudicating between the "
        "program's answer and the direct answer, output-format handling.\n"
        "Important: never write three consecutive backticks literally in the file (it must "
        "survive being embedded in a markdown code block); build them from a variable like "
        "FENCE = backtick * 3 instead. Standard library only.\n\n"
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
