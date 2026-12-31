
"""Version 2: Code-first solver with better extraction and fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def clean_answer(text):
    """Strip common prefixes and formatting from an answer."""
    if not text: return None
    text = text.strip()
    # Remove common prefixes
    for prefix in ["Answer:", "answer:", "The answer is:", "Final answer:", "RESULT:", "Result:"]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    # Take last non-empty line if multiline
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if lines:
        text = lines[-1]
        for prefix in ["Answer:", "answer:", "The answer is:", "Final answer:"]:
            if text.lower().startswith(prefix.lower()):
                text = text[len(prefix):].strip()
    return text.strip() if text else None


def try_code(task, env):
    """Ask the small model to write a Python program, then run it."""
    prompt = (
        "Write a Python program that solves this problem. Read the problem from stdin, "
        "compute the answer, and print ONLY the final answer.\n\n"
        "Problem:\n" + task + "\n\n"
        "The program reads the full problem text from stdin (sys.stdin.read()). "
        "Print ONLY the answer, nothing else.\n"
        "Reply with ONLY the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0]
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0]
        else:
            code = reply
        result = env.python(code, stdin=task)
        out = result["stdout"].strip()
        if out:
            lines = [l for l in out.split("\n") if l.strip()]
            if lines:
                ans = lines[-1].strip()
                if ans:
                    return ans
    except Exception:
        pass
    return None


def structured_answer(task, env):
    """Ask with structured reasoning, extract answer carefully."""
    prompt = (
        "Problem: " + task + "\n\n"
        "Think step by step. Then on the LAST line write exactly:\n"
        "ANSWER: <final answer>\n\n"
        "The answer should be just the raw value - no explanation on that line."
    )
    try:
        reply = env.small(prompt, max_tokens=350)
        for line in reversed(reply.strip().split("\n")):
            line = line.strip()
            if line.upper().startswith("ANSWER:"):
                ans = line[7:].strip()
                if ans: return ans
        # Try "Answer:" format
        for line in reversed(reply.strip().split("\n")):
            line = line.strip()
            if line.lower().startswith("answer:"):
                ans = line[7:].strip()
                if ans: return ans
        lines = [l.strip() for l in reply.strip().split("\n") if l.strip()]
        if lines:
            return lines[-1]
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Try code first, then structured reasoning."""
    # Always try code execution first - it's most reliable for computation
    ans = try_code(task, env)
    if ans:
        return ans

    # Fall back to structured reasoning
    ans = structured_answer(task, env)
    if ans:
        return ans

    # Last resort: direct
    try:
        ans = env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()
        if ans:
            return clean_answer(ans)
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version. Return complete source code."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) +
        ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen task kinds, so improve the general method.\n"
        "Keep both solve() and improve() functions and their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nHISTORY:\n" + str(report.get("history", "")) +
        "\n\nKEY INSIGHTS:\n"
        "- The small model is unreliable at mental arithmetic and spelling\n"
        "- ALWAYS try env.python() code execution first\n"
        "- Ask the small model to WRITE code that solves the problem, then execute it\n"
        "- For logic/word problems, structured Chain-of-Thought helps\n"
        "- Clean up answers: strip 'Answer:' prefixes, take last line\n"
        "- Handle edge cases: hex format, base conversion, probability fractions\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
