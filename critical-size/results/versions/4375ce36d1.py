
"""Version 1: Use the small model to write a Python program, run it, and use its output."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying to find a code block."""
    # Try to find ```python blocks
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        # Get the first block after ```python
        block = parts[1].split(FENCE, 1)[0]
        return block.strip()
    # Try ``` blocks
    parts = reply.split(FENCE)
    if len(parts) > 1:
        return parts[1].strip()
    # No code block found, return the whole thing
    return reply.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: Ask the small model to write a Python program that solves the task,
    # then run that program and use its output.
    
    prompt = (
        "You are a helpful assistant. Read the task below and write a complete, self-contained Python program "
        "that computes the answer and prints ONLY the final answer to stdout (no extra text, no labels).\n"
        "The program should use only the Python standard library.\n"
        "Do not print anything else.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the Python program in a ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract the code
    code = extract_code(reply)
    
    # Clean up: remove any markdown fences if they slipped in
    code = code.strip()
    if code.startswith(FENCE):
        code = code[len(FENCE):]
        if code.startswith("python"):
            code = code[6:]
    if code.endswith(FENCE):
        code = code[:-len(FENCE)]
    code = code.strip()
    
    # Run the code
    result = env.python(code)
    
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "")
    
    if stdout:
        return stdout
    
    # If the program failed, try asking the small model directly for the answer
    direct_prompt = task + "\n\nReply with only the final answer."
    return env.small(direct_prompt, temperature=0.0, max_tokens=100).strip()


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
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. "
        "solve() must use this model. At most 3 calls per task, at most 400 tokens each. "
        "It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin=\"\") runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. "
        "Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. "
        "Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report. "
        "Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. There is no network. Nothing is remembered between tasks.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Key insight: The small model is bad at arithmetic but good at writing Python code. "
        "The strategy should be: ask the small model to write a Python program that solves the task, "
        "run it with env.python(), and use the stdout as the answer. "
        "If the program fails or produces no output, fall back to asking the small model directly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    
    # Extract the new source code
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        new_source = parts[1].split(FENCE, 1)[0].strip()
    else:
        parts = reply.split(FENCE)
        if len(parts) > 1:
            new_source = parts[1].strip()
        else:
            new_source = reply.strip()
    
    # Validate: make sure it has solve and improve
    try:
        compile(new_source, "agent.py", "exec")
        if "def solve" not in new_source or "def improve" not in new_source:
            # Fall back to current source if the new one is invalid
            return source
    except (SyntaxError, ValueError):
        return source
    
    return new_source
