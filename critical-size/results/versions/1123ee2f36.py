
"""Version 1: Self-improving agent with Python-based solving for math/logic tasks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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
    # First, try to use the small model to identify the type of task
    # and generate a Python solution
    prompt = f"""You are a helpful assistant that solves tasks by writing Python code.

Given the following task, write a complete Python program that computes the answer.
The program should print only the final answer (no extra text).

Task: {task}

Write the Python code. It should be self-contained and use only the standard library."""

    response = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract the Python code from the response
    code = extract_code(response)
    
    if code:
        # Try running the code
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Fallback: ask the small model directly
    direct_prompt = f"""Solve this problem. Reply with only the final answer, nothing else.

{task}"""
    return env.small(direct_prompt, temperature=0.0, max_tokens=100)


def extract_code(response):
    """Extract Python code from a response."""
    # Try to find code in backticks
    import re
    
    # Look for ```python ... ``` blocks
    pattern = r'```python\s*(.*?)```'
    matches = re.findall(pattern, response, re.DOTALL)
    if matches:
        return matches[0].strip()
    
    # Look for ``` ... ``` blocks
    pattern = r'```\s*(.*?)```'
    matches = re.findall(pattern, response, re.DOTALL)
    if matches:
        return matches[0].strip()
    
    # If the whole response looks like code, return it
    stripped = response.strip()
    if stripped.startswith("def ") or stripped.startswith("import ") or stripped.startswith("from ") or stripped.startswith("#"):
        return stripped
    
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = f"""You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.
The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.
You may also change improve(), which writes the version after that. Keep both functions and their arguments.

TOOLS (the env object)
- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.
- env.python(code, stdin="") runs a Python program and returns {{"stdout": ..., "stderr": ...}}. Standard library only, 4 seconds, at most 6 runs per task.
- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.
- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.
- env.doc is this text.

RULES
- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.
- improve(source, report, env) returns the complete source code of the next version. report has "score" (0 to 1), "results" (a list of {{"task", "expected", "got", "correct", "error"}}) and "history" (earlier attempts, each with "accepted").
- Only the Python standard library is available. There is no network. Nothing is remembered between tasks.

YOUR CURRENT FILE:
{source}

YOUR SCORE: {report['score']}

SOME TASKS YOU GOT WRONG:
{cases}

Key insights from the failures:
1. For bit manipulation and arithmetic tasks, the small model's direct answers are unreliable. Use Python code execution instead.
2. For counting problems (bits, legs, etc.), generate Python code that computes the answer.
3. For probability/combinatorics, use Python to compute exact fractions.
4. Always prefer running Python code over asking the small model to compute directly.

Reply with the complete new file in one {FENCE}python code block."""

    return extract(env.big(prompt))
