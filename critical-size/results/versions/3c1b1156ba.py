
"""Version 2: stronger program-writing prompt with task-type hints, stricter
output formatting, and smarter answer cleaning/extraction."""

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
    """Pull a runnable Python snippet out of a model reply."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        candidates = [p.split(FENCE, 1)[0] for p in parts]
        joined = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
        candidates = [joined] + candidates
    else:
        candidates = [reply]
    for c in candidates:
        c = c.strip()
        if not c: continue
        try:
            compile(c, "task.py", "exec")
            return c
        except (SyntaxError, ValueError):
            continue
    return None


def clean_answer(text):
    """Trim a program's stdout down to the bare answer."""
    t = text.strip()
    if not t: return ""
    lines = [l.rstrip() for l in t.splitlines() if l.strip()]
    if not lines: return ""
    ans = lines[-1].strip()
    ans = ans.strip("`\"' ")
    for prefix in ("Answer:", "answer:", "Final answer:", "ANSWER:", "The answer is", "the answer is"):
        if ans.startswith(prefix):
            ans = ans[len(prefix):].strip()
    ans = ans.strip("`\"' .")
    return ans


def looks_sentence(ans):
    return bool(ans) and (" " in ans) and len(ans) > 15


def task_wants_number(task):
    tl = task.lower()
    return any(k in tl for k in ("how many", "count", "how much", "probability",
                                 "number of", "sum", "how often", "times does"))


def solve(task, env):
    """Answer one task: have the small model write a program, run it, use its output."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the answer "
        "to the task below and prints it. Follow these rules strictly:\n"
        "- Do ALL computation in code, never in your head.\n"
        "- The program must print ONLY the final answer: no words, no labels, no units, no "
        "explanation, no trailing period. Just the bare answer value.\n"
        "- Format it exactly as the task requests: plain integer, hex with 0x prefix, binary "
        "string, reduced fraction like 3/4 (use fractions.Fraction), decimal, etc.\n"
        "- If the task involves a Caesar cipher: brute-force all 26 shifts in code and pick the "
        "shift whose decryption scores highest on English letter/word frequency (e, t, a, o, "
        "' the ', ' and '). Print the decrypted text.\n"
        "- If the task asks to count letters/words/occurrences in text, do the count with "
        "str.count or a loop and print just the number.\n"
        "- If it asks for a probability or odds, compute the exact count of favorable outcomes "
        "over all outcomes with itertools/fractions and print the reduced fraction like 707/2704.\n"
        "- If it's a bit/binary question, use bin(n) or bit_count().\n"
        "- If it's a logic puzzle, encode the facts and constraints in code when possible.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single " + FENCE + "python code block containing the program."
    )
    best = ""
    for attempt in range(2):
        p = prompt if attempt == 0 else (
            "IMPORTANT: your previous program printed extra words around the answer or used the "
            "wrong format. The output must be EXACTLY the answer value alone, matching the format "
            "the task demands (bare number, bare fraction, bare text, etc.).\n\n" + prompt)
        reply = env.small(p, max_tokens=400)
        code = extract_code(reply)
        if code is not None:
            out = env.python(code)
            ans = clean_answer(out.get("stdout", ""))
            if ans:
                if not looks_sentence(ans) or not task_wants_number(task):
                    return ans
                best = best or ans
                # try to salvage a bare number from the sentence
                import re
                nums = re.findall(r"-?\d+[\d,]*", ans)
                if nums:
                    return nums[-1].replace(",", "")
    # Fallback: ask the small model directly for the answer.
    reply = env.small(
        task + "\n\nReply with ONLY the final answer, nothing else: no explanation, no units, "
        "just the answer value in the exact format requested.",
        max_tokens=400)
    ans = clean_answer(reply)
    if looks_sentence(ans) and task_wants_number(task):
        import re
        nums = re.findall(r"-?\d+[\d,]*", ans)
        if nums:
            ans = nums[-1].replace(",", "")
    return ans if ans else (best or "")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong)
    base_prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "solve(task, env) must return the answer as a string, exact match after trimming. "
        "It may call env.small (weak LLM, max 3 calls, <=400 tokens each), env.python(code, stdin=\"\") "
        "(stdlib only, 4s, max 6 runs) which returns {\"stdout\":..., \"stderr\":...}. "
        "Prefer having the small model WRITE A PROGRAM and running it with env.python rather than "
        "trusting its mental arithmetic. Handle output-format requests (hex, fractions, base conversion, etc.) "
        "in the generated program.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    best_source, best_score = source, report["score"]
    for i in range(2):
        prompt = base_prompt if i == 0 else (
            base_prompt
            + "\n\nThe previous attempt scored " + str(best_score)
            + ". Make a different, more general improvement."
        )
        try:
            candidate = extract(env.big(prompt))
        except ValueError:
            continue
        try:
            trial = env.trial(candidate)
        except Exception:
            continue
        if trial["score"] > best_score:
            best_source, best_score = candidate, trial["score"]
    return best_source
