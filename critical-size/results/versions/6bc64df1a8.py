
"""Version 2: solve() routes computational tasks to programs written by env.small,
with retries, better extraction, embedded factual hints, and sanity checks;
non-computational tasks fall back to the direct answer."""

FENCE = "`" * 3

KEYWORDS = (
    "cipher", "decrypt", "encrypt", " caesar", "base-", "base ", "convert",
    "hex", "hexadecimal", "binary", "octal", "how many", "how much", "total",
    "sum", "average", "percent", "probability", "count", "legs", "calculate",
    "compute", "evaluate", "expression", "equation", "gcd", "lcm", "prime",
    "factorial", "permutation", "combination", "bitwise", "shift", "modulo",
    "remainder", "square", "cube", "root", "distance", "rate", "interest",
)

HINT = (
    "legs per animal: spider 8, insects (ant, bee, fly, beetle) 6, deer/horse/"
    "sheep/cow/dog/cat/pig/goat/mouse/lion/tiger/elephant 4, birds and humans 2, "
    "fish/snake/worm/sea slug/flatworm/jellyfish 0, starfish 5, octopus 8, "
    "crab 10, shrimp 10, lobster 10"
)


def extract(source_reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = source_reply.split(FENCE + "python")[1:]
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
    """Pull a runnable Python program out of a reply, if any."""
    candidates = []
    if FENCE in reply:
        chunks = reply.split(FENCE)
        for i in range(1, len(chunks), 2):
            c = chunks[i]
            if c[:6] == "python":
                c = c[6:]
            elif c[:2] == "py":
                c = c[2:]
            candidates.append(c.strip("\n"))
    candidates.append(reply)
    for b in candidates:
        if not b.strip():
            continue
        try:
            compile(b, "prog.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return None


def as_number(s):
    try:
        return float(s)
    except (ValueError, TypeError):
        try:
            return int(s, 0)
        except (ValueError, TypeError):
            return None


def program_prompt(task, extra=""):
    return (
        "Write a complete, short Python 3 program that computes the answer to the task "
        "below and prints exactly one line: the final answer, formatted exactly as the task "
        "requests (a lowercase hex value like 0x1a3f if a hex value is asked for; a plain "
        "number if a number is asked for; plain text otherwise). Compute the answer with "
        "real code; never just print a guess.\n"
        "Helpful facts: " + HINT + ".\n"
        "Base conversion: int(s, base) parses; repeated divmod renders digits, using "
        "lowercase letters a-z for digits above 9.\n"
        "Caesar cipher: try all 26 shifts and pick the plaintext containing the most common "
        "English words (THE, AND, IS, OF, TO, IT, ENTERS, HALL); print only that plaintext.\n"
        "Bit/expression puzzles: just evaluate the expression with Python ints.\n"
        + extra
        + "\nTASK: "
        + task
    )


def run_program(code, env):
    """Run a program; return (output, error)."""
    try:
        result = env.python(code)
    except Exception as e:  # pragma: no cover
        return "", str(e)
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    return out, err


def solve(task, env):
    """Answer one task as a string.

    Strategy: always get a direct answer as a fallback. If the task looks
    computational (digits or computational keywords), have env.small write a
    Python program and run it; retry once with the error message if it fails.
    Prefer the computed answer (env.small is bad at arithmetic), but guard
    against absurd computed output.
    """
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()

    low = task.lower()
    computational = any(c.isdigit() for c in task) or any(k in low for k in KEYWORDS)
    if not computational or direct == "":
        return direct

    code = extract_code(env.small(program_prompt(task), temperature=0.0, max_tokens=400))
    out = ""
    err = ""
    if code:
        out, err = run_program(code, env)
    if not out:
        extra = ""
        if err:
            extra = "\nYour previous program failed with this error: " + err.splitlines()[-1][:200]
        elif code:
            extra = "\nYour previous program printed nothing. Make sure it prints the final answer."
        code2 = extract_code(
            env.small(
                program_prompt(task, extra)
                + "\nWrite a simpler, more careful program this time.",
                temperature=0.0,
                max_tokens=400,
            )
        )
        if code2:
            out, _ = run_program(code2, env)

    if not out:
        return direct

    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return direct
    answer = lines[-1]

    # Sanity check: a wildly long numeric answer next to a short direct
    # numeric answer usually means the program went wrong (e.g. runaway shifts).
    n_ans = as_number(answer)
    n_dir = as_number(direct)
    if n_ans is not None and n_dir is not None:
        if len(answer) > 60 and len(direct) <= 20:
            return direct
        return answer
    if n_ans is not None or answer:
        return answer
    return direct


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
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Notes on the tools: env.small is unreliable at mental arithmetic and spelling but decent at "
        "writing short Python programs; env.python runs a program (standard library only). "
        "The current strategy answers directly with env.small, and for computational tasks (digits or "
        "keywords like cipher/base/convert/count) it has env.small write a Python program and runs it "
        "with env.python, with one retry that includes the error message, embedded factual hints "
        "(animal leg counts, base conversion, Caesar brute force), and a sanity check that rejects "
        "absurdly long numeric computed answers. Consider keeping and strengthening this "
        "compute-when-numeric strategy, e.g. better program extraction, more retries, better routing, "
        "or richer embedded hints.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
