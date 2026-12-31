
"""Version 2: more robust program generation with explicit format rules,
Caesar brute-force hint, fraction-safe math, and smarter answer extraction."""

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


BARE = (
    r"^-? ?\d{1,3}(,\d{3})+$|^-?\d+$|^-?\d+/\d+$|^-?0x[0-9a-fA-F]+$|"
    r"^-?0b[01]+$|^-?0o[0-7]+$|^-?\d+\.\d+$|^[A-Za-z ]{0,80}$"
)
import re as _re
_BARE_RE = _re.compile(BARE)


def clean_answer(text):
    """Trim a program's stdout down to the bare answer."""
    t = text.strip()
    if not t: return ""
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if not lines: return ""
    # Prefer the last line that is already a bare answer (number, fraction, hex...).
    for line in reversed(lines):
        ans = line.strip("`\"' . ")
        for prefix in ("Answer:", "answer:", "Final answer:", "ANSWER:", "final answer:"):
            if ans.startswith(prefix):
                ans = ans[len(prefix):].strip().strip("`\"' .")
        if _BARE_RE.match(ans):
            return ans.replace(",", "")
    ans = lines[-1].strip("`\"' ")
    for prefix in ("Answer:", "answer:", "Final answer:", "ANSWER:", "final answer:"):
        if ans.startswith(prefix):
            ans = ans[len(prefix):].strip().strip("`\"' .")
    return ans


HINTS = (
    "RULES for the program:\n"
    "- Compute everything in code, never in your head.\n"
    "- Print ONLY the final answer on one line: no words, no label, no explanation, no period.\n"
    "- Exact counts: print a plain integer (e.g. counting occurrences of a letter, popcount/binary 1-bits via bin(x).count('1')).\n"
    "- Probabilities, chances, odds, ratios: use fractions.Fraction and print str(fraction) "
    "so it looks like 707/2704 (reduced). NEVER print a float or decimal for a probability.\n"
    "- Hex/base conversions: print exactly the format requested (with or without 0x as the task shows).\n"
    "- Caesar/shift ciphers: brute-force all 26 shifts, score each decryption by counting common "
    "English words (the, of, and, a, to, in, that, is, it, for) as whole words case-insensitively, "
    "and print the best plaintext.\n"
    "- Word/letter counting: count case-insensitively unless the task says otherwise.\n"
    "- Greedy/combinatorial puzzles (e.g. min swaps to make a string alternating): think through the "
    "formula; for binary alternating strings with unequal counts of 0s and 1s the answer can still be "
    "reachable, only equal-count constraints on positions make it impossible; compute per-position "
    "mismatches, not by guessing.\n"
    "- Logic puzzles: encode the relationships explicitly in code and print just the final number/name.\n"
    "- If the answer is text (e.g. decrypted message), print it verbatim with no quotes or extra words.\n"
)


def solve(task, env):
    """Answer one task: have the small model write a program, run it, use its output."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the answer "
        "to the task below and prints it.\n\n"
        + HINTS +
        "\nTASK:\n" + task + "\n\n"
        "Reply with a single " + FENCE + "python code block containing the program."
    )
    for attempt in range(2):
        p = prompt if attempt == 0 else (
            "Your previous program was wrong or failed. Re-read the task very carefully, "
            "especially the required output format, and be precise.\n\n" + prompt)
        reply = env.small(p, max_tokens=400)
        code = extract_code(reply)
        if code is not None:
            out = env.python(code)
            ans = clean_answer(out.get("stdout", ""))
            if ans:
                return ans
    # Fallback: ask the small model directly for the answer.
    reply = env.small(
        task + "\n\nReply with ONLY the final answer, nothing else. No explanation, no sentences.",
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
