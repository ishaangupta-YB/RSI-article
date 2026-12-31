
"""Version 2: stronger compute-first routing, local string ops, program retries."""

FENCE = "`" * 3

COMPUTE_KEYWORDS = (
    "hex", "hexadecimal", "binary", "base", "convert", "swap", "minimum",
    "maximum", "sum", "product", "average", "total", "count", "how many",
    "calculate", "compute", "evaluate", "arithmetic", "integer", "modulo",
    "remainder", "prime", "fibonacci", "sort", "permutation", "combination",
    "probability", "gcd", "lcm", "factorial", "percent", "bits", "bitwise",
    "reverse", "backward", "anagram", "palindrome", "distance", "equation",
)
OPERATORS = ("+", "-", "*", "/", "%", "^", ">>", "<<", "==", "=")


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
    if FENCE + "python" in reply:
        for part in reply.split(FENCE + "python")[1:]:
            code = part.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    # Try to salvage a code block even without the python tag.
    if FENCE in reply:
        for part in reply.split(FENCE)[1::2]:
            code = part.strip()
            try:
                compile(code, "prog.py", "exec")
                if "print" in code:
                    return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def local_answer(task):
    """Handle simple string tasks locally, exactly and reliably."""
    import re
    t = task.strip()
    m = re.search(r"[Ss]pell\s+(?:this\s+|the\s+)?word\s+backward.*?:\s*([A-Za-z]+)", t, re.S)
    if m:
        return m.group(1)[::-1]
    m = re.search(r"[Rr]everse\s+(?:the\s+)?(?:word|string)\s*[:\"]?\s*([A-Za-z]+)", t)
    if m and len(m.group(1)) > 2:
        return m.group(1)[::-1]
    return None


def wants_computation(task):
    """Heuristic: does this task look like it should be computed, not guessed?"""
    if any(c.isdigit() for c in task):
        return True
    low = task.lower()
    if any(k in low for k in COMPUTE_KEYWORDS):
        return True
    if any(op in task for op in OPERATORS):
        return True
    return False


def run_program(env, code):
    out = ""
    err = ""
    try:
        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
    except Exception as e:
        err = str(e)
    return out, err


def last_line(out):
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def solve(task, env):
    """Answer one task. Return the answer as a string.

    Strategy:
    1. Trivial string manipulations (word reversal) are done locally.
    2. Otherwise get a direct answer from env.small, but for any task that
       looks computational, have env.small write a Python program and run it;
       the computed answer is preferred over the guessed one. One retry with
       the error message if the program fails.
    """
    local = local_answer(task)
    if local is not None:
        return local

    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()

    if not wants_computation(task) and direct:
        return direct

    prog_prompt = (
        "Write a complete, short Python 3 program (standard library only) that computes "
        "the answer to the task below and prints exactly the final answer on a single "
        "line, with no other output. Compute the answer with code; do not just print a "
        "guess. If the task asks for a hexadecimal answer, print it in the requested "
        "format (e.g. -0xc4 with the 0x prefix). If the task asks for a base conversion, "
        "print the converted digits. Read any data from the task itself.\n\nTASK: " + task
    )
    code = extract_code(env.small(prog_prompt, temperature=0.0, max_tokens=400))
    if code:
        out, err = run_program(env, code)
        if not last_line(out) or err:
            retry = env.small(
                prog_prompt + "\n\nYour previous program was:\n" + code +
                "\nIt failed. stderr:\n" + err[:300] +
                "\nOutput was:\n" + out[:300] +
                "\nFix it. Reply with the complete corrected program in one ```python block.",
                temperature=0.0,
                max_tokens=400,
            )
            code2 = extract_code(retry)
            if code2:
                out2, err2 = run_program(env, code2)
                if last_line(out2) and not err2:
                    return last_line(out2)
        if last_line(out) and not err:
            return last_line(out)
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
        "The current strategy answers directly with env.small, but for computational tasks it "
        "re-derives the answer by having env.small write a Python program and running it with "
        "env.python, with one retry on failure, and does trivial string reversals locally. "
        "Consider keeping and strengthening this compute-first strategy, e.g. better program "
        "extraction, more retries, or smarter routing between direct answers and computed answers.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
