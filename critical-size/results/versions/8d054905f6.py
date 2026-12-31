
"""Version 2: solve() routes more aggressively to computed answers.

The small model is weak at arithmetic AND at letter-level string manipulation
(spelling words backward, counting letters). So we now generate and run a
Python program whenever the task looks computational: it contains digits, or
matches keywords like "backward", "reverse", "count", "how many", "base",
"convert", etc. The direct answer is kept only as a fallback.
"""

FENCE = "`" * 3

# Words that suggest the task can/should be solved by running code.
COMPUTE_KEYWORDS = (
    "backward", "backwards", "reverse", "count", "how many", "how much",
    "total", "sum", "convert", "base-", "base ", "bases", "calculate",
    "compute", "percent", "average", "legs", "letters", "digits",
    "largest", "smallest", "difference", "product", "divide", "multiply",
    "subtract", "add", "minus", "plus", "sort", "alphabetical", "capital",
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
    if FENCE + "python" in reply:
        for part in reply.split(FENCE + "python")[1:]:
            code = part.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    # Try to grab an indented block after "python" or "```" without fences.
    if "python" in reply.lower():
        after = reply[reply.lower().rfind("python") + 6:]
        try:
            compile(after, "prog.py", "exec")
            return after
        except (SyntaxError, ValueError):
            pass
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def looks_computational(task):
    low = task.lower()
    if any(c.isdigit() for c in task):
        return True
    return any(k in low for k in COMPUTE_KEYWORDS)


def clean_answer(out):
    """Take the most plausible final-answer line from program output."""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1].strip().strip("'\"")
    if ans.endswith("."):
        ans = ans[:-1]
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string.

    Strategy: get a direct answer first (cheap fallback), then if the task
    looks computational, have the small model write a Python program and run
    it; prefer the computed answer. One retry with the error message if the
    program fails.
    """
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()

    if not looks_computational(task):
        return direct

    program = env.small(
        "Write a complete, short Python 3 program that computes the answer to the task "
        "below and prints exactly the final answer on a single line (print() only, no "
        "other output, no input()). Compute the answer with code — do not just print a "
        "guess. Hard-code the specific data from the task (numbers, words, lists) into "
        "the program.\n\nTASK: " + task,
        temperature=0.0,
        max_tokens=400,
    )
    code = extract_code(program)
    if code:
        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        if out:
            ans = clean_answer(out)
            if ans:
                return ans
        # One retry, showing the error to the small model.
        err = (result.get("stderr") or "no output")[:300]
        retry = env.small(
            "The program below failed. Fix it so it prints exactly the final answer on "
            "one line. Reply with only the fixed complete program in a ```python block."
            "\n\nERROR:\n" + err + "\n\nTASK: " + task + "\n\nPROGRAM:\n" + code,
            temperature=0.0,
            max_tokens=400,
        )
        code2 = extract_code(retry)
        if code2:
            result2 = env.python(code2)
            out2 = (result2.get("stdout") or "").strip()
            if out2:
                ans = clean_answer(out2)
                if ans:
                    return ans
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
        "The current strategy answers directly with env.small, but routes tasks that look "
        "computational (digits present, or keywords like 'backward', 'count', 'how many', "
        "'base', 'convert', 'total') to a program written by env.small and run with env.python, "
        "with one retry on failure. Consider strengthening the routing keywords, the program "
        "prompt (e.g. hard-coding task data), the extraction of code/answers, or the retry logic.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
