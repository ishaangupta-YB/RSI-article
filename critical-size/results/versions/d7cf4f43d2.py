
"""Version 2: more robust code extraction, better prompts, and fallbacks."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract the first valid Python code block from a reply."""
    # Try to find fenced code blocks
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        # The code is between the first ```python and the next ```
        code_part = parts[1]
        # Find the closing fence
        close_idx = code_part.find(FENCE)
        if close_idx != -1:
            code = code_part[:close_idx].strip()
        else:
            code = code_part.strip()
        if code:
            return code

    # Try generic fence
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        code = parts[1].strip()
        if code:
            return code

    # No fences - try to find code-like content
    lines = reply.strip().split("\n")
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("import ") or stripped.startswith("def ") or stripped.startswith("print(") or stripped.startswith("#") or stripped.startswith("for ") or stripped.startswith("while ") or stripped.startswith("if ") or stripped.startswith("else") or stripped.startswith("elif "):
            in_code = True
        if in_code:
            if stripped.startswith("```"):
                if code_lines:
                    break
                continue
            code_lines.append(line)
    if code_lines:
        return "\n".join(code_lines)

    return None


def clean_code(code):
    """Clean up code extracted from a model response."""
    code = code.strip()
    # Remove markdown fences
    if code.startswith("```python"):
        code = code[len("```python"):]
    if code.startswith("```"):
        code = code[len("```"):]
    if code.endswith("```"):
        code = code[:-3]
    code = code.strip()
    return code


def try_run_code(code, env):
    """Try to run code and return stdout if successful."""
    if not code:
        return None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        if stdout and not stderr:
            return stdout
        if stdout:
            # Has some output even with warnings
            return stdout
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask the small model to write a Python program
    prompt = f"""Write a Python program that solves this task and prints ONLY the final answer (a single number, word, or string - no labels, no explanation, no extra text).

Rules:
- Use only Python standard library
- Do not use input()
- Print exactly one line with the answer
- If the answer is a number, print just the number

TASK:
{task}

Write only the Python code:"""

    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    if code:
        code = clean_code(code)
        answer = try_run_code(code, env)
        if answer:
            return answer

    # Strategy 2: Try a more explicit prompt asking for the code directly
    prompt2 = f"""Solve this by writing Python code. The code must print only the answer.

TASK: {task}

Write the Python code:"""
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    if code2:
        code2 = clean_code(code2)
        answer2 = try_run_code(code2, env)
        if answer2:
            return answer2

    # Strategy 3: Fallback - ask directly for the answer
    prompt3 = f"""Answer this question. Reply with ONLY the final answer, nothing else.

{task}

Answer:"""
    answer3 = env.small(prompt3, temperature=0.0, max_tokens=100)
    answer3 = answer3.strip()
    # Try to extract just the answer from the response
    # Remove common prefixes
    for prefix in ["Answer:", "The answer is", "Answer is", "ans:"]:
        if answer3.lower().startswith(prefix.lower()):
            answer3 = answer3[len(prefix):].strip()
    return answer3


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Analyze failure patterns
    failure_patterns = []
    for r in wrong:
        task_lower = r["task"].lower()
        if any(word in task_lower for word in ["base", "convert", "binary", "hex", "octal"]):
            failure_patterns.append("base conversion")
        elif any(word in task_lower for word in ["swap", "alternating", "string"]):
            failure_patterns.append("string manipulation")
        elif any(word in task_lower for word in ["score", "points", "total", "sum", "how many"]):
            failure_patterns.append("arithmetic word problem")
        elif any(word in task_lower for word in ["colleague", "person", "friend", "how many"]):
            failure_patterns.append("logic/reasoning")
    
    pattern_hint = ""
    if failure_patterns:
        pattern_hint = "\n\nFAILURE PATTERNS OBSERVED: " + ", ".join(set(failure_patterns)) + "\nMake sure the Python code correctly handles these types of problems."

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "\n"
        "KEY INSIGHT: The small model is bad at mental arithmetic and reasoning, but decent at writing short Python programs. "
        "So solve() should ALWAYS ask the small model to write a Python program that computes the answer, then run that program with env.python(). "
        "This way, the actual computation is done by Python, not by the small model's flawed reasoning.\n"
        "\n"
        "IMPORTANT IMPROVEMENTS TO MAKE:\n"
        "1. Make sure the prompt to the small model is very clear and specific about what the program should do.\n"
        "2. The code extraction should be robust - handle various formats the model might return.\n"
        "3. If the first code attempt fails, try again with a different prompt or simpler approach.\n"
        "4. For word problems, the prompt should encourage the model to translate the problem into code step by step.\n"
        "5. For base conversion, make sure the code handles the conversion correctly.\n"
        "6. For string problems, make sure edge cases are handled.\n"
        + pattern_hint +
        "\n\nBest practices for solve():\n"
        "1. Ask the small model to write a complete Python program that prints only the answer.\n"
        "2. Run that program with env.python() and return its stdout.\n"
        "3. If the program fails or produces no output, try a second prompt with a different approach.\n"
        "4. If both code attempts fail, fall back to asking the small model directly.\n"
        "5. Make sure the prompt to the small model is clear: 'Write a Python program that prints only the final answer.'\n"
        "\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    code = extract_code(reply)
    if code:
        return code
    return source
