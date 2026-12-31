
"""Version 2. solve() now uses a robust code-generation pipeline: ask the small
model to write a Python program, run it, retry with clearer instructions, and
only fall back to a direct answer as a last resort. improve() passes the doc
and richer strategy guidance."""

FENCE = "`" * 3


def extract_code(reply):
    """Pull Python code out of a reply: fenced block, or heuristics for bare code."""
    if "```" in reply:
        for chunk in reply.split("```"):
            c = chunk.strip()
            if c.lower().startswith("python"):
                c = c[6:].strip()
            if c and ("print" in c or "=" in c):
                try:
                    compile(c, "snippet.py", "exec")
                    return c
                except SyntaxError:
                    continue
    # Try the whole reply as code
    try:
        compile(reply.strip(), "snippet.py", "exec")
        return reply.strip()
    except SyntaxError:
        pass
    # Last resort: last line that contains a print
    lines = [l for l in reply.splitlines() if l.strip()]
    for l in reversed(lines):
        if "print" in l:
            try:
                compile(l.strip(), "snippet.py", "exec")
                return l.strip()
            except SyntaxError:
                continue
    return None


def extract(reply):
    """Find the file in a reply (used by improve)."""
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


CODE_PROMPT = (
    "Task: {task}\n\n"
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to this task and prints exactly the final answer and nothing else.\n"
    "Guidelines:\n"
    "- Do any arithmetic, string manipulation, decoding, or logic in code, never in your head.\n"
    "- If the task is a word problem, first restate the given quantities as Python variables, then compute.\n"
    "- If the task asks to decrypt a cipher, brute-force all possible keys and print the decryption.\n"
    "- Print the answer in exactly the format the task requests (no units, no explanation, no extra text).\n"
    "Reply with the code inside a ```python code block."
)


def solve(task, env):
    # Strategy 1: have the small model write a program and run it.
    reply = env.small(CODE_PROMPT.format(task=task), temperature=0.0)
    code = extract_code(reply)
    if code:
        try:
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            if out and not result.get("stderr"):
                return out
        except Exception:
            pass

    # Strategy 2: one retry with a stricter prompt.
    retry = (
        "Task: {task}\n\n"
        "Reply with ONLY a Python 3 program, no prose, no markdown fences. "
        "The program must compute the answer and end with a single print() of the final "
        "answer in the exact format requested."
    ).format(task=task)
    reply2 = env.small(retry, temperature=0.0)
    code2 = extract_code(reply2)
    if code2 and code2 != code:
        try:
            result = env.python(code2)
            out = (result.get("stdout") or "").strip()
            if out and not result.get("stderr"):
                return out
        except Exception:
            pass

    # Strategy 3: direct answer from the small model.
    direct = env.small(
        task + "\n\nThink carefully step by step, then give only the final answer "
        "in the exact format requested, with no explanation.",
        temperature=0.0,
    ).strip()
    if direct:
        # If the direct reply contains code, that's a mistake; strip fences.
        if "```" in direct:
            d = extract_code(direct)
            if d:
                try:
                    result = env.python(d)
                    out = (result.get("stdout") or "").strip()
                    if out:
                        return out
                except Exception:
                    pass
        return direct.splitlines()[-1].strip() if direct else direct
    return ""


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nStrategy notes: the small model is unreliable at mental arithmetic but "
        "decent at writing short Python programs, so solve() should always route "
        "computation through env.python. Improve robustness of code extraction, add a "
        "retry, and keep a direct-answer fallback. Consider having solve() verify "
        "answers (e.g., run a second independent script) when calls allow.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
