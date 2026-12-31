
"""Version 1: use Python to compute answers reliably, with careful prompting to the small model."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without language tag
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask the small model to write a Python program that computes the answer,
    # then run it. This leverages the small model's strength in writing code and Python's
    # reliability in computation.
    
    prompt = (
        "You are a helpful assistant. Write a Python program that computes the answer to the following task. "
        "The program should print ONLY the final answer (a number, fraction, or short string) to stdout. "
        "Do not print any explanation, labels, or extra text. Just the answer.\n\n"
        "Task: " + task + "\n\n"
        "Write the Python code in a ```python code block. The code should use only standard library. "
        "Make sure to handle the specific format requested (e.g., reduced fraction, integer, etc.)."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract the Python code
    code = None
    try:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE)[0].strip()
        else:
            # Try without language tag
            parts = reply.split(FENCE)[1:]
            if parts:
                code = parts[0].strip()
    except:
        code = None
    
    if not code:
        # Fallback: ask directly for the answer
        return env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=100)
    
    # Run the code
    result = env.python(code)
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "")
    
    if stdout:
        return stdout
    
    # If Python failed, try a different approach: ask small model to write simpler code
    prompt2 = (
        "Write a short Python program that answers this. Print only the answer.\n\n"
        "Task: " + task + "\n\n"
        "Keep it simple and correct. Use basic arithmetic and standard library only."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    
    code2 = None
    try:
        parts = reply2.split(FENCE + "python")[1:]
        if parts:
            code2 = parts[0].split(FENCE)[0].strip()
        else:
            parts = reply2.split(FENCE)[1:]
            if parts:
                code2 = parts[0].strip()
    except:
        code2 = None
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return stdout2
    
    # Last resort: direct answer
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin=\"\") runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version. report has \"score\" (0 to 1), \"results\" (a list of {\"task\", \"expected\", \"got\", \"correct\", \"error\"}) and \"history\" (earlier attempts, each with \"accepted\").\n"
        "- Only the Python standard library is available. There is no network. Nothing is remembered between tasks.\n\n"
        "KEY INSIGHT: The small model is bad at arithmetic but good at writing Python. Always have it write Python code that computes the answer, then run that code. This is far more reliable than asking for a direct answer.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
