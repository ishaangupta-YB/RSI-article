
"""Version 1: Use the small model to write a Python program for each task, run it, and extract the answer."""

FENCE = "`" * 3


def extract_code(reply):
    """Find the Python code in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        parts = reply.split(FENCE)
        if len(parts) < 2:
            return reply.strip()
    blocks = []
    for p in parts[1:]:
        if FENCE in p:
            blocks.append(p.split(FENCE, 1)[0])
        else:
            blocks.append(p)
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "code.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip() if blocks else reply.strip()


def extract_number(text):
    """Extract a number or fraction from text."""
    import re
    text = text.strip()
    # Look for fractions like a/b
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m:
        return m.group(0)
    # Look for hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    # Look for binary
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    # Look for a plain number
    m = re.search(r'-?\d+', text)
    if m:
        return m.group(0)
    return text


def solve(task, env):
    """Answer one task by asking the small model to write a Python program, running it, and extracting the answer."""
    prompt = (
        "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
        "The program should print ONLY the final answer, with no extra text, no labels, no explanation. "
        "If the answer is a number, print just the number. If it's a fraction, print it as numerator/denominator. "
        "If it's hex, print it with the 0x prefix. Do not print anything else.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python program in a ```python code block. The program must use only the standard library."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout and result.get("stderr", "") == "":
            return extract_number(stdout)
        elif stdout:
            # Even with stderr, if there's stdout, try to use it
            return extract_number(stdout)
    except Exception:
        pass
    
    # Fallback: ask the small model directly for the answer
    reply2 = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return extract_number(reply2)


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
        "- env.python(code, stdin='') runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\n\n"
        "IMPORTANT STRATEGY: The small model is bad at mental math but good at writing Python. So solve() should ask the small model to write a Python program that computes the answer, then run that program with env.python() and extract the answer from stdout. This is much more reliable than asking the small model to compute answers directly.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
