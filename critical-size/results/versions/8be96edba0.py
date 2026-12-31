
"""Version 2: multi-strategy solve with self-verification and better prompting."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract a python code block from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    parts = reply.split(FENCE)[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    return reply.strip()


def run_code(code, env):
    """Run a snippet that should print the answer. Return stripped stdout or None."""
    try:
        res = env.python(code, "")
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if out:
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return None


def attempt_code(task, env, variant=""):
    """Ask the small model for a program, run it, return answer or None."""
    prompt = (
        "Write a short, complete Python program that computes the answer to the task below "
        "and prints ONLY the final answer exactly as the task requires (respect required "
        "format: hex prefix, comma-separated list, negative sign, etc.). "
        "Use only the standard library. Do the real computation; do not hardcode guesses.\n\n"
        "TASK:\n" + task + "\n\n" + variant +
        "Reply with the program in one ```python code block."
    )
    try:
        reply = env.small(prompt, temperature=0.3, max_tokens=400)
        code = extract_code(reply)
        ans = run_code(code, env)
        if ans and len(ans) <= 300 and "Traceback" not in ans:
            return ans
    except Exception:
        pass
    return None


def attempt_direct(task, env):
    """Ask the small model for a direct answer."""
    prompt = (
        "Answer the following task. Reply with ONLY the final answer, no explanation. "
        "Respect the required format exactly (hex prefix, comma-separated list, negative sign, etc.).\n\n"
        + task
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        reply = reply.strip()
        if reply:
            lines = [l for l in reply.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass
    return None


def attempt_verified(task, env):
    """Ask small model for program AND a second opinion, run both, pick consensus."""
    # First program attempt
    ans1 = attempt_code(task, env)
    # Second program attempt with different hint
    ans2 = attempt_code(task, env, variant="Think carefully about edge cases and the exact output format.\n")
    if ans1 and ans2 and ans1 == ans2:
        return ans1
    if ans1 and ans2 and ans1 != ans2:
        # Tie-break with direct answer
        direct = attempt_direct(task, env)
        if direct == ans1:
            return ans1
        if direct == ans2:
            return ans2
        return ans1  # prefer first program attempt
    if ans1:
        return ans1
    if ans2:
        return ans2
    return attempt_direct(task, env)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: primary code attempt
    ans = attempt_code(task, env)
    if ans:
        return ans

    # Strategy 2: direct answer
    ans = attempt_direct(task, env)
    if ans:
        return ans

    # Strategy 3: second code attempt with different temperature
    ans = attempt_code(task, env, variant="Be very careful with formatting.\n")
    if ans:
        return ans

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code_reply(env.big(prompt))


def extract_code_reply(reply):
    """Extract the full file from a reply, preferring a block containing both functions."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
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
