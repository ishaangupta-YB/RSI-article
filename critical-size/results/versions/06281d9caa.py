
"""Version 4: solve() writes and runs Python programs (with a repair round),
then falls back to asking directly. Prompts now cover: animal-leg facts,
"include every group" word problems, exact fractions for probability answers,
hex/binary formatting, cipher case, and list/text transformations.
Answer cleaning strips labels, sentences-around-a-number, and trailing periods."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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


def strip_code(text):
    """Pull Python code out of a reply that may be fenced."""
    if FENCE in text:
        for marker in (FENCE + "python", FENCE):
            parts = text.split(marker)
            if len(parts) > 1:
                body = parts[1].rsplit(FENCE, 1)[0]
                return body.strip()
    return text.strip()


PROGRAM_PROMPT = (
    "You are a careful programmer. Write a complete Python 3 program (standard library "
    "only, no input(), no network) that computes the final answer to the task below.\n"
    "Rules for the program:\n"
    "- Do ALL reasoning and computation in code, never in your head. Read the task very "
    "carefully and encode exactly what it asks. Before coding, identify EVERY quantity, "
    "group, or term in the task — the answer usually includes ALL of them (e.g. if "
    "several activity groups are listed, the total counts every group).\n"
    "- Copy every string, name, and number from the task EXACTLY, character for "
    "character — never retype them from memory or 'correct' their spelling or case.\n"
    "- Use well-known facts when the task relies on them (e.g. legs: insect/firefly/"
    "wasp/ant/bee/spider-relative counts — insects have 6 legs, spiders 8, cows/horses/"
    "dogs/cats 4, chickens/birds 2; humans have 2 legs and 10 fingers). Encode these "
    "facts as constants in the code.\n"
    "- Arithmetic: use Python ints. If the task uses hex (0x...) or binary numbers, "
    "compute with ints and print the result in the SAME base with the SAME prefix "
    "(e.g. hex(x) gives 0x...; for negatives print -0x...). Mind units and time "
    "conversions (per day vs per week: multiply by 7; per hour vs per day: multiply "
    "by 24; cents vs dollars: divide by 100).\n"
    "- Probability/odds: compute exactly. If the task asks for a fraction, print a "
    "reduced fraction using fractions.Fraction (format as 'a/b'); if it asks for a "
    "decimal, print the decimal with the requested precision. Count combinations with "
    "math.comb (e.g. at least k heads in n flips = sum(math.comb(n,i) for i in "
    "range(k, n+1)) / 2**n). For dice sums, enumerate all outcomes with loops.\n"
    "- Ciphers (Caesar, Atbash, etc.): decode in code. For Caesar, try all 26 shifts "
    "and pick the one whose output contains the most common English words; keep the "
    "original letter case and punctuation.\n"
    "- Text/list transformations (reverse, sort, extract): transform exactly as asked; "
    "only change what the task says to change (e.g. reversing a list reverses the "
    "ORDER of items, it does not alter the words). Match the requested separator and "
    "spacing exactly (e.g. ', ' with a space after the comma).\n"
    "- Logic puzzles (friends, ages, positions): model the relationships in code and "
    "derive the answer; do not guess.\n"
    "- Print EXACTLY ONE line: the final answer as a bare value — a number, fraction, "
    "word, or list — formatted exactly as the task requests (keep 0x prefixes, commas, "
    "spacing, capitalization, units exactly as asked). NEVER print a sentence like "
    "'John has 4 female friends.' or 'The answer is 5.' — print just 4 or 5. No labels, "
    "no explanation, nothing else.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with the program in one {f}python code block."
)

FIX_PROMPT = (
    "The following Python program was meant to compute the answer to a task but did not "
    "work correctly. Fix or rewrite it.\n\n"
    "TASK:\n{task}\n\n"
    "PROGRAM:\n{f}python\n{code}\n{f}\n\n"
    "WHAT WENT WRONG:\n{err}\n\n"
    "Write a corrected complete program that prints EXACTLY ONE line: the final answer "
    "as a bare value (number, fraction, word, or list — never a sentence, no labels), "
    "formatted exactly as the task requests. Double-check that every quantity and group "
    "from the task is included and that strings/numbers are copied exactly. "
    "Reply in one {f}python code block."
)

DIRECT_PROMPT = (
    "{task}\n\nAnswer the task above. Reply with ONLY the final answer as a bare value "
    "(a number, fraction, word, or list) — never a sentence, no explanation, no "
    "restating of the question, no label like 'Answer:'. Follow any format instructions "
    "in the task (prefixes like 0x, reduced fractions like 3/4, comma-separated lists, "
    "capitalization, units)."
)

LABEL_WORDS = (
    "answer", "result", "output", "appears", "occur", "count", "number",
    "total", "sum", "times", "final", "the", "is", "there",
)

SENTENCE_PREFIXES = (
    "the answer is", "answer is", "answer:", "there are", "there were",
    "in total", "total of", "so the answer is", "final answer",
)


def _strip_labels(ans):
    for label in ("Answer:", "answer:", "Answer is", "answer is", "OUTPUT:",
                  "Result:", "result:", "Final answer:", "Final answer is:",
                  "Final Answer:", "The answer is", "the answer is"):
        if ans.startswith(label):
            ans = ans[len(label):].strip()
    low = ans.lower()
    for pref in SENTENCE_PREFIXES:
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    return ans


def clean_output(out):
    """Extract a clean final answer from program stdout or a direct reply."""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    ans = _strip_labels(ans)
    # Generic: "Number of times 'n' appears: 2" -> "2"
    if ":" in ans and ans.count(":") == 1:
        head, tail = ans.split(":", 1)
        head_l = head.lower()
        if tail.strip() and len(head) < 80 and any(w in head_l for w in LABEL_WORDS):
            ans = tail.strip()
    # Sentence containing exactly one number -> the number ("There are 115 students.")
    if " " in ans:
        import re
        nums = re.findall(r"-?\d[\d,]*\.?\d*", ans)
        if len(nums) == 1 and len(ans) < 90 and not ans.startswith(("0x", "-0x")):
            num = nums[0].replace(",", "")
            if num:
                ans = num
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    ans = ans.strip()
    if ans.endswith(".") and ans[:-1].replace(",", "").replace(".", "").replace("/", "").replace("-", "").isdigit():
        ans = ans[:-1].strip()
    return ans.strip()


def run_code(code, env):
    """Run a candidate program; return (answer, error_description)."""
    run = env.python(code)
    out = (run.get("stdout") or "")
    err = (run.get("stderr") or "").strip()
    ans = clean_output(out)
    if ans and len(ans) <= 300:
        return ans, ""
    if ans:
        return "", "the program printed an implausibly long line (" + str(len(ans)) + " chars) — likely a bug"
    if err:
        tail = "\n".join(err.splitlines()[-3:])
        return "", "stderr:\n" + tail[:400]
    return "", "the program printed nothing"


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: small model writes a program that computes the answer.
    code = None
    err = ""
    try:
        reply = env.small(PROGRAM_PROMPT.format(task=task, f=FENCE), max_tokens=400)
        code = strip_code(reply)
        if code:
            ans, err = run_code(code, env)
            if ans:
                return ans
    except Exception:
        err = "exception while running the program"
    # Attempt 2: one repair round, feeding back the error / empty output.
    if code is not None:
        try:
            reply = env.small(
                FIX_PROMPT.format(task=task, code=code[:1500], f=FENCE,
                                  err=err or "empty output"),
                max_tokens=400,
            )
            code2 = strip_code(reply)
            if code2:
                ans, _ = run_code(code2, env)
                if ans:
                    return ans
        except Exception:
            pass
    # Attempt 3: ask the small model directly for the final answer.
    try:
        reply = env.small(DIRECT_PROMPT.format(task=task), max_tokens=200)
        ans = clean_output(reply.strip())
        if ans:
            return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "Notes on the current design: solve() asks the small model to write a Python "
        "program that computes the answer, runs it with env.python, and if it fails "
        "runs one repair round (feeding back the error), then falls back to asking the "
        "small model directly. It stays within the limits (3 small calls, 6 python runs "
        "per task). Improve prompts, answer extraction/formatting, and handling of "
        "tricky task types (word problems, logic puzzles, ciphers, text extraction, "
        "number-format instructions like 0x prefixes). Common failure modes to guard "
        "against: the small model retyping strings with wrong spelling/case, missing "
        "unit conversions (per day vs per week), wrong base formatting for hex answers, "
        "adding label prefixes or full sentences instead of the bare value, forgetting "
        "to include every group/term in a total, decimal instead of reduced fraction "
        "for probability answers, wrong animal-leg facts, and cipher case changes.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    # Keep the new version only if it does at least as well on fresh practice tasks.
    try:
        trial = env.trial(candidate)
        if trial.get("score", 0) >= report["score"]:
            return candidate
        return source
    except Exception:
        return source
