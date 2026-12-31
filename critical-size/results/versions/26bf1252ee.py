
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        blocks = []
        full = (FENCE + "python").join(parts)
        full = full.rsplit(FENCE, 1)[0]
        blocks.append(full)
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
        return reply.strip()


def run_code(code, env):
    """Run Python code and return stdout stripped."""
    try:
        result = env.python(code)
        return result.get("stdout", "").strip()
    except Exception:
        return ""


def clean_answer(answer):
    """Try to extract just the final answer from a potentially verbose response."""
    if not answer:
        return answer
    # Remove common prefixes
    answer = answer.strip()
    for prefix in ["The answer is ", "Answer: ", "ANSWER: ", "Result: ", "RESULT: "]:
        if answer.lower().startswith(prefix.lower()):
            answer = answer[len(prefix):].strip()
    # If it ends with a period, remove it
    if answer.endswith("."):
        answer = answer[:-1].strip()
    return answer


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask the small model to write Python that prints EXACTLY the answer
    # with emphasis on format matching
    
    prompt1 = (
        "You are a careful problem solver. Write a complete Python program that solves the task below.\n"
        "CRITICAL RULES:\n"
        "1. The program must print ONLY the final answer, nothing else. No explanations, no labels.\n"
        "2. Match the EXACT format requested in the task (e.g., if it says 'comma-separated', use commas; if it says a number, print just the number).\n"
        "3. Use standard library only.\n"
        "4. Double-check your logic before printing.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the Python code in a ```python code block."
    )
    
    prompt2 = (
        "Solve this step by step in Python. Print ONLY the final answer in the exact format requested.\n\n"
        "TASK:\n" + task + "\n\n"
        "Think carefully about each step. If the task asks for a specific format (like comma-separated values, or just a number), follow it exactly.\n"
        "Write Python code in a ```python block that prints only the answer."
    )
    
    prompt3 = (
        "Here is a task. Write a Python program that computes the answer.\n"
        "The print() statement should output ONLY the answer, formatted exactly as the task requires.\n\n"
        "TASK:\n" + task + "\n\n"
        "Be meticulous. Re-read the task to confirm the output format. Print only the answer.\n"
        "```python"
    )
    
    attempts = [
        (prompt1, 0.0),
        (prompt2, 0.3),
        (prompt3, 0.5),
    ]
    
    best_answer = ""
    for prompt, temp in attempts:
        reply = env.small(prompt, temperature=temp, max_tokens=400)
        code = extract_code(reply)
        answer = run_code(code, env)
        answer = clean_answer(answer)
        
        if answer and "error" not in answer.lower() and "traceback" not in answer.lower() and "exception" not in answer.lower():
            if not best_answer:
                best_answer = answer
            # Return early if we have a clean answer
            if len(answer) < 200:  # reasonable length
                return answer
    
    if best_answer:
        return best_answer
    
    # Last resort: ask directly
    reply = env.small(task + "\n\nReply with ONLY the final answer in the exact format requested. Nothing else.", temperature=0.0, max_tokens=100)
    return clean_answer(reply)


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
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


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    hints = ""
    if wrong:
        hints = "Mistakes to fix:\n"
        for r in wrong:
            hints += f"- Expected: '{r['expected'][:80]}', Got: '{r['got'][:80]}'\n"
        hints += "Key issues to address:\n"
        hints += "- Match the EXACT output format (commas, spaces, no extra text)\n"
        hints += "- Verify counting/logic is correct\n"
        hints += "- Print only the answer, no explanation\n"
    
    prompt = (
        "You are an agent that improves itself. Rewrite solve() to get more tasks right.\n"
        "The small model is weak at arithmetic and formatting. Strategy: have it write Python code that computes and prints the answer, then run it.\n"
        "Emphasize EXACT format matching in prompts. Clean up verbose answers.\n\n"
        + env.doc +
        "\n\nCURRENT FILE:\n" + source +
        "\n\nSCORE: " + str(report["score"]) +
        "\n\nWRONG TASKS:\n" + cases +
        "\n\n" + hints +
        "\n\nReply with the complete new file in one " + FENCE + "python block."
    )
    return extract(env.big(prompt))
