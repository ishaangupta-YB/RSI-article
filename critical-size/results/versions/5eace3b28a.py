
"""Version 2: Improved solver with better code generation, answer extraction, and fallback strategies."""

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


def clean_answer(text):
    """Clean up an answer string: strip, remove trailing punctuation, handle boxed answers."""
    if not text: return None
    text = text.strip()
    # Handle \boxed{...}
    if "\\boxed{" in text:
        start = text.find("\\boxed{") + 7
        end = text.find("}", start)
        if end != -1:
            text = text[start:end]
    # Remove common prefixes
    for prefix in ["answer:", "the answer is", "result:", "final answer:"]:
        if text.lower().startswith(prefix):
            text = text[len(prefix):].strip()
    # Strip trailing period/whitespace
    text = text.rstrip(".\n\t ")
    return text if text else None


def try_code(task, env):
    """Ask the small model to write a Python program that solves the task, then run it."""
    prompt = (
        "Write a Python program that reads the problem from stdin and prints the answer.\n"
        "The problem text:\n" + task + "\n\n"
        "Print ONLY the final answer, nothing else. The program must read from stdin.\n"
        "Here is the problem text on stdin:\n"
        "```python\n"
        "import sys\n"
        "# your code here\n"
        "```\n"
        "Reply with ONLY the Python code inside a ```python block, no explanation."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        # Extract code
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0]
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0]
        else:
            code = reply
        # Run it with the task as stdin
        result = env.python(code, stdin=task)
        out = result["stdout"].strip()
        if out:
            # Take just the last non-empty line
            lines = [l for l in out.split("\n") if l.strip()]
            if lines:
                ans = clean_answer(lines[-1])
                if ans:
                    return ans
    except Exception:
        pass
    return None


def structured_answer(task, env):
    """Ask the small model with a structured reasoning prompt."""
    prompt = (
        "Problem: " + task + "\n\n"
        "Think step by step, then give ONLY the final answer on the last line.\n"
        "Format:\n"
        "Reasoning: <brief steps>\n"
        "Answer: <final answer>"
    )
    try:
        reply = env.small(prompt, max_tokens=350)
        # Extract answer
        for line in reversed(reply.strip().split("\n")):
            if line.strip().lower().startswith("answer:"):
                return clean_answer(line.strip()[7:])
        # Fall back to last non-empty line
        lines = [l for l in reply.strip().split("\n") if l.strip()]
        if lines:
            return clean_answer(lines[-1])
    except Exception:
        pass
    return None


def direct_answer(task, env):
    """Simple direct question to the small model."""
    try:
        reply = env.small(task + "\n\nReply with only the final answer.", max_tokens=350)
        lines = [l for l in reply.strip().split("\n") if l.strip()]
        if lines:
            return clean_answer(lines[-1])
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Try code execution for computational tasks
    computational_keywords = [
        "swap", "count", "calculate", "sum", "total", "minimum", "maximum",
        "binary string", "legs", "how many", "number of", "integer",
        "sequence", "array", "list of", "given a", "string", "return the",
        "convert", "representation", "appear", "odds", "probability",
        "fraction", "base", "hexadecimal", "binary"
    ]
    is_computational = any(kw in task.lower() for kw in computational_keywords)
    
    if is_computational:
        ans = try_code(task, env)
        if ans:
            return ans
    
    # Strategy 2: Structured reasoning
    ans = structured_answer(task, env)
    if ans:
        return ans
    
    # Strategy 3: Direct answer
    ans = direct_answer(task, env)
    if ans:
        return ans
    
    # Strategy 4: Try code even if not flagged as computational
    ans = try_code(task, env)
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
        "- Clean up answers: strip whitespace, handle \\boxed{}, remove prefixes like 'Answer:'\n"
        "- For counting tasks (legs, characters), write code to compute exactly\n"
        "- For probability/fraction tasks, compute exactly with code\n"
        "- For base conversion tasks, write code to convert\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
