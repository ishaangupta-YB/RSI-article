
"""Version 2. Improved solve() with better code extraction, validation, and fallback strategies."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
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
    """Extract Python code from a model reply, handling various markdown styles."""
    if not reply:
        return ""
    # Try ```python blocks first
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", reply, re.DOTALL)
    if m:
        return m.group(1).strip()
    # Try bare code (if it looks like code)
    reply = reply.strip()
    if reply.startswith("```"):
        # strip leading fence
        reply = re.sub(r"^```[a-zA-Z]*\s*", "", reply)
        reply = re.sub(r"```\s*$", "", reply)
    return reply.strip()


def run_code(env, code, stdin=""):
    """Run code, return stdout if no stderr and stdout is non-empty."""
    if not code or not code.strip():
        return None
    try:
        res = env.python(code, stdin=stdin)
    except Exception:
        return None
    if res.get("stderr"):
        return None
    out = (res.get("stdout") or "").strip()
    return out if out else None


def solve(task, env):
    """Multi-strategy solver: code generation with execution, then direct answer."""
    # Strategy 1: Ask small model to write a Python script that prints the answer.
    prompt = (
        "Write a short Python script that solves the following task and prints ONLY the final answer "
        "(no quotes, no explanation, no extra text). Use only the standard library.\n\n"
        f"Task: {task}\n\n"
        "Requirements:\n"
        "- Compute the answer programmatically (do not hardcode).\n"
        "- print() exactly the answer string.\n"
        "- Handle edge cases: negative numbers, hex prefixes (0x), decimals, word problems.\n"
        "- If the task asks for a specific format (e.g., hex with 0x, only the decrypted text), match it exactly.\n\n"
        "Output only the code."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    out = run_code(env, code)
    if out is not None:
        return out

    # Strategy 2: Retry with a more explicit prompt emphasizing format.
    prompt2 = (
        "Write Python code that computes and prints the exact answer to this task. "
        "Print ONLY the answer, nothing else. Match the expected format exactly "
        "(e.g., include '0x' for hex, no extra words).\n\n"
        f"Task: {task}\n\n"
        "Code:"
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    out2 = run_code(env, code2)
    if out2 is not None:
        return out2

    # Strategy 3: Direct answer from small model as last resort.
    direct = env.small(
        f"Task: {task}\n\nAnswer with only the final answer string, nothing else.",
        temperature=0.0,
        max_tokens=100,
    )
    return (direct or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nCommon failure modes to fix:\n"
        "- Missing '0x' prefix on hex answers (model prints without prefix).\n"
        "- Wrong code extraction when model outputs explanation + code.\n"
        "- Word problems requiring careful reading (e.g., family relations, counting legs).\n"
        "- Caesar cipher / decryption tasks (model may shift wrong direction).\n"
        "Improve solve() to: extract code robustly, validate output format against the task, "
        "retry with different prompts, and use a direct-answer fallback. "
        "Make sure the code handles stderr gracefully and considers multiple candidate outputs.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
