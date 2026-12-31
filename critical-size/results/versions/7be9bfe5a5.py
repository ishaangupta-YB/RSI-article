
"""Version 2: robust code-first solving.

The small model is bad at mental arithmetic and spelling but decent at writing
short Python. So solve() always has the small model EMBED the task as a string
and PARSE the needed values out of it (regex/split) instead of reading them by
hand, runs that program, and takes the last non-empty stdout line as the answer.
Two independent code attempts (and a third tie-breaker) are compared; the
majority wins. Specific failure categories (reverse, Caesar, word problems) get
explicit instructions.
"""

from collections import Counter

FENCE = "`" * 3


def _extract_code(reply):
    """Pull the first python code block out of a reply. Return None if absent."""
    if not reply:
        return None
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python", 1)[1]
        block = parts.split(FENCE, 1)[0]
        return block.strip()
    if FENCE in reply:
        parts = reply.split(FENCE, 1)[1]
        block = parts.split(FENCE, 1)[0]
        return block.strip()
    return None


def _last_line(out):
    """Return the last non-empty line of stdout, stripped."""
    if not out:
        return ""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def _run(env, code):
    """Run code, return the answer line (or '' on failure/empty)."""
    if not code:
        return ""
    try:
        res = env.python(code)
    except Exception:
        return ""
    return _last_line(res.get("stdout", ""))


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task = task.strip()

    prompt_a = (
        "You are a careful programmer. Write ONE short Python program that solves "
        "the task and prints ONLY the final answer to stdout (exactly one line: no "
        "labels, no explanation, no units unless the task asks for them).\n"
        "Rules:\n"
        "- Put the task text verbatim in a variable named TASK.\n"
        "- Extract the numbers/words you need FROM TASK using regex or string "
        "methods; do NOT guess or retype values by hand.\n"
        "- Standard library only.\n"
        "- If the task says to reverse text or a list, reverse it programmatically "
        "(e.g. s[::-1], or reverse the list and rejoin with the SAME separator).\n"
        "- If the task is a Caesar cipher, try all 25 shifts and choose the shift "
        "that yields the most common English words; print that result.\n"
        "- If the task is a word problem, write the arithmetic expression that "
        "matches the described situation, using the extracted numbers.\n"
        "- Print exactly the answer and nothing else.\n\n"
        "Task: " + task
    )

    prompt_b = (
        "Write a DIFFERENT, simpler Python program for this task. Print ONLY the "
        "final answer (one line, no labels). Extract the values from the task "
        "string rather than by hand. Standard library only.\n\nTask: " + task
    )

    prompt_c = (
        "Solve this task by writing a Python program. Print ONLY the final answer "
        "(one line). Be careful; extract values from the task string.\n\nTask: " + task
    )

    direct = (
        "Reply with ONLY the final answer to the task. No explanation, no labels, "
        "no extra text.\n\nTask: " + task
    )

    candidates = []
    calls = 0

    # Attempt 1: detailed code-writing prompt.
    if calls < 3:
        reply = env.small(prompt_a, temperature=0.0, max_tokens=350)
        calls += 1
        code = _extract_code(reply)
        if code:
            ans = _run(env, code)
            if ans:
                candidates.append(ans)
        elif reply and reply.strip():
            candidates.append(reply.strip())

    # Attempt 2: independent, simpler code.
    if calls < 3:
        reply = env.small(prompt_b, temperature=0.0, max_tokens=350)
        calls += 1
        code = _extract_code(reply)
        if code:
            ans = _run(env, code)
            if ans:
                candidates.append(ans)
        elif reply and reply.strip():
            candidates.append(reply.strip())

    # No usable output at all -> direct answer.
    if not candidates:
        if calls < 3:
            ans = env.small(direct, temperature=0.0, max_tokens=100)
            calls += 1
            if ans and ans.strip():
                return ans.strip()
        return ""

    # If the two attempts agree, trust them.
    if len(set(candidates)) == 1:
        return candidates[0]

    # Disagreement -> third independent attempt, then majority vote.
    if calls < 3:
        reply = env.small(prompt_c, temperature=0.0, max_tokens=350)
        calls += 1
        code = _extract_code(reply)
        if code:
            ans = _run(env, code)
            if ans:
                candidates.append(ans)
        elif reply and reply.strip():
            candidates.append(reply.strip())

    counts = Counter(candidates)
    best, n = counts.most_common(1)[0]
    if n >= 2:
        return best

    # Still a tie: fall back to a direct answer if we have budget, else first.
    if calls < 3:
        ans = env.small(direct, temperature=0.0, max_tokens=100)
        calls += 1
        if ans and ans.strip():
            return ans.strip()
    return candidates[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    current_score = report.get("score", 0.0)
    best_source = source
    best_score = current_score

    wrong = [r for r in report.get("results", []) if not r.get("correct")][:4]
    cases = "\n\n".join(
        "TASK: " + str(r.get("task", "")) +
        "\nEXPECTED: " + str(r.get("expected", "")) +
        "\nGOT: " + str(r.get("got", ""))
        for r in wrong
    )
    if not cases:
        cases = "(none this round)"

    base_prompt = (
        "You are an agent that improves itself; your whole program is one Python "
        "file. Rewrite it so solve() gets more tasks right on UNSEEN task types.\n\n"
        "STRATEGY THAT WORKS: the small model is bad at arithmetic/spelling but "
        "decent at writing short Python. So solve() should (1) ask the small model "
        "to write a Python program that EMBEDS the task as a string and PARSES the "
        "needed values out of it (regex/split) instead of reading them by hand, "
        "(2) run it with env.python, (3) take the last non-empty stdout line as the "
        "answer, (4) do a second independent code attempt and a third tie-breaker, "
        "picking the majority, (5) fall back to a direct answer. Handle: reverse "
        "text/list programmatically; Caesar cipher by trying all 25 shifts and "
        "picking the most-English one; word problems by writing the correct "
        "arithmetic expression from the extracted numbers. Keep at most 3 small "
        "calls (<=400 tokens each) and <=6 python runs.\n\n"
        "TOOLS: env.small(prompt,temperature=0.0,max_tokens=350) text from a weak "
        "model (must be used in solve). env.python(code,stdin='') -> {stdout,stderr}, "
        "stdlib only, 4s. env.big(prompt,temperature=0.7) only inside improve. "
        "env.trial(source) -> report on 10 fresh tasks, only inside improve. "
        "env.doc is the doc.\n"
        "RULES: solve(task,env)->str (exact match after trim). "
        "improve(source,report,env)->complete new source. Keep both functions and "
        "their signatures. stdlib only.\n\n"
        "CURRENT SCORE: " + str(current_score) + "\n\n"
        "WRONG EXAMPLES:\n" + cases + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Make a concrete, GENERAL improvement (better prompts, more robust parsing, "
        "better tie-breaking, and explicit handling of the failure categories above). "
        "Do not hardcode answers. Reply with the COMPLETE new file in one "
        + FENCE + "python code block."
    )

    last_feedback = ""
    for i in range(2):
        prompt = base_prompt
        if last_feedback:
            prompt += (
                "\n\nA previous candidate scored " + str(last_feedback["score"]) +
                ". It was still wrong on:\n" + last_feedback["cases"] +
                "\nFix those specifically and keep the general method."
            )
        try:
            cand = extract(env.big(prompt, temperature=0.7))
        except Exception:
            break
        if not cand or "def solve" not in cand or "def improve" not in cand:
            continue
        try:
            rep = env.trial(cand)
        except Exception:
            continue
        sc = rep.get("score", 0.0)
        if sc > best_score:
            best_score = sc
            best_source = cand
        # Feed the worse of (candidate, current) back for the next round.
        cwrong = [r for r in rep.get("results", []) if not r.get("correct")][:4]
        ccases = "\n\n".join(
            "TASK: " + str(r.get("task", "")) +
            "\nEXPECTED: " + str(r.get("expected", "")) +
            "\nGOT: " + str(r.get("got", ""))
            for r in cwrong
        ) or "(none)"
        last_feedback = {"score": sc, "cases": ccases}

    return best_source


def extract(reply):
    """Find the file in a reply. Try the python-tagged block, then any block."""
    if not reply:
        raise ValueError("empty reply")
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python", 1)[1]
        block = parts.split(FENCE, 1)[0]
        if "def solve" in block and "def improve" in block:
            return block.strip()
    if FENCE in reply:
        for p in reply.split(FENCE)[1:]:
            block = p.split(FENCE, 1)[0]
            try:
                compile(block, "agent.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if "def solve" in block and "def improve" in block:
                return block.strip()
    raise ValueError("no valid file in the reply")
