
"""Version 3: solve() writes and runs Python programs, with verification and multiple strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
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


SOLVE_SYSTEM = (
    "You write short Python 3 programs that compute an exact answer. "
    "The program must print ONLY the final answer to stdout, with no explanation, no units, no quotes. "
    "Use the standard library only. Do not use input(). "
    "If the answer is a float, print it with repr() so it is exact. "
    "If the task asks for a specific format (hex, binary, -1, etc.), print exactly that format. "
    "If the task asks to respond with only a word or phrase, print just that word/phrase in lowercase. "
    "If the task asks to spell a word backward or transform a string, write code that does the string "
    "transformation programmatically (e.g. s[::-1]) instead of typing the answer by hand. "
    "If the task gives a family/relationship puzzle, model the people and relations in a dict, then look up "
    "the relationship programmatically (e.g. husband/wife/son/daughter/parent/child/sibling). "
    "For probability questions, use fractions.Fraction or exact integer counting, then convert to float at the end "
    "(e.g. print(float(Fraction(favorable, total)))). "
    "For hex/bitwise tasks, print with hex(...) so the 0x prefix is included. "
    "Be extremely careful with arithmetic: prefer writing a formula or loop over mental math."
)

DIRECT_SYSTEM = (
    "You are a careful reasoner. Answer the task with ONLY the final answer, "
    "no explanation, no quotes, no extra words. "
    "If the task asks for a single word describing a relationship, give just that word in lowercase. "
    "For probability, give a decimal like 0.6875. Be exact."
)


def _clean(text):
    """Strip code fences / whitespace from a generated program."""
    t = text.strip()
    if FENCE in t:
        seg = t.split(FENCE, 2)
        if len(seg) >= 3:
            body = seg[1]
            if body.startswith("python"):
                body = body[len("python"):]
            t = body.strip()
    return t


def _run_program(code, env, stdin=""):
    code = _clean(code)
    if not code:
        return None
    try:
        out = env.python(code, stdin=stdin)
    except Exception:
        return None
    if not isinstance(out, dict):
        return None
    stdout = (out.get("stdout") or "").strip()
    if out.get("stderr") and not stdout:
        return None
    if not stdout:
        return None
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    return lines[-1] if lines else None


def _normalize(ans):
    """Normalize an answer for comparison / cleanup."""
    if ans is None:
        return None
    a = ans.strip().strip('"').strip("'").strip()
    return a


def _looks_numeric(s):
    if s is None:
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def _looks_hex(s):
    if not s:
        return False
    t = s.strip().lower()
    if t.startswith("-"):
        t = t[1:]
    return t.startswith("0x") and len(t) > 2


def _validate(task, ans):
    """Cheap sanity check on an answer against the task wording."""
    if not ans:
        return False
    tl = task.lower()
    a = ans.strip()
    # Hex tasks: answer should look like 0x...
    if "hex" in tl or "hexadecimal" in tl:
        if not _looks_hex(a):
            return False
    # Probability tasks: answer should be in [0,1]
    if "probability" in tl or "chance" in tl:
        try:
            v = float(a)
            if not (0.0 <= v <= 1.0):
                return False
        except ValueError:
            return False
    # "respond only with the word" -> must be a single word
    if "only with the word" in tl or "respond only with" in tl and "word" in tl:
        if " " in a:
            return False
    return True


def solve(task, env):
    """Answer one task by writing and running a Python program, with fallbacks."""
    candidates = []

    def add(ans):
        if ans is None:
            return
        ans = _normalize(ans)
        if ans:
            candidates.append(ans)

    # Attempt 1: write a program.
    prompt = (
        "Write a Python 3 program that solves this task and prints only the final answer.\n"
        "Think step by step about the logic, then encode it in code. "
        "Do NOT do arithmetic in your head; let Python compute it. "
        "If the task mentions a specific output format (hex, negative, word), make the program print "
        "exactly that format.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400, system=SOLVE_SYSTEM)
    add(_run_program(reply, env))

    # Attempt 2: write a program, with a stronger hint about the previous failure.
    if not candidates or not any(_validate(task, c) for c in candidates):
        hint = (
            "Your previous program did not print a usable answer. "
            "Write a NEW program that definitely prints the final answer with print(). "
            "Keep it very short and simple. Enumerate items explicitly in code and let Python do all arithmetic. "
            "For probability, count favorable outcomes over total outcomes exactly and print float(Fraction(f, t)). "
            "For hex/bitwise tasks, print hex(result) so the 0x prefix appears. "
            "For string transforms (e.g. spell backward), use slicing like s[::-1]. "
            "For relationship puzzles, build a dict of relations and look up the answer.\n\n"
            "TASK:\n" + task
        )
        reply2 = env.small(hint, temperature=0.2, max_tokens=400, system=SOLVE_SYSTEM)
        add(_run_program(reply2, env))

    # Attempt 3: ask the small model directly.
    if not candidates or not any(_validate(task, c) for c in candidates):
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0,
            max_tokens=200,
            system=DIRECT_SYSTEM,
        )
        add(direct)

    if not candidates:
        return ""

    # Prefer a candidate that passes validation.
    for c in candidates:
        if _validate(task, c):
            return c
    # Otherwise prefer numeric (probability/counting tasks).
    for c in candidates:
        if _looks_numeric(c):
            return c
    return candidates[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
