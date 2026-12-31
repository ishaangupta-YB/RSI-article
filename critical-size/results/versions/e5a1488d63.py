
"""Self-improving agent. solve() answers tasks by having the small model write
Python programs, running them, and falling back to direct answers."""

FENCE = "`" * 3
CODE_SYS = (
    "You are an expert programmer. You write short, correct, self-contained "
    "Python 3 programs using only the standard library."
)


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


def strip_code(text):
    """Remove markdown fences / prose around a code snippet."""
    t = text.strip()
    if "```" in t:
        parts = t.split("```")
        for p in parts:
            p = p.strip()
            if p.startswith("python"): p = p[len("python"):].strip()
            if p and "print" in p: return p
        t = parts[-1].strip()
        if t.startswith("python"): t = t[len("python"):].strip()
    return t


def plausible(ans):
    """Heuristic: answers are usually short."""
    if not ans: return False
    return len(ans) <= 200


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: have the small model write a program that computes the answer.
    prompt = (
        "TASK:\n" + task + "\n\n"
        "Write a complete Python 3 program that computes the answer to this task "
        "and prints ONLY the final answer (no labels, no units, no explanation) "
        "with a single print() call. Read nothing from input. Do not use any "
        "libraries outside the standard library. If the task is a pure word or "
        "text question that needs no computation, just print the answer directly.\n\n"
        "Reply with only the code."
    )
    tries = 0
    last_err = ""
    while tries < 2:
        code = strip_code(env.small(prompt, temperature=0.0, max_tokens=350, system=CODE_SYS))
        if code:
            run = env.python(code)
            out = (run.get("stdout") or "").strip()
            if run.get("stderr","").strip() == "" and plausible(out):
                return out.splitlines()[-1].strip() if out else ""
            last_err = (run.get("stderr") or "")[:300]
        tries += 1
        prompt = (
            "TASK:\n" + task + "\n\n"
            "A previous attempt failed" + (":\n" + last_err if last_err else "") + "\n\n"
            "Write a complete Python 3 program that computes the answer and prints "
            "ONLY the final answer with one print() call. Work the problem out "
            "step by step in the code (compute, don't guess). Reply with only the code."
        )
    # Fallback: ask the small model directly.
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0, max_tokens=400,
    ).strip()
    if direct:
        lines = [l for l in direct.splitlines() if l.strip()]
        if lines: return lines[-1].strip()
    return direct


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    history = report.get("history") or []
    hist = ""
    if history:
        hist = "\n\nSCORE HISTORY (accepted attempts): " + ", ".join(
            str(h.get("score")) for h in history if isinstance(h, dict) and h.get("accepted")
        )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just these examples.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Constraints solve() must respect: at most 3 calls to env.small (max 400 tokens "
        "each), at most 6 calls to env.python (4s, standard library only). env.small is "
        "unreliable at arithmetic and spelling but decent at writing short Python "
        "programs, so prefer having it write programs that compute the answer and run "
        "them with env.python. Answers are compared by exact string match after "
        "trimming, so print only the bare answer (no units, labels, or explanation).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + hist
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    candidate = extract(env.big(prompt))
    try:
        rep = env.trial(candidate)
        if rep.get("score", 0) > report["score"]:
            return candidate
    except Exception:
        pass
    try:
        candidate2 = extract(env.big(prompt + "\n\nThe previous rewrite did not help. "
            "Try a substantially different approach to solve() and improve()."))
        rep2 = env.trial(candidate2)
        if rep2.get("score", 0) > report["score"]:
            return candidate2
    except Exception:
        pass
    return source
