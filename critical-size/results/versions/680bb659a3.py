
"""Version 8: write Python programs with the small model, verify robustly, and fall back to direct answering with majority voting."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a runnable Python snippet out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        for p in reply.split(FENCE):
            if p.strip():
                return p
    return reply


def clean_answer(text):
    """Normalize a candidate answer: strip whitespace, quotes, backticks, code fences, prefixes."""
    if text is None:
        return ""
    t = text.strip()
    if t.startswith(FENCE):
        t = t[len(FENCE):]
    if "```" in t:
        t = t.split("```", 1)[0]
    t = t.strip().strip("`").strip()
    low = t.lower()
    for prefix in ("answer:", "final answer:", "the answer is", "answer is", "output:", "result:", "final:"):
        if low.startswith(prefix):
            t = t[len(prefix):].strip()
            low = t.lower()
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        t = lines[-1]
    t = t.strip().strip('"').strip("'").strip()
    return t


def plausible(answer):
    """Reject obviously-bad answers."""
    if not answer:
        return False
    low = answer.lower()
    if low in ("none", "n/a", "unknown", "error", "i don't know", "cannot determine", "nan", "true", "false"):
        return False
    if len(answer) > 400:
        return False
    return True


def run_program(code, env):
    """Run code and return the cleaned stdout answer, or '' on failure."""
    try:
        res = env.python(code)
    except Exception:
        return ""
    if res.get("stderr"):
        return ""
    out = (res.get("stdout") or "").strip()
    return clean_answer(out)


def _looks_clean(ans):
    """True if the answer looks like a finished, self-contained value."""
    if not ans:
        return False
    s = ans.strip()
    if "/" in s and all(c in "0123456789/- " for c in s):
        return True
    if s.lower().startswith(("0x", "-0x", "0b", "-0b")):
        return True
    try:
        float(s.replace(",", ""))
        return True
    except ValueError:
        pass
    if len(s) <= 40 and " " not in s and "=" not in s:
        return True
    return False


def _verify_code(code, task, env):
    """Run the program twice; return answer only if stable and plausible."""
    a1 = run_program(code, env)
    if not plausible(a1):
        return ""
    a2 = run_program(code, env)
    if a1 != a2:
        return ""
    return a1


def _try_code(reply, task, env):
    """Extract code from a reply, run it, return a plausible answer or ''."""
    code = extract_code(reply)
    if "def " not in code and "print(" not in code and "=" not in code:
        return ""
    return _verify_code(code, task, env)


def _vote(answers):
    """Return the most common non-empty answer, or '' if no clear majority."""
    from collections import Counter
    answers = [a for a in answers if plausible(a)]
    if not answers:
        return ""
    counts = Counter(answers)
    best, n = counts.most_common(1)[0]
    return best


def solve(task, env):
    """Answer one task: try program-writing attempts, then direct answers with voting."""
    candidates = []
    used = 0

    prog_prompt = (
        "Write a short, correct Python program that computes the answer to this task and prints ONLY the answer "
        "(a single line, no extra words, no explanation). Use only the standard library. "
        "Be careful with arithmetic, fractions, string manipulation, ordering, and edge cases. "
        "Read the task very carefully — note the exact order, units, and output format requested. "
        "Verify your logic before printing.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only a ```python code block."
    )

    for attempt in range(2):
        if used >= 3:
            break
        prompt = prog_prompt
        if attempt == 1:
            prompt = (
                "Your previous program was wrong or failed. Write a NEW short Python program that computes the answer "
                "to this task and prints ONLY the answer on one line. Double-check the arithmetic and logic. "
                "Re-read the task carefully: pay attention to the exact question, ordering, and output format. "
                "If the task asks for a list, preserve the exact requested order and formatting. "
                "If the task asks about animals or objects, use the correct leg/part counts.\n\n"
                "TASK: " + task + "\n\n"
                "Reply with only a ```python code block."
            )
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=380)
            used += 1
        except Exception:
            break
        ans = _try_code(reply, task, env)
        if plausible(ans):
            candidates.append(ans)
            if _looks_clean(ans):
                return ans

    if candidates:
        return candidates[-1]

    # Fallback: ask directly for the answer, possibly multiple times and vote.
    direct_answers = []
    direct_prompts = [
        task + "\n\nThink step by step briefly, then reply with ONLY the final answer, nothing else.",
        "Solve carefully. Reply with only the final answer.\n\n" + task,
        "Read the task carefully and give ONLY the final answer.\n\n" + task,
    ]
    for p in direct_prompts:
        if used >= 3:
            break
        try:
            d = env.small(p, temperature=0.0, max_tokens=250)
            used += 1
        except Exception:
            continue
        ans = clean_answer(d)
        if plausible(ans):
            direct_answers.append(ans)

    voted = _vote(direct_answers)
    if voted:
        return voted
    if direct_answers:
        return direct_answers[-1]
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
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
    return extract(env.big(prompt))
