
"""Version 1: Improve solve() to use Python for computation and better prompting."""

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try to get a direct answer from the small model
    direct = env.small(task + "\n\nReply with only the final answer, no explanation.")
    direct = direct.strip()
    
    # Try to verify or compute using Python
    # Check if the task involves computation
    task_lower = task.lower()
    
    # For mathematical/computational tasks, use Python to verify
    if any(kw in task_lower for kw in ['bit', 'binary', 'hex', 'decrypt', 'cipher', 'how many', 'calculate', 'compute', 'sum', 'product', 'value', 'result', 'answer']):
        # Ask the small model to write Python code to solve it
        code_prompt = task + """

Write a Python program that solves this problem and prints the final answer.
The program should print only the answer, nothing else.
Use print() to output the answer."""
        code_reply = env.small(code_prompt, max_tokens=350)
        
        # Extract Python code from the reply
        code = extract_code(code_reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    # Clean up the answer
                    answer = clean_answer(stdout, task)
                    if answer:
                        return answer
            except Exception:
                pass
    
    # Fallback: return the direct answer
    return clean_answer(direct, task)


def extract_code(reply):
    """Extract Python code from a reply."""
    # Try to find code in fences
    fence = "```"
    if fence in reply:
        parts = reply.split(fence)
        for i, part in enumerate(parts):
            if "python" in part.lower() and i < len(parts) - 1:
                return parts[i + 1].strip()
            elif "print(" in part:
                return part.strip()
    
    # If no fence, look for lines with print
    lines = reply.split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        if "print(" in line or "import " in line or "def " in line or line.strip().startswith('#'):
            in_code = True
        if in_code:
            code_lines.append(line)
    if code_lines:
        return '\n'.join(code_lines)
    
    return None


def clean_answer(answer, task):
    """Clean up the answer to match expected format."""
    answer = answer.strip()
    if not answer:
        return ""
    
    # Remove common prefixes/suffixes
    for prefix in ["Answer:", "answer:", "The answer is", "The answer is:", "Final answer:"]:
        if answer.startswith(prefix):
            answer = answer[len(prefix):].strip()
    
    # Remove trailing periods
    if answer.endswith('.'):
        answer = answer[:-1].strip()
    
    # For hex answers, ensure proper format
    if answer.startswith("0x") or answer.startswith("-0x"):
        # Keep as is
        pass
    elif answer.lower().startswith("0x"):
        pass
    
    return answer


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
        + "\n\nKey improvements to make:\n"
        "1. Use env.python() for all computational tasks (math, bit counting, hex arithmetic, ciphers)\n"
        "2. Ask the small model to write Python code that solves the problem\n"
        "3. Run that code with env.python() and use the output as the answer\n"
        "4. For non-computational tasks, use the small model's direct answer\n"
        "5. Handle edge cases like negative numbers, hex formats, etc.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
