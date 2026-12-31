
"""Version 2: Improved extraction, better prompts, and smarter strategy selection."""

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
    """Extract a clean final answer from model output."""
    if not text:
        return None
    text = text.strip()
    # Remove common prefixes
    for prefix in ["Answer:", "answer:", "ANSWER:", "Final answer:", "The answer is"]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    # Take last non-empty line
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not lines:
        return None
    last = lines[-1]
    # Remove trailing punctuation if it's not part of the answer
    return last if last else None


def try_code(task, env):
    """Ask the small model to write a Python program that solves the task, then run it."""
    prompt = (
        "Problem:\n" + task + "\n\n"
        "Write a complete Python program that reads the problem from stdin and prints ONLY the final answer.\n"
        "The program must:\n"
        "1. Read all input from stdin\n"
        "2. Parse the problem\n"
        "3. Compute the answer\n"
        "4. Print ONLY the answer, nothing else\n\n"
        "Reply with ONLY the Python code inside a ```python block."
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
        if out:
            lines = [l.strip() for l in out.split("\n") if l.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass
    return None


def structured_answer(task, env):
    """Ask the small model with a structured reasoning prompt."""
    prompt = (
        "Problem:\n" + task + "\n\n"
        "Think step by step to solve this. Then provide ONLY the final answer.\n\n"
        "Format your response as:\n"
        "Reasoning: <your step-by-step thinking>\n"
        "Answer: <just the final answer, nothing else>"
    )
    try:
        reply = env.small(prompt, max_tokens=350)
        for line in reversed(reply.strip().split("\n")):
            if line.strip().lower().startswith("answer:"):
                return line.strip()[7:].strip()
        lines = [l.strip() for l in reply.strip().split("\n") if l.strip()]
        if lines:
            return lines[-1]
    except Exception:
        pass
    return None


def direct_answer(task, env):
    """Simple direct question to the small model."""
    try:
        return env.small(task + "\n\nProvide ONLY the final answer, nothing else.", max_tokens=350).strip()
    except Exception:
        return None


def detect_task_type(task):
    """Detect what kind of task this is to choose the best strategy."""
    t = task.lower()
    
    # Code-friendly tasks (computational, parsing, transformations)
    if any(kw in t for kw in ["convert", "calculate", "count", "sum", "reverse", "spell", 
                               "backward", "cipher", "decrypt", "encrypt", "base-", "legs",
                               "probability", "how many", "number of"]):
        return "code"
    
    # Relationship/logic tasks
    if any(kw in t for kw in ["what is", "relationship", "who is", "to patricia", "to willow"]):
        return "logic"
    
    # Default: try code first, then reasoning
    return "mixed"


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_type = detect_task_type(task)
    
    if task_type == "code":
        # Try code execution first for computational tasks
        ans = try_code(task, env)
        if ans:
            return ans
        ans = structured_answer(task, env)
        if ans:
            return ans
        return direct_answer(task, env) or ""
    
    elif task_type == "logic":
        # Try structured reasoning first for logic tasks
        ans = structured_answer(task, env)
        if ans:
            return ans
        ans = try_code(task, env)
        if ans:
            return ans
        return direct_answer(task, env) or ""
    
    else:
        # Mixed: try code first, then reasoning, then direct
        ans = try_code(task, env)
        if ans:
            return ans
        ans = structured_answer(task, env)
        if ans:
            return ans
        return direct_answer(task, env) or ""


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
        "- Clean up answers by removing prefixes like 'Answer:'\n"
        "- Detect task type to choose the best strategy\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
