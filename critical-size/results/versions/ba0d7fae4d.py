
"""Version 1: solve() makes the small model write a Python program and runs it,
falling back to direct answering. improve() validates candidates with env.trial."""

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


def extract_code(reply):
    """Pull a runnable snippet out of a model reply (fenced block preferred)."""
    parts = reply.split(FENCE + "python")[1:]
    candidates = [p.split(FENCE, 1)[0] for p in parts]
    candidates.append(reply.strip())
    best = None
    for c in candidates:
        c = c.strip()
        if not c: continue
        try: compile(c, "snippet.py", "exec")
        except (SyntaxError, ValueError): continue
        if "print" in c:
            return c
        if best is None: best = c
    return best


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a program that computes the answer.
    prog_prompt = (
        "Write a complete Python 3 program (standard library only, no input(), "
        "no network) that computes the answer to the following task and prints "
        "EXACTLY the final answer and nothing else (no explanation, no labels, "
        "one short line).\n\nTASK:\n" + task
    )
    code = extract_code(env.small(prog_prompt, max_tokens=400))
    if code:
        try:
            r = env.python(code)
        except Exception:
            r = None
        if r is not None:
            out = (r.get("stdout") or "").strip()
            err = (r.get("stderr") or "").strip()
            if not err and out:
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                if lines:
                    ans = lines[-1].strip().strip('"').strip("'").strip()
                    if 0 < len(ans) <= 100:
                        return ans
    # Strategy 2: ask the small model directly for the answer.
    ans = env.small(task + "\n\nReply with only the final answer, nothing else.").strip()
    if ans:
        return ans.strip('"').strip("'")
    # Strategy 3: one last, tightly-scoped retry.
    ans = env.small(
        "Solve this problem. Reply with ONLY the final answer as a single short line.\n\n" + task,
        max_tokens=100,
    )
    return ans.strip().strip('"').strip("'")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    base_prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method (do not hardcode the example tasks).\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    best_source = source
    best_score = report["score"]
    for attempt in range(2):
        prompt = base_prompt
        if attempt == 1 and best_score > report["score"]:
            break
        if attempt == 1:
            prompt += ("\n\nThe previous attempt scored no better. Make solve() more robust "
                       "for unseen task types: use env.python to compute answers, and keep "
                       "fallbacks when the program fails.")
        try:
            candidate = extract(env.big(prompt))
        except Exception:
            continue
        try:
            trial = env.trial(candidate)
        except Exception:
            continue
        if trial["score"] > best_score:
            best_score = trial["score"]
            best_source = candidate
            break
    return best_source
