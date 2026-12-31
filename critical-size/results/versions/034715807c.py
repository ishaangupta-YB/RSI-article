
"""Version 2: solve() has the small model write a program, runs it, and cleans
the output. Adds task-type hints (fractions, cipher brute-force, bare answers),
a format-fixing pass for verbose output, and a direct-answer fallback."""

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
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if not lines: return ""
    ans = lines[-1]
    ans = ans.strip("`\"' ")
    for prefix in ("Answer:", "answer:", "Final answer:", "final answer:",
                   "ANSWER:", "The answer is ", "the answer is "):
        if ans.startswith(prefix):
            ans = ans[len(prefix):].strip()
    ans = ans.rstrip(".").strip()
    return ans


def is_verbose(ans):
    """Heuristic: does the answer look like a sentence rather than a bare answer?"""
    if not ans: return False
    words = ans.split()
    if len(words) <= 4: return False
    return True


HINTS = (
    "Guidelines for the program:\n"
    "- Compute everything in code; never hard-code a result you did not compute.\n"
    "- Print ONLY the final answer on the last line, with no explanation, no label,\n"
    "  no units, exactly in the format the task requests.\n"
    "- If the task asks for a probability or a ratio, use fractions.Fraction and print\n"
    "  it reduced as 'num/den' (e.g. 3/4) unless the task says otherwise.\n"
    "- If the task asks for a count (letters, words, bits, occurrences), print just the\n"
    "  integer.\n"
    "- If the task is a cipher (Caesar, substitution, ROT), brute-force all 26 shifts\n"
    "  (or the relevant keyspace) in code and print the requested decryption; if the\n"
    "  shift is unknown, print the shift whose plaintext contains the most common\n"
    "  English words.\n"
    "- If the task asks for a base conversion, use Python's bin/int/format or hex().\n"
    "- If the task is a word problem needing a small insight, encode the reasoning as\n"
    "  arithmetic in the program.\n"
    "- If the task needs text processing, embed the text in the program verbatim.\n"
)


def solve(task, env):
    """Answer one task: have the small model write a program, run it, use its output."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the answer\n"
        "to the task below and prints it.\n\n"
        + HINTS +
        "\nTASK:\n" + task +
        "\n\nReply with a single " + FENCE + "python code block containing the program."
    )
    ans = ""
    for attempt in range(2):
        reply = env.small(prompt if attempt == 0 else
                          "Be careful and precise. " + prompt, max_tokens=400)
        code = extract_code(reply)
        if code is not None:
            out = env.python(code)
            ans = clean_answer(out.get("stdout", ""))
            if ans and not is_verbose(ans):
                return ans
            if ans:
                # Output looks like a sentence; ask the model to reduce it to the bare answer.
                fix = env.small(
                    "The following is output that should be a single bare answer to a task.\n"
                    "Reply with ONLY the bare answer itself (a number, word, or short phrase),\n"
                    "nothing else. If it is already bare, repeat it.\n\nOUTPUT: " + ans,
                    max_tokens=100)
                fixed = clean_answer(fix)
                if fixed and not is_verbose(fixed):
                    return fixed
                return ans
    # Fallback: ask the small model directly for the answer.
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else. No explanation.",
        max_tokens=400)
    ans = clean_answer(reply)
    return ans if ans else ""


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
