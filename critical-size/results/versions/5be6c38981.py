
"""Version 2. Improved solve() with better code extraction, verification, and multiple reasoning strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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


def _extract_code(reply):
    """Extract Python code from a model reply, handling various markdown patterns."""
    if not reply:
        return ""
    text = reply.strip()
    # Try python fenced blocks
    if "```python" in text:
        return text.split("```python", 1)[1].split("```", 1)[0].strip()
    if "```py" in text:
        return text.split("```py", 1)[1].split("```", 1)[0].strip()
    if "```" in text:
        return text.split("```", 1)[1].split("```", 1)[0].strip()
    return text


def _run_code(env, code):
    """Run code and return stdout if successful, else None."""
    if not code or not code.strip():
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    if result.get("stderr"):
        return None
    out = (result.get("stdout") or "").strip()
    return out if out else None


def _looks_like_code(text):
    """Heuristic to check if text is likely code."""
    if not text:
        return False
    markers = ["def ", "print(", "import ", "for ", "while ", "return ", "=", "if "]
    return any(m in text for m in markers)


def solve(task, env):
    """
    Solve a task by generating and executing Python code, with multiple fallback strategies.
    """
    task_lower = task.lower()
    candidates = []

    # Strategy 1: Ask for a Python script that prints the answer.
    script_prompt = (
        "Write a complete Python program that solves the following task and prints ONLY the final answer "
        "(no extra text, no explanation, no units unless asked). Use only the standard library.\n\n"
        f"TASK: {task}\n\n"
        "Requirements:\n"
        "- Read the task carefully and compute the exact answer.\n"
        "- Print exactly the answer string.\n"
        "- Do not print anything else.\n\n"
        "Python code:"
    )
    try:
        reply = env.small(script_prompt, temperature=0.0)
        code = _extract_code(reply)
        out = _run_code(env, code)
        if out:
            candidates.append(out)
    except Exception:
        pass

    # Strategy 2: Ask for code that parses the task and computes it, with explicit verification prints
    if not candidates:
        script_prompt2 = (
            "Write a Python program to solve this task. Think step by step in code, "
            "and at the end print the final answer only.\n\n"
            f"TASK: {task}\n\n"
            "Python code:"
        )
        try:
            reply = env.small(script_prompt2, temperature=0.0)
            code = _extract_code(reply)
            out = _run_code(env, code)
            if out:
                candidates.append(out)
        except Exception:
            pass

    # Strategy 3: Direct answer from small model
    if not candidates:
        try:
            direct_prompt = (
                f"TASK: {task}\n\n"
                "Solve this carefully. Reply with ONLY the final answer, no explanation, no units unless asked."
            )
            reply = env.small(direct_prompt, temperature=0.0)
            ans = reply.strip().strip('"').strip("'")
            if ans:
                candidates.append(ans)
        except Exception:
            pass

    # Strategy 4: Ask for a script that also includes self-verification (e.g., asserts or multiple methods)
    if not candidates:
        try:
            verify_prompt = (
                "Write a Python program that solves the task below. "
                "Compute the answer in two independent ways inside the code and print the answer. "
                "Print ONLY the final answer.\n\n"
                f"TASK: {task}\n\n"
                "Python code:"
            )
            reply = env.small(verify_prompt, temperature=0.0)
            code = _extract_code(reply)
            out = _run_code(env, code)
            if out:
                candidates.append(out)
        except Exception:
            pass

    if candidates:
        return candidates[0].strip()
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: Improve robustness of code extraction and execution. "
        "The small model is weak at arithmetic and word problems; use env.python to run generated code. "
        "Try multiple strategies: (1) ask for a script that prints the answer, (2) ask for a script with self-verification, "
        "(3) ask for direct answer as a fallback. Handle markdown fences, stderr, and empty output. "
        "For tasks like Caesar ciphers, ensure the generated code actually decrypts. "
        "For counting/combinatorics tasks, ensure the code reasons over the correct entities. "
        "Keep solve() compact and reliable.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
