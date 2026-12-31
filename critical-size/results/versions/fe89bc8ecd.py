
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try the widest block first, then each block alone."""
    # Try to find code blocks
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        blocks = []
        # The widest block (join all)
        full = (FENCE + "python").join(parts)
        full = full.rsplit(FENCE, 1)[0]
        blocks.append(full)
        # Individual blocks
        for p in parts:
            blocks.append(p.split(FENCE, 1)[0])
        for b in blocks:
            b = b.strip()
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
        return blocks[0] if blocks else reply.strip()
    else:
        # No code block, maybe the reply is just code
        return reply.strip()


def run_code(code, env):
    """Run Python code and return stdout stripped."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        return stdout
    except Exception:
        return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask the small model to write a Python program that prints the answer
    attempts = [
        (
            "You are a math and logic solver. Write a complete Python program that solves the following task. "
            "The program must print ONLY the final answer (no explanation, no extra text). "
            "Use standard library only. Make sure to handle edge cases.\n\n"
            "TASK:\n" + task + "\n\n"
            "Write the Python code in a ```python code block."
        ),
        (
            "Solve this task by writing a Python program. The program should print ONLY the final answer.\n\n"
            "TASK:\n" + task + "\n\n"
            "IMPORTANT: Carefully re-read the task. Double-check your logic. Print only the answer.\n\n"
            "Write the Python code in a ```python code block."
        ),
        (
            "Here is a task. Write a careful Python program that computes the answer step by step. "
            "Print ONLY the final answer as a string.\n\n"
            "TASK:\n" + task + "\n\n"
            "Be very careful with the problem statement. Consider all constraints. Print only the answer.\n\n"
            "Write the Python code in a ```python code block."
        ),
    ]
    
    best_answer = ""
    for i, prompt in enumerate(attempts):
        reply = env.small(prompt, temperature=0.2 if i == 0 else 0.5, max_tokens=400)
        code = extract_code(reply)
        answer = run_code(code, env)
        if answer:
            # Check if the answer looks reasonable (not an error message)
            if "error" not in answer.lower() and "traceback" not in answer.lower() and "exception" not in answer.lower():
                if not best_answer:
                    best_answer = answer
                # If we got a non-empty answer on first try, use it
                if i == 0:
                    return answer
            # If previous answer was empty or bad, keep trying
            if answer and not best_answer:
                best_answer = answer
    
    # If all attempts gave something, return the last non-empty one
    if best_answer:
        return best_answer
    
    # Last resort: just ask for the answer directly
    reply = env.small(task + "\n\nReply with ONLY the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return reply.strip()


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


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Analyze what went wrong to give better hints
    hints = ""
    if wrong:
        hints = "Common mistakes to avoid:\n"
        for r in wrong:
            hints += f"- Task asked for: {r['expected'][:50]}, but got: {r['got'][:50]}\n"
        hints += "Make sure the Python code correctly implements the logic. Test edge cases mentally.\n"
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\n" + hints
        + "\n\nKey improvement strategy: The small model is bad at mental math. Instead, have it write Python code that computes the answer, then run that code with env.python(). Make sure the code is correct by having the model think carefully about the algorithm. Try multiple prompts if the first attempt fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
