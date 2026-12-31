
"""Version 3: Improved solver with better code extraction, verification, and multiple fallback strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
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


def run_python(env, code):
    """Run Python code and return stdout stripped, or None on failure."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
        return None
    except Exception:
        return None


def extract_code_from_reply(reply):
    """Extract Python code from a model reply."""
    # Try fenced code blocks first
    if "```" in reply:
        parts = reply.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("python"):
                part = part[6:].strip()
            if part and ("print" in part or "def " in part or "import " in part):
                return part
        # Try any block that looks like code
        for part in parts:
            part = part.strip()
            if part.startswith("python"):
                part = part[6:].strip()
            if part and any(kw in part for kw in ["print", "def ", "import "]):
                return part
    # Try to find lines that look like Python
    lines = reply.strip().split("\n")
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or any(kw in stripped for kw in ["print(", "def ", "import "]) or (stripped and stripped[0].isdigit()):
            if stripped and not stripped.startswith("#") and not stripped.startswith("Task"):
                code_lines.append(line)
    if code_lines:
        return "\n".join(code_lines)
    return None


def clean_answer(reply):
    """Clean up a direct answer from the model."""
    reply = reply.strip()
    # Remove common prefixes
    for prefix in ["Answer:", "answer:", "The answer is", "Answer is", "Answer: "]:
        if reply.startswith(prefix):
            reply = reply[len(prefix):].strip()
    # Remove trailing period
    if reply.endswith("."):
        reply = reply[:-1].strip()
    # Remove quotes
    if (reply.startswith('"') and reply.endswith('"')) or (reply.startswith("'") and reply.endswith("'")):
        reply = reply[1:-1].strip()
    return reply


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask the small model to write a Python program
    prompt = """Write a short Python program that solves this task and prints ONLY the final answer to stdout.
Use only the Python standard library. Do not print anything else.
Make sure your code is correct and handles edge cases.

Task:
""" + task + """

Python code:"""

    code = None
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code_from_reply(reply)
    except Exception:
        pass

    if code:
        answer = run_python(env, code)
        if answer:
            return answer

    # Strategy 2: Ask for direct answer with emphasis on accuracy
    try:
        reply = env.small(task + "\n\nThink step by step, then reply with ONLY the final answer, nothing else. No explanations.", temperature=0.0, max_tokens=150)
        answer = clean_answer(reply)
        if answer:
            return answer
    except Exception:
        pass

    # Strategy 3: Try another prompt style
    try:
        reply = env.small("Solve this problem carefully:\n" + task + "\n\nWhat is the answer?", temperature=0.0, max_tokens=150)
        answer = clean_answer(reply)
        if answer:
            return answer
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
