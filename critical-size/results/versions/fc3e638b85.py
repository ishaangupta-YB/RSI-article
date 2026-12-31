
"""Version 2: solve() routes computational tasks to program-writing with retries,
and keeps direct answers for knowledge tasks. improve() unchanged in spirit."""

FENCE = "`" * 3

COMPUTE_KEYWORDS = [
    "how many", "how much", "count", "number of", "probability", "odds",
    "chance", "calculate", "compute", "sum", "average", "total", "difference",
    "percent", "minimum", "maximum", "smallest", "largest", "swap", "sort",
    "reverse", "alternating", "appear", "appears", "letter", "dice", "roll",
    "cost", "price", "distance", "speed", "fraction", "remainder", "divide",
    "multiply", "subtract", "add", "equal", "solve",
]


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
        # split on any fence, with or without a language tag
        chunks = reply.split(FENCE)
        for i, chunk in enumerate(chunks):
            if i % 2 == 1:  # inside a fence
                code = chunk
                # strip a leading language tag like 'python'
                first_line, _, rest = code.partition("\n")
                tag = first_line.strip().lower()
                if tag in ("python", "python3", "py"):
                    code = rest
                candidates.append(code)
    candidates.append(reply)
    for code in candidates:
        code = code.strip()
        if not code:
            continue
        try:
            compile(code, "prog.py", "exec")
            return code
        except (SyntaxError, ValueError):
            continue
    return None


def looks_computational(task):
    if any(c.isdigit() for c in task):
        return True
    t = task.lower()
    return any(k in t for k in COMPUTE_KEYWORDS)


def run_program(env, code):
    try:
        result = env.python(code)
    except Exception:
        return None, "execution failed"
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return (lines[-1] if lines else None), err


PROG_PROMPT = (
    "Write a complete, short Python 3 program that computes the answer to the task "
    "below and prints exactly the final answer on a single line, with no other output. "
    "Compute the answer with code (arithmetic, loops, simulation, counting, search); "
    "do not just print a guess. For probabilities print a reduced fraction like a/b "
    "(use the fractions module). For counting questions, count characters with code. "
    "Print only the answer, nothing else.\n\nTASK: "
)


def solve(task, env):
    """Answer one task. Return the answer as a string.

    Strategy: get a direct answer from the small model, then (for tasks that look
    computational) have the small model write a Python program and run it, with one
    retry that feeds back the error. Trust the computed answer for computational
    tasks; otherwise trust the direct answer.
    """
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()

    if not looks_computational(task):
        return direct

    computed = None
    code = extract_code(
        env.small(PROG_PROMPT + task, temperature=0.0, max_tokens=400)
    )
    if code:
        computed, err = run_program(env, code)
        if computed is None:
            # one retry with error feedback
            code2 = extract_code(
                env.small(
                    PROG_PROMPT + task
                    + "\n\nYour previous program was:\n" + (code or "(none)")
                    + "\nIt failed or printed nothing. Error/output:\n" + (err or "(no output)")
                    + "\n\nWrite a fixed, complete Python 3 program that prints exactly "
                    "the final answer on one line.",
                    temperature=0.0,
                    max_tokens=400,
                )
            )
            if code2:
                computed, _ = run_program(env, code2)

    if computed is not None:
        return computed
    if direct:
        return direct
    return "0"
