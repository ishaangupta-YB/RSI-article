
"""Version 2: stronger compute-when-numeric strategy.

Routing: if the task (or the direct answer) contains any digits, we treat the
task as computational and re-derive the answer with a Python program written
by env.small and run by env.python. The program path includes better code
extraction, one automatic retry that feeds back the error message, output
normalization (int/float cleanup, quote stripping), and a tie-break rule that
trusts the computed answer over the direct one for numeric tasks.
"""

FENCE = "`" * 3


def extract(source_reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = source_reply.split(FENCE + "python")[1:]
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


def extract_code(reply):
    """Pull a runnable Python program out of a reply, if any."""
    candidates = []
    # fenced blocks, both ```python and plain ```
    for marker in (FENCE + "python", FENCE):
        if marker in reply:
            for part in reply.split(marker)[1:]:
                code = part.split(FENCE, 1)[0]
                candidates.append(code)
    # whole reply as code
    candidates.append(reply)
    for code in candidates:
        code = code.strip()
        # drop a stray language tag line like "python"
        if code.lower().startswith("python"):
            code = code[6:].lstrip()
        if not code:
            continue
        try:
            compile(code, "prog.py", "exec")
            return code
        except (SyntaxError, ValueError):
            continue
    return None


def _normalize(out):
    """Clean a computed answer line for comparison."""
    ans = out.strip().strip("`").strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    ans = ans.strip()
    if ans.endswith("."):
        ans = ans[:-1]
    # 212.0 -> 212
    try:
        f = float(ans)
        if f == int(f) and "." in ans and "e" not in ans.lower():
            ans = str(int(f))
    except (ValueError, OverflowError):
        pass
    return ans


def _needs_compute(task, direct):
    """Decide whether to re-derive the answer with a program."""
    if not direct:
        return True
    if any(c.isdigit() for c in task):
        return True
    if any(c.isdigit() for c in direct):
        return True
    return False


def solve(task, env):
    """Answer one task as a string.

    1) Get a direct answer from env.small.
    2) If the task looks computational (digits anywhere), have env.small write
       a Python program that computes the answer, run it with env.python.
    3) If the program fails or prints nothing, retry once with the error fed
       back (uses the last of our 3 small-model calls).
    4) For numeric tasks prefer the computed answer; otherwise the direct one.
    """
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()

    if not _needs_compute(task, direct):
        return direct

    program_prompt = (
        "Write a complete, short Python 3 program that computes the answer to the task "
        "below and prints exactly the final answer on a single line, with no other output. "
        "Compute the answer with code; do not just print a guess. Read the task very "
        "carefully: extract every number, list and rule mentioned, encode them correctly "
        "as literals, and implement exactly what is asked.\n\nTASK: " + task
    )
    code = extract_code(
        env.small(program_prompt, temperature=0.0, max_tokens=400)
    )

    out = ""
    for attempt in range(2):
        if code is None:
            break
        result = env.python(code)
        stdout = (result.get("stdout") or "").strip()
        stderr = (result.get("stderr") or "").strip()
        lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
        if lines:
            out = lines[-1]
            break
        # failed: one retry with the error message fed back
        err = stderr.splitlines()[-1] if stderr else "program printed nothing"
        code = extract_code(
            env.small(
                program_prompt
                + "\n\nYour previous program failed with: "
                + err
                + "\nFix it and write the full corrected program.",
                temperature=0.0,
                max_tokens=400,
            )
        )

    computed = _normalize(out) if out else ""

    if computed:
        if _normalize(direct) == computed:
            return computed
        # Numeric task: trust the computed derivation over the guessed answer.
        if any(c.isdigit() for c in task):
            return computed
        # Task without digits but computed anyway: fall back to direct.
        return direct if direct else computed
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
        "The current strategy: answer directly with env.small, and whenever the task or the answer "
        "contains digits, re-derive the answer by having env.small write a Python program and running "
        "it with env.python, with one error-feeding retry, output normalization, and computed-answer "
        "priority on numeric tasks. Keep and strengthen this: better program prompts, better "
        "extraction of code from replies, retries, smarter routing between direct and computed "
        "answers, and normalization of the final answer.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
