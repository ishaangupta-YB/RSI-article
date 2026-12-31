
"""Version 2. Improved solve() with better code extraction, verification, and fallback strategies."""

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


def extract_code(reply):
    """Extract Python code from a reply, trying several formats."""
    if not reply:
        return None
    for marker in ("```python", "```py", "```"):
        if marker in reply:
            try:
                code = reply.split(marker, 1)[1].split("```", 1)[0]
                code = code.strip()
                if code:
                    # Strip leading language hint if any
                    lines = code.split("\n")
                    if lines and lines[0].strip().lower() in ("python", "py"):
                        code = "\n".join(lines[1:])
                    return code
            except Exception:
                pass
    # No fence: maybe the whole reply is code
    stripped = reply.strip()
    if stripped and ("=" in stripped or "print" in stripped or "def " in stripped):
        return stripped
    return None


def run_script(env, code, stdin=""):
    """Run code and return stdout if successful, else None."""
    if not code:
        return None
    try:
        result = env.python(code, stdin=stdin)
    except Exception:
        return None
    if result.get("stderr"):
        return None
    out = result.get("stdout", "")
    return out.strip() if out else None


def solve(task, env):
    """Solve a task by generating and running Python code, with fallbacks."""
    # Attempt 1: ask small model to write a solver script
    prompt1 = (
        "Task:\n" + task + "\n\n"
        "Write a complete Python 3 program (standard library only) that computes the exact answer "
        "and prints ONLY the final answer to stdout, with no extra text, labels, or quotes. "
        "The program must not ask for input. Use print() for the answer. "
        "For probability questions, print the reduced fraction like 'a/b'. "
        "For cipher/decryption questions, print only the decrypted text. "
        "For relationship questions, print only the single word. "
        "Do not include explanations in the output. Wrap the code in ```python fences."
    )
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    out1 = run_script(env, code1)
    if out1:
        return out1

    # Attempt 2: retry with a cleaner instruction if first failed
    prompt2 = (
        "Write ONLY Python code (no explanation, no markdown) that solves this task and prints the answer:\n\n"
        + task + "\n\n"
        "Rules: print only the final answer string. No input() calls. Standard library only."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    out2 = run_script(env, code2)
    if out2:
        return out2

    # Attempt 3: direct answer from small model
    prompt3 = (
        "Solve the following task carefully. Think step by step, then give ONLY the final answer "
        "on the last line, with no extra text.\n\n" + task
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
    if reply3:
        # Try to take the last non-empty line as the answer
        lines = [l.strip() for l in reply3.strip().split("\n") if l.strip()]
        if lines:
            return lines[-1]
        return reply3.strip()

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong[:8]
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nCommon failure modes to fix:\n"
        "- The small model often outputs wrong answers directly; prefer having it write Python code and running it via env.python.\n"
        "- Code extraction must be robust: handle ```python, ```py, bare ```, and unfenced code.\n"
        "- Verify the script actually produced output; retry with a different prompt if it errored.\n"
        "- For probability/dice/combination tasks, the script must do exact arithmetic (use fractions.Fraction).\n"
        "- For Caesar ciphers, brute-force all 26 shifts and pick the one with recognizable English words.\n"
        "- For kinship/relationship tasks, build a small family graph in code.\n"
        "- For colleague-counting logic puzzles, model sets of people in code and count.\n"
        "- Keep at most 3 env.small calls and 6 env.python calls per task.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
