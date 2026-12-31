
"""Version 1, improved by the agent. Uses env.small to write Python programs, runs them via env.python, and has a robust extraction of the answer."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract the first Python code block from a reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        # Try without language tag
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            code = parts[1].strip()
            try:
                compile(code, "candidate.py", "exec")
                return code
            except (SyntaxError, ValueError):
                pass
        return None
    code = parts[1].split(FENCE, 1)[0].strip()
    try:
        compile(code, "candidate.py", "exec")
        return code
    except (SyntaxError, ValueError):
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask the small model to write a Python program that solves the task.
    # Then run it and extract the answer.
    
    prompt = (
        "Write a short Python program that solves the following task and prints ONLY the final answer (no explanation).\n"
        "The program should use print() to output the answer.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only the Python code in a ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Fallback: ask the small model directly for the answer
    fallback_prompt = task + "\n\nReply with only the final answer, no explanation."
    answer = env.small(fallback_prompt, temperature=0.0, max_tokens=100)
    return answer.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin=\"\") runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report. Only inside improve(), at most 3 calls.\n\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Key insight: The small model is bad at arithmetic and reasoning but good at writing Python code. "
        "So solve() should ask the small model to write a Python program, run it with env.python(), and use the output. "
        "Make sure the prompt for the small model is clear and asks for ONLY the final answer printed by the program. "
        "Also handle edge cases where the code might fail or produce no output.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    code = extract_code(reply)
    if code:
        return code
    
    # Fallback: return the current source if extraction fails
    return source
