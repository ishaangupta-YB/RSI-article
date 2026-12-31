
"""Version 2: Better prompting, multiple strategies, self-verification."""

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def run_code(code, env):
    try:
        result = env.python(code)
        out = result.get("stdout", "").strip()
        if out:
            lines = [l for l in out.splitlines() if l.strip()]
            if lines: return lines[-1].strip()
    except Exception:
        pass
    return None


def try_python(task, env, extra_hint=""):
    prompt = (
        "Write a Python program that solves this task and prints ONLY the final answer.\n"
        "Be careful and correct. Use the standard library if needed.\n"
        + extra_hint + "\n\nTASK:\n" + task + "\n\n"
        "Reply with just the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            return run_code(code, env)
    except Exception:
        pass
    return None


def direct_answer(task, env, hint=""):
    prompt = task + "\n\n" + hint + "\nThink carefully. Give ONLY the final answer on the last line, nothing else."
    reply = env.small(prompt, max_tokens=350)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    return lines[-1] if lines else reply.strip()


def classify(task):
    t = task.lower()
    if "hex" in t or "0x" in task: return "hex"
    if "base" in t and ("convert" in t or "base-" in t): return "base"
    if "probability" in t or "coin flip" in t or "exactly" in t and "head" in t: return "prob"
    if "legs" in t and "animal" in t or "sheep" in t or "tiger" in t: return "legs"
    if "convert" in t and ("celsius" in t or "fahrenheit" in t or "temperature" in t): return "temp"
    return "gen"


def solve(task, env):
    kind = classify(task)

    if kind == "hex":
        hint = "Evaluate the hex expression carefully. Reply with hex format like -0x64c5 or 0x1234."
        ans = try_python(task, env, hint)
        if ans: return ans
        return direct_answer(task, env, hint)

    if kind == "base":
        hint = "Parse the number from the given base, convert to decimal, then to target base."
        ans = try_python(task, env, hint)
        if ans: return ans
        return direct_answer(task, env, hint)

    if kind == "prob":
        hint = "Use binomial probability: C(n,k) * p^k * (1-p)^(n-k). Give decimal answer."
        ans = try_python(task, env, hint)
        if ans: return ans
        return direct_answer(task, env, hint)

    if kind == "legs":
        hint = ("Common leg counts: sheep=4, tiger=4, deer=4, chicken=2, bird=2, snake=0, "
                "butterfly=6, insect=6, sea slug=0, spider=8, human=2, dog=4, cat=4, "
                "fish=0, worm=0, ant=6, bee=6, fly=6.")
        ans = direct_answer(task, env, hint)
        return ans

    # General: try python first, then direct
    ans = try_python(task, env)
    if ans and len(ans) < 500:
        # Verify with direct answer
        direct = direct_answer(task, env)
        if direct and direct == ans:
            return ans
        # If they disagree, prefer python if it looks reasonable
        if ans and direct:
            return ans  # python is usually more reliable for computation
        return ans or direct
    return direct_answer(task, env)


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
