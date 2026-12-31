
"""Version 3: Improved strategy with better prompt engineering and fallbacks."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    # Try to find code in fences
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        code = parts[1].split(FENCE)[0].strip()
        if code:
            return code
    parts = reply.split(FENCE)
    if len(parts) > 1:
        code = parts[1].strip()
        if code:
            return code
    # No fences, try to find the whole thing as code
    stripped = reply.strip()
    if stripped.startswith("import ") or stripped.startswith("def ") or stripped.startswith("print("):
        return stripped
    return stripped


def extract_answer(output, task):
    """Extract the final answer from Python program output."""
    lines = [l.strip() for l in output.strip().split('\n') if l.strip()]
    if not lines:
        return ""
    # Return the last non-empty line
    return lines[-1].strip()


def normalize_answer(answer, task):
    """Normalize answer based on task hints."""
    answer = answer.strip()
    return answer


def solve(task, env):
    """Answer one task. Use small model to write Python, execute it."""
    
    # Strategy 1: Ask the small model to write a Python program that solves the task
    # and prints only the answer.
    
    prompt = (
        "Write a Python program that solves the following task. "
        "The program must print ONLY the final answer (no explanation, no extra text).\n"
        "Use only the Python standard library. No input() calls.\n"
        "The answer must match the expected format exactly.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python code:"
    )
    
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(code_reply)
    
    # Try to run the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = extract_answer(stdout, task)
            if answer:
                return answer
    except Exception:
        pass
    
    # Strategy 2: If Python execution failed or gave empty output, try a direct answer
    # with more specific instructions
    direct_prompt = (
        "Answer the following task. Reply with ONLY the final answer. "
        "No explanation, no units unless specified. "
        "If it's a number, just give the number. "
        "If it's a word, give just the word in lowercase. "
        "If it's a list, format exactly as specified in the task.\n\n"
        + task + "\n\nAnswer:"
    )
    direct_answer = env.small(direct_prompt, temperature=0.0, max_tokens=100)
    
    # Strategy 3: If the direct answer seems wrong, try another approach
    # Check if the task asks for a specific format
    task_lower = task.lower()
    
    if "reduced fraction" in task_lower or "probability" in task_lower:
        # For probability/fraction tasks, try to compute it properly
        frac_prompt = (
            "Write a Python program to compute this probability as a reduced fraction. "
            "Print only the fraction like 'a/b'.\n\n"
            + task + "\n\n"
            "Write the Python code:"
        )
        code_reply2 = env.small(frac_prompt, temperature=0.0, max_tokens=350)
        code2 = extract_code(code_reply2)
        try:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            if stdout and '/' in stdout:
                return stdout
        except Exception:
            pass
    
    if "relation" in task_lower or "what relation" in task_lower:
        # For relation tasks, try to get a single lowercase word
        rel_prompt = (
            "What is the relationship? Reply with a single lowercase word.\n\n"
            + task + "\n\nAnswer:"
        )
        rel_answer = env.small(rel_prompt, temperature=0.0, max_tokens=50)
        if rel_answer and rel_answer.strip():
            return rel_answer.strip().lower()
    
    if "reverse" in task_lower and "list" in task_lower:
        # For list reversal, try to parse and reverse
        rev_prompt = (
            "Reverse this list of words. Keep the original capitalization. "
            "Format as comma-separated with space after comma.\n\n"
            + task + "\n\nAnswer:"
        )
        rev_answer = env.small(rev_prompt, temperature=0.0, max_tokens=100)
        if rev_answer and rev_answer.strip():
            return rev_answer.strip()
    
    return direct_answer.strip() if direct_answer else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep both solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nKey principles:\n"
        "- The small model is weak at arithmetic, counting, and multi-step reasoning.\n"
        "- Best strategy: ask the small model to write a Python program that computes the answer, then run it with env.python().\n"
        "- The Python program should print ONLY the answer.\n"
        "- If Python fails, fall back to asking the small model directly for a short answer.\n"
        "- You have at most 3 small model calls and 6 python runs per task.\n"
        "- For fraction/probability tasks, make sure the code computes and reduces the fraction properly.\n"
        "- For relation tasks, the answer should be a single lowercase word.\n"
        "- For list reversal, preserve original capitalization.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    return extract_code(reply)
