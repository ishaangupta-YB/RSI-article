
"""Version 3: format-aware probability output, case-preserving Caesar solving,
explicit base-conversion recipe, relationship-question wording, error-feedback retry."""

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
    "- Compute everything in code, never in your head. Never copy an example value from the prompt; "
    "examples like '(ex., 1/60)' are FORMAT illustrations only.\n"
    "- Print ONLY the final answer on one line: no words, no label, no units, no explanation, no period.\n"
    "- Read carefully WHAT quantity is asked. If the task asks for a total, print the total, not an "
    "intermediate value. If it asks for a count, print a plain integer (use int(), never a float like 87.0).\n"
    "- OUTPUT FORMAT: follow exactly what the task requests.\n"
    "  * If it asks for a fraction / reduced fraction / odds (e.g. 'respond with a reduced fraction'), "
    "use fractions.Fraction and print str(fraction), e.g. 31/120.\n"
    "  * If it asks for a probability/percentage WITHOUT specifying fraction form, print a decimal: "
    "compute exactly with fractions.Fraction, then print format(float(f), '.11f') with trailing zeros "
    "stripped (but keep at least one digit after the point).\n"
    "  * Base conversion: to convert s from base b, use int(s, b). To print n in base k<10 use a "
    "repeated-divide loop; for bases >10 use digits '0123456789abcdefghijklmnopqrstuvwxyz'. "
    "Never reformat by hand; verify by converting back.\n"
    "  * Hex/octal/binary: print exactly the format requested (with or without 0x as the task shows).\n"
    "- Caesar/shift ciphers: brute-force all 26 shifts. Score each decryption by counting common English "
    "words (the, of, and, a, to, in, that, is, it, for) as whole words case-insensitively. Print the best "
    "plaintext PRESERVING THE ORIGINAL CASE exactly (uppercase stays uppercase, punctuation kept).\n"
    "- Word/letter counting: count case-insensitively unless the task says otherwise.\n"
    "- Logic/kinship puzzles: encode the facts explicitly. For 'How is A related to B?' answer with the "
    "ONE WORD for A's relationship to B (e.g. if A is B's spouse, answer 'husband' or 'wife' as fits; "
    "not 'married', not a sentence).\n"
    "- If the answer is text (e.g. a decrypted message), print it verbatim, no quotes, no extra words.\n"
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
    last_err = ""
    for attempt in range(3):
        p = prompt
        if attempt == 1:
            p = ("Your previous program was wrong or failed. Re-read the task very carefully, "
                 "especially the required output format, and be precise.\n\n" + prompt)
        elif attempt == 2:
            p = ("Your previous attempt failed. Fix it. Here is the program's stderr/output problem:\n"
                 + last_err + "\n\n" + prompt)
        reply = env.small(p, max_tokens=400)
        code = extract_code(reply)
        if code is None:
            last_err = "could not parse code"
            continue
        out = env.python(code)
        err = out.get("stderr", "")
        ans = clean_answer(out.get("stdout", ""))
        if ans and not err:
            return ans
        if ans and not err and attempt == 2:
            return ans
        last_err = (err or ("printed: " + out.get("stdout", "")[:200]))[:300]
        if ans and attempt >= 1:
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
