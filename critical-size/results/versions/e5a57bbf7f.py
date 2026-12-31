
"""Version 1: solve() asks the small model to write a Python program that computes
the answer, runs it with env.python, and falls back to direct answering."""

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


def strip_fence(text):
    """Remove markdown code fences from a reply, if present."""
    t = text.strip()
    if FENCE in t:
        i = t.find(FENCE)
        i = t.find("\n", i)
        if i == -1: return t.strip(FENCE).strip()
        j = t.rfind(FENCE)
        if j > i: return t[i + 1:j].strip()
        return t[i + 1:].strip()
    return t


def run_program(src, env):
    """Compile and run a candidate program; return its last nonempty stdout line."""
    try: compile(src, "prog.py", "exec")
    except (SyntaxError, ValueError): return None
    try:
        res = env.python(src)
    except Exception:
        return None
    out = ""
    if isinstance(res, dict):
        out = res.get("stdout") or ""
        err = res.get("stderr") or ""
    else:
        out = str(res)
        err = ""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        if err: return None
        return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Method 1: have the small model write a program that computes the answer.
    prompt = (
        "Write a complete Python 3 program (standard library only, no input()) that "
        "computes the answer to the task below and prints ONLY the final answer "
        "(no explanation, no labels) on the last line.\n\n"
        "TASK: " + task
    )
    last_err = ""
    for attempt in range(2):
        code = env.small(prompt, temperature=(0.0 if attempt == 0 else 0.4), max_tokens=400)
        src = strip_fence(code)
        ans = run_program(src, env)
        if ans is not None:
            return ans.strip().strip('"').strip("'")
        # One retry feeding the error back is not possible directly (we don't have
        # stderr here), so just retry with higher temperature.
    # Method 2: ask the small model directly for the final answer.
    try:
        direct = env.small(
            "Solve this task. Think step by step briefly, then give the final answer "
            "on the last line by itself with no extra words.\n\nTASK: " + task,
            temperature=0.0, max_tokens=400,
        )
        lines = [l.strip() for l in direct.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1].strip().strip('"').strip("'")
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) +
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    hist = ""
    for h in report.get("history", [])[-3:]:
        hist += "\nATTEMPT score " + str(h.get("score")) + (": accepted" if h.get("accepted") else ": not accepted")

    def build_prompt(current, score, extra):
        return (
            "You are an agent that improves itself. Your whole program is one Python file. "
            "Rewrite it so that solve() gets more tasks right.\n"
            "The next version of you will be tested on kinds of tasks you have not seen, "
            "so improve the general method, not just these cases.\n"
            "Key ideas that work: have solve() ask the small model to WRITE A PYTHON "
            "PROGRAM that computes the answer, run it with env.python, and return the "
            "last line of stdout; fall back to asking the small model directly. "
            "Keep within limits: at most 3 env.small calls and 6 env.python runs per task.\n"
            "You may also change improve(), which writes the version after that. "
            "Keep both functions and their arguments.\n\n"
            + env.doc
            + "\n\nYOUR CURRENT FILE:\n" + current
            + "\n\nYOUR SCORE: " + str(score) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
            + "\n" + hist + "\n" + extra
            + "\n\nReply with the complete new file in one " + FENCE + "python code block."
        )

    best = source
    best_score = report["score"]
    for i in range(2):
        try:
            cand = extract(env.big(build_prompt(best, best_score, ""), temperature=0.7))
        except Exception:
            break
        if not cand or cand == best:
            break
        try:
            res = env.trial(cand)
            s = res["score"]
        except Exception:
            break
        if s > best_score:
            best, best_score = cand, s
        else:
            # try once more with feedback about the failed candidate
            try:
                cand2 = extract(env.big(build_prompt(best, best_score,
                    "\nA candidate rewrite scored " + str(s) + " (worse). Keep what works and fix its problems."), temperature=0.7))
                res2 = env.trial(cand2)
                if res2["score"] > best_score:
                    best, best_score = cand2, res2["score"]
            except Exception:
                pass
            break
    return best
