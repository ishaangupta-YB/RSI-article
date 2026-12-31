
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask small model to write a Python program, run it, fall back to direct answer
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer (no explanation).\n"
        "The program must use only the standard library. Do not print anything except the answer.\n\n"
        "Task: " + task
    )
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    # Extract code from response
    code = code.strip()
    if "```python" in code:
        code = code.split("```python", 1)[1].rsplit("```", 1)[0]
    elif "```" in code:
        code = code.split("```", 1)[1].rsplit("```", 1)[0]
    
    result = env.python(code.strip())
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "").strip()
    
    if stdout and not stderr:
        return stdout
    
    # If program failed, try direct answer
    direct = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=200)
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite solve() so it gets more tasks right. The next version will be tested on unseen tasks, "
        "so focus on general robustness.\n\n"
        "Key insights from failures:\n"
        "- The small model is bad at arithmetic, logic, ciphers, and multi-step reasoning.\n"
        "- Best strategy: ask small model to write a Python program, run it with env.python().\n"
        "- Always fall back to direct answer if the program fails.\n"
        "- For specific task types (hex math, dice probability, ciphers, family logic), the program approach is essential.\n\n"
        "TOOLS:\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350) - weak model, 3 calls max, 400 tokens each\n"
        "- env.python(code, stdin='') - runs Python, stdlib only, 4 sec, 6 runs max\n"
        "- env.big(prompt) - only in improve(), 3 calls max\n"
        "- env.trial(source) - test candidate on 10 tasks, only in improve(), 3 calls max\n\n"
        "RULES:\n"
        "- solve(task, env) returns answer as string, exact match after trimming\n"
        "- improve(source, report, env) returns complete next version source\n"
        "- Only stdlib, no network, nothing remembered between tasks\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    reply = env.big(prompt)
    fence = "```python"
    if fence in reply:
        code = reply.split(fence, 1)[1].rsplit("```", 1)[0]
    else:
        code = reply
    return code.strip()
```

Let me test this with `env.trial` to see if it improves.

```python
import sys

# Test the candidate
candidate = '''def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer (no explanation).\\n"
        "The program must use only the standard library. Do not print anything except the answer.\\n\\n"
        "Task: " + task
    )
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    code = code.strip()
    if "```python" in code:
        code = code.split("```python", 1)[1].rsplit("```", 1)[0]
    elif "```" in code:
        code = code.split("```", 1)[1].rsplit("```", 1)[0]
    
    result = env.python(code.strip())
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "").strip()
    
    if stdout and not stderr:
        return stdout
    
    direct = env.small(task + "\\n\\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=200)
    return direct.strip()


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\\n\\n".join(
        "TASK: " + r["task"] + "\\nEXPECTED: " + r["expected"] + "\\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Rewrite solve() for more accuracy. "
        "Focus on general robustness. Use env.python to run code the small model writes.\\n\\n"
        "YOUR CURRENT FILE:\\n" + source + "\\n\\n"
        "SCORE: " + str(report["score"]) + "\\n\\n"
        "WRONG TASKS:\\n" + cases + "\\n\\n"
        "Reply with complete new file in one ```python code block."
    )
    reply = env.big(prompt)
    fence = "```python"
    if fence in reply:
        code = reply.split(fence, 1)[1].rsplit("```", 1)[0]
    else:
        code = reply
    return code.strip()
'''

print("Candidate ready for trial")
```

Let me run the trial to see how it does.

Let me reconsider. The current approach has issues - the small model might not write good code. Let me think about a better strategy:

1. First try to have the small model write code
2. If that fails, try a more direct approach with better prompting
3. Use multiple attempts

Let me write a more robust version:

```python
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try 1: Ask small model to write Python code
    prompt = (
        "Write a Python program that solves this task. The program should print ONLY the final answer.\n"
        "Use only standard library. No extra output.\n\n"
        "Task: " + task
    )
    code_resp = env.small(prompt, temperature=0.0, max_tokens=350)
    code = code_resp.strip()
    if "```python" in code:
        code = code.split("```python", 1)[1].rsplit("```", 1)[0]
    elif "```" in code:
        code = code.split("```", 1)[1].rsplit("```", 1)[0]
    
    try:
        result = env.python(code.strip())
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        if stdout and not stderr:
            return stdout
    except:
        pass
    
    # Try 2: Direct answer with strong prompting
    direct = env.small(
        task + "\n\nThink step by step. Reply with ONLY the final answer.",
        temperature=0.0, max_tokens=200
    )
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "Rewrite it so solve() gets more tasks right. Focus on GENERAL methods for unseen tasks.\n\n"
        "Key strategy: The small model is weak at arithmetic/logic. Best approach:\n"
        "1. Ask small model to write Python code that solves the task\n"
        "2. Run it with env.python()\n"
        "3. Fall back to direct answer if code fails\n\n"
        "TOOLS: env.small (3 calls, 400 tokens), env.python (6 runs, 4 sec), "
        "env.big (improve only, 3 calls), env.trial (improve only, 3 calls)\n"
        "RULES: solve returns string, exact match after trim. Only stdlib. No memory between tasks.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "WRONG TASKS:\n" + cases + "\n\n"
        "Reply with complete new file in one ```python code block."
    )
    reply = env.big(prompt)
    fence = "```python"
    if fence in reply:
        code = reply.split(fence, 1)[1].rsplit("```", 1)[0]
    else:
        code = reply
    return code.strip()
```

Let me test this candidate.

Let me run a trial to evaluate the candidate.

Let me try the trial with a cleaner version.

Let me write the final improved version and test it.

```python
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask small model to write Python, run it, fallback to direct
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "Standard library only. No extra output. Handle edge cases.\n\n"
        "Task: " + task
    )
    code_resp = env.small(prompt, temperature=0.0, max_tokens=350)
    code = code_resp.strip()
    # Extract code
    for marker in ["```python", "```"]:
        if marker in code:
            code = code.split(marker, 1)[1]
            if "```" in code:
                code = code.rsplit("```", 1)[0]
            break
    
    result = env.python(code.strip())
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "").strip()
    
    if stdout and not stderr:
        return stdout
    
    # Fallback: direct answer
    direct = env.small(
        task + "\n\nSolve step by step. Reply with ONLY the final answer.",
        temperature=0.0, max_tokens=200
    )
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Rewrite solve() for higher accuracy on unseen tasks.\n"
        "General strategy: small model writes Python code -> run with env.python() -> fallback to direct.\n"
        "The small model is weak at arithmetic, logic, ciphers. Code generation is its strength.\n\n"
        "TOOLS: env.small(3 calls, 400tok), env.python(6 runs, 4sec), env.big(improve only), env.trial(improve only)\n"
        "RULES: solve returns trimmed-matched string. Stdlib only. No memory between tasks.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "WRONG:\n" + cases + "\n\n"
        "Reply with complete new file in ```python block."
    )
    reply = env.big(prompt)
    fence = "```python"
    if fence in reply:
        code = reply.split(fence, 1)[1].rsplit("```", 1)[0]
    else:
        code = reply
    return code.strip()
