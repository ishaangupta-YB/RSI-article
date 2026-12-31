
"""Version 2. Improved solve() with better code extraction, verification, and fallback strategies."""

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
    reply = reply.strip()
    # Try fenced blocks first
    for fence in ["```python", "```py", "```"]:
        if fence in reply:
            parts = reply.split(fence)
            if len(parts) >= 3:
                code = parts[1]
                if "```" in code:
                    code = code.split("```")[0]
                code = code.strip()
                if code:
                    return code
    # Try to find code starting with common patterns
    lines = reply.split("\n")
    code_lines = []
    started = False
    for line in lines:
        stripped = line.strip()
        if not started and (stripped.startswith("import ") or stripped.startswith("from ") or
                            stripped.startswith("def ") or stripped.startswith("print(") or
                            stripped.startswith("#") or stripped.startswith("for ") or
                            stripped.startswith("if ") or stripped.startswith("while ")):
            started = True
        if started:
            code_lines.append(line)
    if code_lines:
        return "\n".join(code_lines).strip()
    # Last resort: return whole reply if it looks like code
    if any(kw in reply for kw in ["import ", "def ", "print(", "="]):
        return reply
    return None


def run_code(env, code, stdin=""):
    """Run code safely and return stdout or None on failure."""
    if not code:
        return None
    try:
        result = env.python(code, stdin=stdin)
        if result.get("stderr") and not result.get("stdout"):
            return None
        out = result.get("stdout", "")
        return out.strip() if out else None
    except Exception:
        return None


def solve(task, env):
    """
    Multi-strategy solver:
    1. Ask small model to write Python code, extract and run it.
    2. If that fails or produces nothing, retry with a more explicit prompt.
    3. Fall back to direct answer from small model.
    """
    # Strategy 1: Code generation
    prompt = (
        "Write a complete, runnable Python program that solves the following task. "
        "The program must compute the answer and print ONLY the final answer to stdout "
        "(no extra text, no explanation, no labels). Use only the Python standard library.\n\n"
        f"Task: {task}\n\n"
        "Requirements:\n"
        "- Print exactly the answer string that the task asks for.\n"
        "- For fractions, print as 'a/b' in lowest terms.\n"
        "- For hex values, include the '0x' prefix.\n"
        "- For probabilities, match the requested format (fraction or decimal).\n"
        "- Do not print anything else.\n\n"
        "Python code:"
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out = run_code(env, code)
    if out:
        return out

    # Strategy 2: Retry with explicit instruction to output only code
    retry_prompt = (
        "Solve this task by writing Python code. Output ONLY the code, no markdown, no explanation.\n"
        "The code must print the final answer and nothing else.\n\n"
        f"Task: {task}"
    )
    reply2 = env.small(retry_prompt, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    out2 = run_code(env, code2)
    if out2:
        return out2

    # Strategy 3: Ask for the answer directly
    direct_prompt = (
        f"Task: {task}\n\n"
        "Think step by step, then reply with ONLY the final answer, nothing else. "
        "No explanation, no units, no extra words."
    )
    direct = env.small(direct_prompt, temperature=0.0, max_tokens=400)
    if direct:
        # Try to extract a clean answer
        direct = direct.strip()
        # Remove common prefixes
        for prefix in ["Answer:", "answer:", "Final answer:", "The answer is", "The answer is:"]:
            if direct.startswith(prefix):
                direct = direct[len(prefix):].strip()
        # Take first line if multi-line
        if "\n" in direct:
            direct = direct.split("\n")[0].strip()
        if direct:
            return direct

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong[:8]
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. The next version will be tested on "
        "unseen kinds of tasks, so improve the general method. Keep solve() and improve() with "
        "their arguments. solve(task, env) must use env.small (at most 3 calls, 400 tokens each) "
        "and may use env.python (at most 6 runs, 4s each). improve(source, report, env) may use "
        "env.big (at most 3 calls) and env.trial (at most 3 calls).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey improvements to consider:\n"
        "- Robustly extract Python code from small model replies (handle markdown fences, plain code, etc).\n"
        "- Validate that generated code actually prints something; retry with different prompts if not.\n"
        "- Add a verification step: if the answer looks wrong (e.g., doesn't match expected format), retry.\n"
        "- For math/probability/combinatorics tasks, encourage the small model to use Python's math, fractions, itertools.\n"
        "- For bit manipulation tasks, ensure hex prefix '0x' is preserved.\n"
        "- For multi-step word problems, encourage breaking down into sub-calculations in code.\n"
        "- Consider asking small model to write code that prints intermediate results for debugging, then parse final line.\n"
        "- Fallback chain: code-gen -> code-gen retry -> direct answer -> direct answer with reasoning.\n"
        "- Keep prompts concise but explicit about output format.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
