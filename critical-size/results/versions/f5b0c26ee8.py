
"""Version 2: Better prompting, multiple strategies, and verification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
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
    if blocks:
        return blocks[0]
    raise ValueError("no valid file found")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask small model to write Python code with very specific guidance
    prompt1 = (
        "Write a Python program that solves this task. Print ONLY the final answer, nothing else.\n"
        "Rules:\n"
        "- Use only standard library\n"
        "- For probabilities, compute exact fractions or decimals as appropriate\n"
        "- For ciphers, implement the decryption algorithm correctly\n"
        "- For base conversion, actually convert the number\n"
        "- Test your logic mentally before writing\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the complete Python code that prints only the answer:"
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=350)
    code1 = extract_code(reply1)
    
    if code1:
        result1 = run_python(code1, env)
        if result1:
            # Verify it looks reasonable
            if is_plausible_answer(result1, task):
                return result1
    
    # Strategy 2: More direct approach with step-by-step reasoning requested
    prompt2 = (
        "Solve this step by step, then write Python code to compute the final answer.\n"
        "Think carefully about what the task is asking.\n\n"
        "TASK:\n" + task + "\n\n"
        "First explain your approach in 1-2 sentences, then write Python code that prints only the final answer:"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = run_python(code2, env)
        if result2:
            if is_plausible_answer(result2, task):
                return result2
    
    # Strategy 3: Ask directly for the answer
    prompt3 = (
        "Answer this question directly. Give only the final answer, no explanation.\n\n"
        "TASK:\n" + task + "\n\n"
        "Answer:"
    )
    
    answer3 = env.small(prompt3, temperature=0.0, max_tokens=150)
    answer3 = answer3.strip()
    
    if answer3 and is_plausible_answer(answer3, task):
        return answer3
    
    # Last resort: return whatever we have
    if result1:
        return result1
    if result2:
        return result2
    return answer3


def run_python(code, env):
    """Run Python code and return stdout if it works."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        if stdout and not stderr:
            return stdout
        elif stdout:
            return stdout
    except Exception:
        pass
    return None


def is_plausible_answer(answer, task):
    """Check if an answer looks reasonable for the task."""
    if not answer or len(answer) == 0:
        return False
    # Reject obvious garbage
    if len(answer) > 500:
        return False
    # For numeric answers, check they look like numbers
    task_lower = task.lower()
    if any(word in task_lower for word in ["probability", "odds", "fraction", "base", "convert", "dice"]):
        # Should be a number or fraction
        if not any(c.isdigit() for c in answer):
            return False
        # Reject if it's just the input echoed
        if len(answer) > 30 and not any(op in answer for op in ["/", ".", " "]):
            # Might be a long number, could be base conversion result
            pass
    return True


def extract_code(reply):
    """Extract Python code from a model reply."""
    # Try to find code in a fence
    if FENCE in reply:
        parts = reply.split(FENCE)
        for part in parts:
            part = part.strip()
            if part.startswith("python"):
                part = part[6:].strip()
            if "def " in part or "print(" in part or "import " in part:
                return part
        for part in parts:
            part = part.strip()
            if len(part) > 10 and ("print(" in part or "def " in part):
                return part
    
    # If no fence, check if the whole reply looks like Python
    if "print(" in reply or "def " in reply:
        # Try to extract just the code portion
        lines = reply.strip().split("\n")
        code_lines = []
        in_code = False
        for line in lines:
            if "print(" in line or "def " in line or "import " in line or "for " in line or "if " in line or "=" in line:
                in_code = True
            if in_code:
                code_lines.append(line)
        if code_lines:
            return "\n".join(code_lines)
        return reply.strip()
    
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    analysis_prompt = (
        "Analyze these task failures for a self-improving agent. The agent uses a small LLM to write Python code.\n"
        "Key issues to consider:\n"
        "- Does the small model understand the task?\n"
        "- Is the Python code correct?\n"
        "- Is the answer format right?\n"
        "- What prompting changes would help?\n\n"
        "FAILURES:\n" + cases + "\n\n"
        "Give 3 specific improvements to the solve() function."
    )
    
    analysis = env.big(analysis_prompt)
    
    prompt = (
        "You are an agent that improves itself. Rewrite your program so solve() gets more tasks right.\n"
        "Improve the general method, not just these specific tasks.\n\n"
        + env.doc + "\n\nCURRENT FILE:\n" + source
        + "\n\nSCORE: " + str(report["score"]) + "\n\nFAILURES:\n" + cases
        + "\n\nANALYSIS:\n" + analysis
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
