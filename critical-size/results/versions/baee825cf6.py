
"""Version 4: multiplier-aware hints, animal-leg facts, explicit Caesar/base snippets,
identity-format passthrough, two-program agreement with tie-break."""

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
    r"^-?0b[01]+$|^-?0o[0-7]+$|^-?\d+\.\d+$|^[A-Za-z ][A-Za-z0-9 ,.'\-]{0,100}$"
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
    "- READ THE TASK TWICE and list every quantity and every multiplier before computing. Phrases like "
    "'for each of N people' mean the whole per-person amount must be multiplied by N. If the task asks "
    "for a total, print the total, not a per-item value. If it asks for a count, print a plain integer "
    "(use int(), never a float like 87.0).\n"
    "- COMMON FACTS you must encode correctly:\n"
    "  * Legs: human/bird/chicken/duck 2; cow/horse/dog/cat/lion/tiger/elephant/pig/sheep/goat/deer 4; "
    "beetle/ant/bee/butterfly/fly/insect 6; spider 8; worm/snake/fish 0.\n"
    "- Print ONLY the final answer on one line: no words, no label, no units, no explanation, no period.\n"
    "- OUTPUT FORMAT: follow exactly what the task requests.\n"
    "  * If the task ALREADY gives the value in the exact form it asks you to reply with (e.g. 'reply with "
    "the final hexadecimal value: 0xdde3'), just print that value EXACTLY as given - do not convert it to "
    "decimal or any other base.\n"
    "  * Fraction/reduced fraction/odds: use fractions.Fraction and print str(fraction), e.g. 31/120.\n"
    "  * Probability/percentage without fraction form requested: compute exactly with fractions.Fraction, "
    "then print format(float(f), '.11f') with trailing zeros stripped (keep at least one digit).\n"
    "  * Base conversion - use EXACTLY this pattern:\n"
    "    def to_base(n, b):\n"
    "        d = '0123456789abcdefghijklmnopqrstuvwxyz'\n"
    "        if n == 0: return '0'\n"
    "        neg = n < 0; n = abs(n); s = ''\n"
    "        while n: s = d[n % b] + s; n //= b\n"
    "        return ('-' if neg else '') + s\n"
    "    value = int(SOURCE_STRING, SOURCE_BASE)   # e.g. int('220000', 3)\n"
    "    print(to_base(value, TARGET_BASE))\n"
    "    Verify by converting back. Never reformat digit strings by hand.\n"
    "  * Hex/octal/binary: print exactly the format requested (with or without 0x as the task shows).\n"
    "  * Caesar/shift ciphers - use EXACTLY this pattern (brute force all 26 shifts, keep case):\n"
    "    def shift(s, k):\n"
    "        r = []\n"
    "        for c in s:\n"
    "            if 'A' <= c <= 'Z': r.append(chr((ord(c)-65+k)%26+65))\n"
    "            elif 'a' <= c <= 'z': r.append(chr((ord(c)-97+k)%26+97))\n"
    "            else: r.append(c)\n"
    "        return ''.join(r)\n"
    "    common = set('the of and a to in that is it was for on with as by at from this be are or an which have has had not but they he she his her'.split())\n"
    "    best = max(range(26), key=lambda k: sum(w in common for w in shift(CIPHERTEXT, k).lower().split()))\n"
    "    print(shift(CIPHERTEXT, best))\n"
    "    Print the decrypted plaintext only, preserving original case and punctuation.\n"
    "- Word/letter counting: count case-insensitively unless the task says otherwise.\n"
    "- String reversal (spell a word backward): print word[::-1] applied to the exact word from the task.\n"
    "- Logic/kinship puzzles: encode the facts explicitly. For 'How is A related to B?' answer with the "
    "ONE WORD for A's relationship to B.\n"
    "- If the answer is text (e.g. a decrypted message), print it verbatim, no quotes, no extra words.\n"
)

CHECK_EXTRA = (
    "\nThis is an INDEPENDENT DOUBLE-CHECK of another program's answer. Derive the answer by a different "
    "route where possible (e.g. recompute totals item by item, solve the equation from the other side), "
    "and re-read the required OUTPUT FORMAT carefully. Same rules as before."
)


def build_prompt(task, extra=""):
    return (
        "Write a complete Python 3 program (standard library only) that computes the answer "
        "to the task below and prints it.\n\n" + HINTS + extra +
        "\nTASK:\n" + task + "\n\n"
        "Reply with a single " + FENCE + "python code block containing the program."
    )


def solve(task, env):
    """Answer one task: two independent programs must agree; a third call breaks ties."""
    prompt = build_prompt(task)
    check_prompt = build_prompt(task, CHECK_EXTRA)
    answers = []
    last_err = ""
    calls = 0
    while calls < 3:
        if not answers:
            if calls == 0:
                p = prompt
            elif calls == 1:
                p = ("Your previous program failed or printed nothing. Error was: " + last_err +
                     "\n\nFix it and re-read the task and output format very carefully.\n\n" + prompt)
            else:
                # Two calls spent, no usable answer: ask the model directly.
                reply = env.small(
                    task + "\n\nReply with ONLY the final answer, nothing else. No explanation, no sentences.",
                    max_tokens=400)
                calls += 1
                ans = clean_answer(reply)
                return ans if ans else ""
        else:
            p = check_prompt
        calls += 1
        reply = env.small(p, max_tokens=400)
        code = extract_code(reply)
        if code is None:
            last_err = "reply contained no runnable code block"
            continue
        out = env.python(code)
        err = (out.get("stderr") or "").strip()
        ans = clean_answer(out.get("stdout") or "")
        if err or not ans:
            last_err = err or "program printed nothing usable"
            continue
        answers.append(ans)
        if len(answers) >= 2:
            if answers[0] == answers[1]:
                return answers[0]
            # Disagreement: spend the last call on a tie-break.
            if calls < 3:
                reply = env.small(
                    "Task:\n" + task + "\n\nTwo independent programs computed different answers:\n"
                    "Candidate 1: " + answers[0] + "\nCandidate 2: " + answers[1] +
                    "\n\nWork out which candidate is correct (check arithmetic and the required output "
                    "format carefully), then reply with ONLY the correct final answer, exactly in the "
                    "format the task requests.", max_tokens=400)
                calls += 1
                t = clean_answer(reply)
                return t if t else answers[0]
            return answers[0]
    return answers[0] if answers else ""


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
        "in the generated program. The current design makes the small model write TWO independent programs "
        "and returns the answer only if they agree (a third call breaks ties); keep or improve that.\n\n"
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
