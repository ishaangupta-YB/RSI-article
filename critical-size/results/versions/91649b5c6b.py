
"""Version 3: solve() writes and runs Python programs (with a repair round),
then falls back to asking directly. Sharper prompts for arithmetic (incl. hex),
ciphers, list/text transformations; stronger answer cleaning."""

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
    "carefully and encode exactly what it asks.\n"
    "- Copy every string, name, and number from the task EXACTLY, character for "
    "character — never retype them from memory or 'correct' their spelling or case.\n"
    "- Arithmetic: use Python ints. If the task uses hex (0x...) or binary numbers, "
    "compute with ints and print the result in the SAME base with the SAME prefix "
    "(e.g. hex(x) gives 0x...; for negatives print -0x...). Mind units and time "
    "conversions (per day vs per week: multiply by 7 for a week).\n"
    "- Ciphers (Caesar, Atbash, etc.): decode in code. For Caesar, try all 26 shifts "
    "and pick the one whose output contains the most common English words; keep the "
    "original letter case and punctuation.\n"
    "- Text/list transformations (reverse, sort, extract): transform exactly as asked; "
    "only change what the task says to change (e.g. reversing a list reverses the "
    "ORDER of items, it does not alter the words). Match the requested separator and "
    "spacing exactly (e.g. ', ' with a space after the comma).\n"
    "- Print EXACTLY ONE line: the final answer, formatted exactly as the task requests "
    "(keep 0x prefixes, commas, spacing, capitalization, units, etc. exactly as asked). "
    "No labels like 'Answer:', no explanation, nothing else.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with the program in one {f}python code block."
)

FIX_PROMPT = (
    "The following Python program was meant to compute the answer to a task but did not "
    "work correctly. Fix or rewrite it.\n\n"
    "TASK:\n{task}\n\n"
    "PROGRAM:\n{f}python\n{code}\n{f}\n\n"
    "WHAT WENT WRONG:\n{err}\n\n"
    "Write a corrected complete program that prints EXACTLY ONE line: the final answer, "
    "formatted exactly as the task requests (no labels). Copy strings and numbers from "
    "the task exactly. Reply in one {f}python code block."
)

DIRECT_PROMPT = (
    "{task}\n\nAnswer the task above. Reply with ONLY the final answer, nothing else — "
    "no explanation, no restating of the question, no label like 'Answer:'. Follow any "
    "format instructions in the task (prefixes like 0x, comma-separated lists, "
    "capitalization, units)."
)

LABEL_WORDS = (
    "answer", "result", "output", "appears", "occur", "count", "number",
    "total", "sum", "times", "final", "the", "is", "there",
)


def clean_output(out):
    """Extract a clean final answer from program stdout."""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # Drop common label prefixes and wrapping quotes.
    for label in ("Answer:", "answer:", "Answer is", "OUTPUT:", "Result:",
                  "Final answer:", "Final answer is:"):
        if ans.startswith(label):
            ans = ans[len(label):].strip()
    # Generic: "Number of times 'n' appears: 2" -> "2"
    if ":" in ans and ans.count(":") == 1:
        head, tail = ans.split(":", 1)
        head_l = head.lower()
        if tail.strip() and len(head) < 80 and any(w in head_l for w in LABEL_WORDS):
            ans = tail.strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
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
        "adding label prefixes, and cipher case changes.\n\n"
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
