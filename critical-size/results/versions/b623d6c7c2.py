
"""Version 2: Improved multi-strategy solver with better code execution and format handling."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def clean_output(out):
    """Extract the meaningful answer from program output."""
    if not out:
        return None
    lines = [l.strip() for l in out.split("\n") if l.strip()]
    if not lines:
        return None
    # If multiple lines, take the last non-empty one
    return lines[-1]


def try_code(task, env):
    """Ask the small model to write a Python program, then run it."""
    prompt = (
        "Write a Python program that solves this problem. Read the problem from stdin, "
        "compute the answer, and print ONLY the final answer.\n\n"
        "Problem:\n" + task + "\n\n"
        "Requirements:\n"
        "- Print ONLY the final answer, no extra text\n"
        "- Match the format expected (hex, decimal, string, etc.)\n"
        "- Handle all edge cases\n\n"
        "Reply with ONLY the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0]
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0]
        else:
            code = reply
        
        result = env.python(code, stdin=task)
        out = result["stdout"].strip()
        if out and not result["stderr"].strip():
            return clean_output(out)
    except Exception:
        pass
    return None


def structured_answer(task, env):
    """Ask with structured reasoning, extract answer carefully."""
    prompt = (
        "Problem:\n" + task + "\n\n"
        "Think step by step. Give ONLY the final answer on the last line.\n"
        "Format:\n"
        "Reasoning: <brief steps>\n"
        "Answer: <final answer>"
    )
    try:
        reply = env.small(prompt, max_tokens=350)
        # Look for Answer: line
        for line in reversed(reply.strip().split("\n")):
            line = line.strip()
            if line.lower().startswith("answer:"):
                ans = line[7:].strip()
                if ans:
                    return ans
        # Fall back to last non-empty line
        lines = [l.strip() for l in reply.strip().split("\n") if l.strip()]
        if lines:
            last = lines[-1]
            # Remove common prefixes
            for prefix in ["answer:", "the answer is", "result:"]:
                if last.lower().startswith(prefix):
                    last = last[len(prefix):].strip()
            if last:
                return last
    except Exception:
        pass
    return None


def direct_answer(task, env):
    """Simple direct question."""
    try:
        return env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()
    
    # Detect task type
    wants_hex = "hex" in task_lower or "0x" in task
    wants_backward = "backward" in task_lower or "reverse" in task_lower
    is_computational = any(kw in task_lower for kw in [
        "calculate", "sum", "total", "minimum", "maximum", "count",
        "how many", "number of", "convert", "swap", "legs", "binary",
        "base-", "hexadecimal", ">>", "<<", "0x"
    ])
    
    # Special case: word reversal
    if wants_backward:
        # Extract the word to reverse
        import re
        # Try to find the word after "backward" or in the task
        words = re.findall(r'\b[a-z]+\b', task)
        # Look for a word that's not common English
        target = None
        for w in words:
            if len(w) > 3 and w not in ['backward', 'reverse', 'example', 'spell', 'word']:
                target = w
                break
        if target:
            return target[::-1]
    
    # Strategy 1: Code execution for computational tasks
    if is_computational:
        ans = try_code(task, env)
        if ans:
            # Format check for hex
            if wants_hex and not ans.startswith("0x") and not ans.startswith("-0x"):
                try:
                    val = int(ans)
                    ans = hex(val) if val >= 0 else "-" + hex(-val)[2:]
                except:
                    pass
            return ans
    
    # Strategy 2: Structured reasoning
    ans = structured_answer(task, env)
    if ans:
        if wants_hex and not ans.startswith("0x") and not ans.startswith("-0x"):
            try:
                val = int(ans)
                ans = hex(val) if val >= 0 else "-" + hex(-val)[2:]
            except:
                pass
        return ans
    
    # Strategy 3: Direct answer
    ans = direct_answer(task, env)
    if ans:
        return ans
    
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) + 
        ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nHISTORY:\n" + str(report.get("history", "")) +
        "\n\nKEY INSIGHTS:\n"
        "- The small model is unreliable at mental arithmetic and spelling\n"
        "- Use env.python() to compute answers programmatically whenever possible\n"
        "- For logic/word problems, use structured Chain-of-Thought prompting\n"
        "- Try multiple strategies and pick the best answer\n"
        "- Ask the small model to WRITE code that solves the problem, then execute it\n"
        "- Match the output format exactly (hex vs decimal, etc.)\n"
        "- For simple transformations (reverse, etc.), do them directly in Python\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
