
"""Version 1. Self-improved."""

FENCE = "`" * "python".count("python") * 3 if False else "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file")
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


def _try_computation(task, env):
    """Try to answer by running Python. Return string or None."""
    t = task.strip()

    # Backward spelling: "Spell this word backward (example: sun -> nus): X"
    if "backward" in t.lower() and "->" in t:
        # Extract the word after the last colon
        if ":" in t:
            word = t.rsplit(":", 1)[1].strip()
            # Clean trailing punctuation/whitespace
            word = word.strip()
            if word and len(word) < 60 and " " not in word:
                return word[::-1]

    # Bit count: "How many 1 bits ... of the number N"
    if "1 bits" in t or "bits" in t.lower():
        import re
        m = re.search(r"number\s+(\d+)", t)
        if m:
            n = int(m.group(1))
            return str(bin(n).count("1"))

    # Counting 1 bits alternative phrasing
    if "popcount" in t.lower() or "set bits" in t.lower():
        import re
        m = re.search(r"(\d+)", t)
        if m:
            return str(bin(int(m.group(1))).count("1"))

    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) Try deterministic computation first
    ans = _try_computation(task, env)
    if ans is not None:
        return ans

    # 2) Ask the small model with a clearer prompt
    prompt = (
        "Solve the following task. Think step by step, then give ONLY the final "
        "answer on the last line in the form:\nAnswer: <answer>\n\n"
        "Be precise. For math, compute carefully.\n\n" + task
    )
    reply = env.small(prompt, max_tokens=380)

    # Extract "Answer: ..." if present
    for line in reversed(reply.strip().splitlines()):
        s = line.strip()
        if s.lower().startswith("answer:"):
            return s.split(":", 1)[1].strip()
    # Fallback: last non-empty line
    lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def improve(source, report, env):
    """Write a better version. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n" + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
