
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without language tag
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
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
    # Strategy: use the small model to write a Python program that solves the task,
    # then execute it. If that fails, fall back to asking the small model directly.
    
    # First, try to get the small model to write a solution program
    prompt = (
        "You are a helpful assistant. Write a Python program that solves the following task. "
        "The program should print only the final answer (no extra text).\n\n"
        "Task: " + task + "\n\n"
        "Write the Python program:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code from the reply
    code = None
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0].strip()
    elif FENCE in reply:
        parts = reply.split(FENCE)[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0].strip()
    
    if code is None:
        # No code block found, try to use the whole reply as code if it looks like code
        if "def " in reply or "print(" in reply or "import " in reply:
            code = reply.strip()
    
    if code:
        # Try to execute the code
        result = env.python(code)
        if "stdout" in result and result["stdout"].strip():
            answer = result["stdout"].strip()
            # If there's an error, check if we still got output
            if "stderr" in result and result["stderr"].strip():
                # There was an error, but we might have partial output
                # Let's fall through to try another approach
                pass
            else:
                return answer
    
    # Second attempt: ask the small model more directly for just the answer
    prompt2 = (
        "Solve this task. Reply with ONLY the final answer, no explanation.\n\n"
        "Task: " + task
    )
    answer = env.small(prompt2, temperature=0.0, max_tokens=100)
    return answer.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Analyze what went wrong to guide the improvement
    failure_analysis = ""
    if wrong:
        failure_analysis = "Analyze these failures and improve the solve() method to handle them better:\n" + cases
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin=\"\") runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version. report has \"score\" (0 to 1), \"results\" (a list of {\"task\", \"expected\", \"got\", \"correct\", \"error\"}) and \"history\" (earlier attempts, each with \"accepted\").\n"
        "- Only the Python standard library is available. There is no network. Nothing is remembered between tasks.\n\n"
        "KEY INSIGHT: The small model is weak at mental arithmetic but decent at writing Python. "
        "So the best strategy is to have the small model write a Python program that computes the answer, "
        "then execute that program with env.python(). This handles math, base conversion, bit counting, etc. reliably.\n\n"
        + failure_analysis + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)
