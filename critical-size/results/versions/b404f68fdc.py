
"""Version 2. Improved solve() with robust code extraction, verification, and fallback strategies."""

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
    """Extract Python code from a model reply, handling various formats."""
    if not reply:
        return None
    # Try fenced blocks first
    for fence in ["```python", "```py", "```"]:
        if fence in reply:
            parts = reply.split(fence)
            for i in range(1, len(parts), 2):
                code = parts[i]
                if fence != "```" and "```" in code:
                    code = code.split("```")[0]
                code = code.strip()
                if code and ("print" in code or "=" in code or "def " in code):
                    return code
    # Try to find code-like content without fences
    lines = reply.strip().split("\n")
    code_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(("import ", "from ", "def ", "print(", "x =", "result", "ans", "if ", "for ", "#")):
            code_lines.append(line)
        elif code_lines and (line.startswith(" ") or line.startswith("\t") or stripped == ""):
            code_lines.append(line)
        elif code_lines:
            break
    if code_lines:
        return "\n".join(code_lines).strip()
    return None


def run_code(code, env):
    """Run code and return stdout stripped, or None if failed."""
    if not code:
        return None
    try:
        result = env.python(code)
        if result.get("stderr"):
            return None
        out = result.get("stdout", "").strip()
        return out if out else None
    except Exception:
        return None


def solve(task, env):
    """
    Solve a task using a multi-strategy approach:
    1. Ask small model to write a Python script that computes the answer and prints it.
    2. Extract and run the code, verifying the output looks like an answer.
    3. If that fails, try again with a more explicit prompt.
    4. Fall back to asking for a direct answer.
    """
    task_lower = task.lower()

    # Detect task characteristics to tailor the prompt
    needs_numeric = any(k in task_lower for k in [
        "probability", "odds", "fraction", "how many", "calculate", "compute",
        "what is", "evaluate", "sum", "product", "hex", "binary", "bit",
        "convert", "average", "mean", "median", "solve", "equation"
    ])

    # First attempt: ask for a Python script
    if needs_numeric:
        prompt = (
            f"Task: {task}\n\n"
            "Write a complete Python program that solves this task and prints the EXACT final answer "
            "as a single line. The answer must match the format requested in the task "
            "(e.g., a fraction like 3349/13440, a decimal, a hex value like 0x29eed with the 0x prefix, "
            "or an integer). Use Python's standard library (fractions, math, itertools, etc.) for accuracy. "
            "Do NOT print explanations, only the final answer. "
            "Output only the Python code in a ```python code block."
        )
    else:
        prompt = (
            f"Task: {task}\n\n"
            "Write a complete Python program that solves this task and prints the EXACT final answer "
            "as a single line, formatted exactly as the task requests. "
            "Output only the Python code in a ```python code block."
        )

    reply = env.small(prompt, temperature=0.0)
    code = extract_code(reply)
    out = run_code(code, env)

    # Verify the output looks reasonable (not empty, not an error message)
    if out and len(out) < 500 and "error" not in out.lower() and "traceback" not in out.lower():
        # Extra check: if task asks for hex, ensure output starts with 0x
        if "hex" in task_lower and "0x" not in out and out.startswith(("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "a", "b", "c", "d", "e", "f", "A", "B", "C", "D", "E", "F")):
            # Possibly missing 0x prefix
            if all(c in "0123456789abcdefABCDEF" for c in out) and len(out) <= 16:
                out = "0x" + out
        return out

    # Second attempt: more explicit instruction, no markdown
    prompt2 = (
        f"Solve this task by writing Python code. Print only the final answer.\n"
        f"Task: {task}\n\n"
        "Important: if the answer is a fraction, print it as 'numerator/denominator' reduced. "
        "If hex, include the '0x' prefix. Print ONLY the answer, nothing else. "
        "Respond with just the Python code."
    )
    reply2 = env.small(prompt2, temperature=0.0)
    code2 = extract_code(reply2)
    out2 = run_code(code2, env)
    if out2 and len(out2) < 500 and "error" not in out2.lower() and "traceback" not in out2.lower():
        return out2

    # Third attempt: direct answer from small model
    direct = env.small(
        f"Task: {task}\n\n"
        "Reply with ONLY the final answer, formatted exactly as the task requests. "
        "No explanation, no code, no units unless asked. Just the answer.",
        temperature=0.0
    )
    if direct:
        return direct.strip()

    return out or out2 or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong[:8]
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalysis of common failures to fix:\n"
        "- Answer format mismatches (e.g., missing '0x' prefix for hex, unreduced fractions, wrong precision)\n"
        "- Small model writing buggy code that produces wrong results silently\n"
        "- Need to verify outputs against expected format hints in the task text\n"
        "- Use fractions.Fraction for exact rational arithmetic\n"
        "- For probability tasks, enumerate outcomes with itertools.product\n"
        "- For puzzle/word problems, carefully parse the numbers in the task text\n"
        "- Consider asking the small model to also print intermediate checks or use a second verification run\n"
        "- Add format normalization: detect if task asks for hex/0x, fraction, decimal, etc., and fix output accordingly\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
