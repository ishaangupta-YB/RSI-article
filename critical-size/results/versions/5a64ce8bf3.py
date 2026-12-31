
"""Version 1: solve() routes tasks to a code-generating strategy when useful,
and improve() keeps the self-improvement loop intact."""

import re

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


def _extract_code(reply):
    """Pull a Python code block out of a small-model reply."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) > 1:
            return parts[1].split(FENCE, 1)[0]
        parts = reply.split(FENCE)
        if len(parts) > 1:
            return parts[1].split(FENCE, 1)[0]
    # fallback: strip prose lines
    lines = reply.splitlines()
    out = []
    started = False
    for line in lines:
        if line.strip().startswith(("def ", "import ", "from ", "print(", "#")):
            started = True
        if started:
            out.append(line)
    return "\n".join(out)


def _looks_like_code_task(task):
    """Heuristic: does this task want a computed answer rather than a text answer?"""
    t = task.lower()
    keywords = [
        "given a", "write a function", "return the", "determine the",
        "minimum number", "maximum number", "how many", "probability",
        "compute", "calculate", "implement", "binary string", "array",
        "string", "list", "integer", "sum of", "count the",
    ]
    return any(k in t for k in keywords)


def _looks_like_spelling_task(task):
    t = task.lower()
    return "backward" in t or "reverse" in t or "spell" in t


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Spelling / reversal tasks: do it ourselves, the small model is bad at spelling.
    if _looks_like_spelling_task(task):
        m = re.search(r":\s*(\S+)\s*$", task.strip())
        if m:
            word = m.group(1)
            return word[::-1]

    # Code / arithmetic tasks: ask the small model for a Python program, run it.
    if _looks_like_code_task(task):
        prompt = (
            "Write a short Python program that solves this task and prints ONLY the final answer.\n"
            "No explanation, no markdown, just Python code.\n\n"
            "TASK: " + task
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = _extract_code(reply)
        if code.strip():
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            if out:
                return out

    # Fallback: ask the small model directly.
    reply = env.small(
        task + "\n\nThink step by step briefly, then reply with only the final answer.",
        temperature=0.0,
        max_tokens=350,
    )
    return reply.strip()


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
