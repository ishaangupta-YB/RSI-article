
"""Version 3: stronger prompts, explicit reasoning, better fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
    """Pull a python code block out of a reply, for running."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    return reply.strip()


def _format_hints(task):
    """Detect formatting instructions in the task."""
    hints = []
    t = task.lower()
    if "comma-separated" in t or "comma separated" in t:
        hints.append("The answer must be a comma-separated list of words with a space after each comma.")
    if "one word" in t or "in one word" in t:
        hints.append("The answer must be exactly one word.")
    if "reduced fraction" in t or "fraction" in t:
        hints.append("The answer must be a reduced fraction like 1/60.")
    if "hexadecimal" in t or "hex" in t:
        hints.append("The answer must be a hexadecimal value like 0x4f70.")
    if "only the" in t or "provide only" in t or "as your final answer" in t:
        hints.append("Print ONLY the final answer, no extra text.")
    if "backward" in t or "reverse" in t:
        hints.append("Be careful to follow the transformation exactly as described.")
    return hints


def solve(task, env):
    """Answer one task by having the small model write a program, then run it."""
    hints = _format_hints(task)
    hint_text = ("\n" + "\n".join(hints)) if hints else ""

    # Strategy 1: ask for a program that prints the answer.
    prompt = (
        "You are a careful problem solver. Read the task and write a Python 3 program "
        "that computes and prints the exact final answer.\n\n"
        "TASK:\n" + task.strip() + "\n\n"
        "Requirements:\n"
        "- Print ONLY the final answer to stdout, nothing else.\n"
        "- Use the standard library only.\n"
        "- Follow the output format specified in the task exactly.\n"
        "- If it's a cipher, actually decrypt it. If it's a reversal, actually reverse it.\n"
        "- If it's a probability, compute it exactly as a reduced fraction.\n"
        "- If it's a hex computation, evaluate the expression properly.\n"
        + hint_text + "\n"
        "Put the program in one ```python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        code = extract_code(reply)
        compile(code, "prog.py", "exec")
        res = env.python(code, stdin="")
        out = res.get("stdout", "").strip()
        if out:
            lines = [l for l in out.splitlines() if l.strip()]
            if lines:
                ans = lines[-1].strip()
                if "comma-separated" in task.lower() and "," not in ans and " " in ans:
                    words = ans.split()
                    ans = ", ".join(words)
                return ans
    except Exception:
        pass

    # Strategy 2: ask the model to reason through and give the answer directly.
    try:
        direct = (
            "Read this task carefully and give the correct final answer.\n\n"
            + task.strip() + "\n\n"
            + "Think through the problem step by step, then reply with ONLY the final answer."
            + hint_text
        )
        reply = env.small(direct, max_tokens=400)
        # Try to extract just the answer
        lines = [l.strip() for l in reply.splitlines() if l.strip()]
        if lines:
            ans = lines[-1]
            # Strip common prefixes
            for prefix in ["Answer:", "answer:", "The answer is", "Final answer:", "Result:"]:
                if ans.startswith(prefix):
                    ans = ans[len(prefix):].strip()
            if ans:
                return ans
        return reply.strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r.get("got", "")) +
        (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
