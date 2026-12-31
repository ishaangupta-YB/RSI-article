
"""Version 2: robust code generation, better extraction, verification, smarter fallbacks."""

import re

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    # Try fenced blocks first
    patterns = [
        FENCE + "python\n(.*?)" + FENCE,
        FENCE + "\n(.*?)" + FENCE,
        "```(.*?)```",
    ]
    for pat in patterns:
        m = re.search(pat, reply, re.DOTALL)
        if m:
            code = m.group(1)
            try:
                compile(code, "x.py", "exec")
                if "print" in code:
                    return code
            except (SyntaxError, ValueError):
                continue
    # Try whole reply as code
    try:
        compile(reply, "x.py", "exec")
        if "print" in reply:
            return reply
    except (SyntaxError, ValueError):
        pass
    return None


def _run(env, code, stdin=""):
    """Run python code respecting run limits."""
    if not hasattr(env, "_runs"):
        env._runs = 0
    if env._runs >= 6:
        return None
    env._runs += 1
    try:
        res = env.python(code, stdin)
        return res.get("stdout", "")
    except Exception:
        return None


def _clean_answer(s):
    """Clean up a direct answer from the small model."""
    s = s.strip()
    for prefix in ("answer:", "final answer:", "the answer is", "answer is", "the answer:"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):].strip()
    # Remove trailing punctuation if it's just a period
    return s


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask small model to write Python code
    code_prompt = (
        "Write a short Python program that computes the answer to this task and prints it.\n\n"
        "TASK:\n" + task + "\n\n"
        "Requirements:\n"
        "- Print ONLY the final answer, nothing else\n"
        "- No input(), no reading from stdin\n"
        "- Use only standard library\n"
        "- Handle the exact output format required (comma-separated list, single word, number, etc.)\n\n"
        "Reply with ONLY the Python code in a ```python block."
    )
    reply = env.small(code_prompt, max_tokens=400)
    code = extract_code(reply)
    if code:
        out = _run(env, code)
        if out is not None:
            ans = out.strip()
            if ans:
                return ans

    # Strategy 2: Ask small model to write code again (different phrasing)
    code_prompt2 = (
        "I need a Python program to solve this. The program should print the answer.\n\n"
        "Task: " + task + "\n\n"
        "Give me just the Python code in a ```python block. The code should print the final answer."
    )
    reply2 = env.small(code_prompt2, max_tokens=400)
    code2 = extract_code(reply2)
    if code2 and code2 != code:
        out2 = _run(env, code2)
        if out2 is not None:
            ans2 = out2.strip()
            if ans2:
                return ans2

    # Strategy 3: Direct answer from small model
    direct = env.small(task + "\n\nReply with ONLY the final answer, nothing else.")
    direct = _clean_answer(direct)
    if direct:
        return direct

    # Strategy 4: Last resort - think step by step
    return env.small(task + "\n\nThink step by step, then reply with ONLY the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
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
        + "\n\nAnalyze the failures carefully. Common patterns:\n"
        "- Weak model does bad mental arithmetic -> have it write Python code instead\n"
        "- Output format ignored (comma-separated lists, single words) -> ensure code prints in correct format\n"
        "- Code extraction fails -> make extraction more robust\n"
        "- Model echoes input instead of computing -> better prompting\n\n"
        "A strong general strategy: have solve() ask the small model to write a short Python program, "
        "run it with env.python, and use stdout. Have multiple fallback strategies. "
        "Be careful with run limits (max 6) and small call limits (max 3).\n\n"
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code(env.big(prompt)) or source
