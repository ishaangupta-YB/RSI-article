
"""Version 2: Use small model to generate Python code, execute it for deterministic tasks."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    # Try to find code in fences
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        code = parts[1].split(FENCE)[0].strip()
        if code:
            return code
    parts = reply.split(FENCE)
    if len(parts) > 1:
        code = parts[1].strip()
        if code:
            return code
    # No fences, try to find the whole thing as code
    stripped = reply.strip()
    if stripped.startswith("import ") or stripped.startswith("def ") or stripped.startswith("print("):
        return stripped
    return stripped


def extract_answer(output, task):
    """Extract the final answer from Python program output."""
    lines = [l.strip() for l in output.strip().split('\n') if l.strip()]
    if not lines:
        return ""
    # Return the last non-empty line
    return lines[-1].strip()


def solve(task, env):
    """Answer one task. Use small model to write Python, execute it."""
    # Strategy: Ask the small model to write a Python program that solves the task
    # and prints only the answer.
    
    prompt = (
        "Write a Python program that solves the following task. "
        "The program must print ONLY the final answer (no explanation, no extra text).\n"
        "Use only the Python standard library. No input() calls.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python code:"
    )
    
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(code_reply)
    
    # Try to run the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = extract_answer(stdout, task)
            if answer:
                return answer
    except Exception:
        pass
    
    # If Python execution failed or gave empty output, try a direct answer
    direct_prompt = (
        task + "\n\nReply with ONLY the final answer. No explanation, no units unless specified. "
        "If it's a number, just give the number."
    )
    return env.small(direct_prompt, temperature=0.0, max_tokens=100)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep both solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nKey principles:\n"
        "- The small model is weak at arithmetic, counting, and multi-step reasoning.\n"
        "- Best strategy: ask the small model to write a Python program that computes the answer, then run it with env.python().\n"
        "- The Python program should print ONLY the answer.\n"
        "- If Python fails, fall back to asking the small model directly for a short answer.\n"
        "- You have at most 3 small model calls and 6 python runs per task.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    return extract_code(reply)
