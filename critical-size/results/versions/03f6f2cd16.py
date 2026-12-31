
"""Version 3: multi-strategy with verification, better prompts, task-type handling."""

FENCE = "`" * 3


def extract_code(reply):
    """Pull a python code block out of a reply, for running."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    return reply.strip()


def _format_hints(task):
    """Detect formatting instructions in the task."""
    hints = []
    t = task.lower()
    if "comma-separated" in t or "comma separated" in t:
        hints.append("The answer must be a comma-separated list of words with a space after each comma.")
    if "one word" in t or "in one word" in t:
        hints.append("The answer must be exactly one word.")
    if "reduced fraction" in t or "fraction" in t:
        hints.append("The answer must be a reduced fraction like 1/60.")
    if "only the" in t or "provide only" in t or "as your final answer" in t or "reply only" in t:
        hints.append("Print ONLY the final answer, no extra text.")
    if "hex" in t:
        hints.append("The answer should be a hexadecimal value like 0x1a3 or a plain hex number.")
    return hints


def _try_run(env, code, stdin=""):
    """Run code and return stripped stdout, or None on failure."""
    try:
        compile(code, "prog.py", "exec")
        res = env.python(code, stdin=stdin)
        out = res.get("stdout", "").strip()
        return out if out else None
    except Exception:
        return None


def _direct_answer(env, task, hints):
    """Ask the model directly for the answer."""
    hint_text = ("\n" + "\n".join(hints)) if hints else ""
    prompt = task.strip() + "\n\nReply with ONLY the final answer, nothing else." + hint_text
    try:
        return env.small(prompt, max_tokens=200).strip()
    except Exception:
        return None


def _program_answer(env, task, hints, extra=""):
    """Ask the model to write a program, then run it."""
    hint_text = ("\n" + "\n".join(hints)) if hints else ""
    prompt = (
        task.strip()
        + "\n\nWrite a short Python 3 program that computes and prints the final answer to stdout. "
        + "Print ONLY the answer, nothing else. Use the standard library only. "
        + "Be careful with the exact output format required by the task."
        + hint_text + extra
        + "\nPut the program in one ```python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        code = extract_code(reply)
        return _try_run(env, code)
    except Exception:
        return None


def _sanity_check(task, answer):
    """Basic sanity checks on an answer."""
    if not answer:
        return False
    t = task.lower()
    # If task asks for a count/number, answer should look numeric
    if "how many" in t or "how much" in t or "count" in t:
        try:
            float(answer.replace(",", ""))
            return True
        except ValueError:
            return False
    return True


def solve(task, env):
    """Answer one task using multiple strategies, pick the best."""
    hints = _format_hints(task)
    candidates = []

    # Strategy 1: program that computes the answer
    prog = _program_answer(env, task, hints)
    if prog:
        lines = [l for l in prog.splitlines() if l.strip()]
        if lines:
            ans = lines[-1].strip()
            if _sanity_check(task, ans):
                # Apply format hints
                if "comma-separated" in task.lower() and "," not in ans and " " in ans:
                    words = ans.split()
                    ans = ", ".join(words)
                return ans

    # Strategy 2: direct answer from model
    direct = _direct_answer(env, task, hints)
    if direct and _sanity_check(task, direct):
        return direct

    # Strategy 3: if program gave something, use it even if sanity check failed
    if prog:
        lines = [l for l in prog.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()

    return direct or prog or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r.get("got", "")) +
        (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code(env.big(prompt))
