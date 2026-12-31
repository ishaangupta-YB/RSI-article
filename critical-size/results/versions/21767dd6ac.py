
"""Version 2, self-improved. solve() generates Python programs (with brute-force /
cipher hints), then falls back to step-by-step reasoning with strict answer extraction."""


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
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
    elif FENCE in reply:
        part = reply.split(FENCE, 1)[1]
    else:
        return None
    return part.split(FENCE, 1)[0]


def _clean(ans):
    """Normalize a model answer: strip chatter, quotes, trailing punctuation."""
    if not ans:
        return ""
    lines = [l.strip() for l in ans.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    low = ans.lower()
    for pref in ("answer:", "answer is", "the answer is", "final answer:", "result:", "so,"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    ans = ans.strip().strip('"').strip("'").strip()
    while ans.endswith(".") and not ans.endswith("..."):
        ans = ans[:-1].strip()
    return ans


CODE_PROMPT = (
    "Write a short Python program (standard library only) that solves the task below "
    "and prints ONLY the final answer on one line, nothing else. The program must not "
    "read input. Do the actual computation in the program (do not just hardcode a guess).\n"
    "Guidelines:\n"
    "- Arithmetic / word problems: translate carefully into exact arithmetic (use fractions "
    "or integers, watch percentages and order of operations). Print the number without units "
    "unless the task says otherwise.\n"
    "- Encoded text / ciphers: brute-force every shift/key, score each candidate with "
    "English letter frequency or common words, and print the best plaintext.\n"
    "- Puzzles, counting, optimization: brute force with itertools (permutations, "
    "product, combinations) or BFS over states when the space is small; otherwise derive "
    "the formula very carefully and double-check it on the given example if one exists.\n"
    "- Family / relationship questions: build a dict of people -> (parents, spouse) from "
    "the text and compute the relation explicitly.\n"
    "- If the task gives an example with the answer, verify your program reproduces it.\n\n"
    "TASK:\n" + task + "\n\n"
    "Reply with one " + FENCE + "python code block containing the complete program."
)


def _run_code(env, code):
    """Run a candidate program; return its cleaned last output line or None."""
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return _clean("\n".join(lines))


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: small model writes a program that computes the answer.
    try:
        reply = env.small(CODE_PROMPT, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = _extract_code(reply)
    if code:
        try:
            compile(code, "task.py", "exec")
        except Exception:
            code = None
    if code:
        out = _run_code(env, code)
        if out:
            return out

    # Attempt 2: step-by-step reasoning, then a clearly marked final answer.
    try:
        ans = env.small(
            task + "\n\nThink through this step by step, then give your final answer on "
            "the last line in exactly this format:\nANSWER: <final answer only, as briefly "
            "as possible — one word or number if the task allows>",
            temperature=0.0, max_tokens=400)
    except Exception:
        ans = ""
    if ans:
        for line in reversed(ans.strip().splitlines()):
            if "ANSWER" in line.upper():
                ans = line.split(":", 1)[1] if ":" in line else line
                break
        ans = _clean(ans)
        if ans:
            return ans

    # Attempt 3: one more program attempt, simpler prompt.
    try:
        reply = env.small(
            "Solve this task. Reply with a " + FENCE + "python code block whose program "
            "prints the final answer only (no units, no explanation).\nTASK:\n" + task,
            temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            out = _run_code(env, code)
            if out:
                return out
    except Exception:
        pass

    # Last resort: raw direct answer.
    try:
        ans = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)
        ans = _clean(ans)
        if ans:
            return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\nEARLIER ATTEMPT score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Strategies that work: (1) solve() asks the small model to WRITE A PYTHON PROGRAM that computes the answer and runs it with env.python — env.small is unreliable at arithmetic and spelling, env.python is exact; (2) give the code prompt task-type hints (brute force with itertools/BFS for puzzles, all-shifts scoring for ciphers, exact fractions for money/percent problems, explicit family graphs for relationship questions); (3) fall back to step-by-step reasoning with a strict 'ANSWER:' final line; (4) clean answers (strip 'Answer:' prefixes, quotes, trailing periods, take the last line). Keep the small-call budget (max 3 per task) and python-run budget (max 6).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
