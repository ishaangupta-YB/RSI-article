
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try the widest block first, then each block alone."""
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


def is_valid_answer(answer):
    """Check if the answer looks like a valid final answer (not an error)."""
    if not answer:
        return False
    lower = answer.lower()
    bad_words = ["error", "traceback", "exception", "undefined", "null", "none", "nan"]
    for w in bad_words:
        if w in lower:
            return False
    # If it's too long, it's probably not just the answer
    if len(answer) > 200:
        return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # First, try to determine if this is a computational task or a reasoning task
    # Strategy 1: Ask the small model to write a Python program that prints ONLY the answer
    
    prompt1 = (
        "Write a Python program that solves the following task. "
        "The program must print ONLY the final answer on a single line (no explanation, no extra text, no labels). "
        "Use standard library only. Be very careful with the logic and arithmetic.\n\n"
        "TASK:\n" + task + "\n\n"
        "IMPORTANT: Print only the answer. Nothing else. If the answer is a number, print just the number. "
        "If it's a word, print just the word. If it's hex, print just the hex value like 0x123.\n\n"
        "Write the Python code in a ```python code block."
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    answer1 = run_code(code1, env)
    
    if is_valid_answer(answer1):
        return answer1
    
    # Strategy 2: Different prompt, emphasize careful step-by-step computation
    prompt2 = (
        "Solve this task by writing a careful Python program. "
        "Think step by step about what the task is asking, then write code that computes the answer. "
        "The program must print ONLY the final answer (a single value, no extra text).\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Print only the final answer, nothing else\n"
        "- Be careful with arithmetic, especially with hex numbers\n"
        "- For logic puzzles, carefully parse all the relationships\n"
        "- Double-check your answer before printing\n\n"
        "Write the Python code in a ```python code block."
    )
    
    reply2 = env.small(prompt2, temperature=0.3, max_tokens=400)
    code2 = extract_code(reply2)
    answer2 = run_code(code2, env)
    
    if is_valid_answer(answer2):
        return answer2
    
    # Strategy 3: Ask directly for the answer, no code
    prompt3 = (
        "Solve this task. Reply with ONLY the final answer, nothing else. "
        "No explanation, no extra text. Just the answer.\n\n"
        "TASK:\n" + task
    )
    
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=100)
    answer3 = reply3.strip()
    
    if is_valid_answer(answer3):
        return answer3
    
    # If we have any answer, return the best one
    for a in [answer1, answer2, answer3]:
        if is_valid_answer(a):
            return a
    
    # Last resort
    return answer1 if answer1 else answer2 if answer2 else answer3 if answer3 else ""


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try to find any code block
        parts = reply.split(FENCE + "\n")[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = []
    if len(parts) > 0:
        blocks.append((FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
    for p in parts:
        blocks.append(p.split(FENCE, 1)[0])
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0] if blocks else reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    # Analyze failure patterns
    hints = ""
    if wrong:
        hints = "Common mistakes to avoid:\n"
        for r in wrong:
            hints += f"- Expected: {r['expected'][:60]}, Got: {r['got'][:60]}\n"
        hints += "\nKey insights:\n"
        hints += "- For arithmetic tasks, the small model must write Python code to compute, not do mental math\n"
        hints += "- For logic/reasoning tasks, the prompt must guide careful step-by-step reasoning\n"
        hints += "- The program must print ONLY the answer, no extra text\n"
        hints += "- Be careful with hex arithmetic, family relationship puzzles, and counting problems\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\n" + hints
        + "\n\n"
        "Improvement strategy:\n"
        "1. The small model is bad at mental math and logic. Always have it write Python code that computes the answer.\n"
        "2. For computational tasks (arithmetic, counting), the code must do the calculation.\n"
        "3. For reasoning tasks (logic puzzles, relationships), the code should encode the logic carefully.\n"
        "4. The program must print ONLY the final answer - no labels, no explanations.\n"
        "5. Use multiple prompt attempts with different emphases.\n"
        "6. Validate that the answer is reasonable (not an error message).\n"
        "7. For hex numbers, make sure the code handles them correctly with Python's hex functions.\n"
        "8. For family/relationship puzzles, the code should explicitly model the relationships.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
```

Let me reconsider and write a more robust version:

```python
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try the widest block first, then each block alone."""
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


def is_valid_answer(answer):
    """Check if the answer looks like a valid final answer (not an error)."""
    if not answer:
        return False
    lower = answer.lower()
    bad_words = ["error", "traceback", "exception", "undefined", "nan", "keyerror", "valueerror", "typeerror"]
    for w in bad_words:
        if w in lower:
            return False
    # If it's too long, it's probably not just the answer
    if len(answer) > 200:
        return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask the small model to write a Python program that prints ONLY the answer
    prompt1 = (
        "Write a complete Python program that solves the following task. "
        "The program must print ONLY the final answer on a single line. "
        "No explanation, no labels, no extra text. Just the answer.\n"
        "Use standard library only. Be very careful with the logic.\n\n"
        "TASK:\n" + task + "\n\n"
        "IMPORTANT RULES:\n"
        "- Print only the final answer, nothing else\n"
        "- If the answer is a number, print just the number (e.g., 42 or 0x123)\n"
        "- If the answer is a word, print just the word (e.g., husband)\n"
        "- For arithmetic, use Python's built-in operations, do NOT do mental math\n"
        "- For hex values, use Python's hex() function or integer arithmetic\n"
        "- For counting problems, carefully count each item\n"
        "- For logic puzzles, carefully parse ALL relationships before answering\n\n"
        "Write the Python code in a ```python code block."
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    answer1 = run_code(code1, env)
    
    if is_valid_answer(answer1):
        return answer1
    
    # Strategy 2: Different prompt emphasizing step-by-step
    prompt2 = (
        "Solve this task carefully by writing a Python program.\n\n"
        "Step 1: Understand exactly what the task is asking.\n"
        "Step 2: Write Python code that computes the answer step by step.\n"
        "Step 3: The program prints ONLY the final answer (single value, no extra text).\n\n"
        "TASK:\n" + task + "\n\n"
        "CRITICAL: The program must print only the answer. No 'The answer is', no 'Total:', nothing. "
        "Just the value. For hex, print like 0x123. For words, print just the word.\n\n"
        "Write the Python code in a ```python code block."
    )
    
    reply2 = env.small(prompt2, temperature=0.4, max_tokens=400)
    code2 = extract_code(reply2)
    answer2 = run_code(code2, env)
    
    if is_valid_answer(answer2):
        return answer2
    
    # Strategy 3: Ask directly for the answer
    prompt3 = (
        "Solve this task. Reply with ONLY the final answer on one line. "
        "No explanation, no extra text. Just the answer value.\n\n"
        "TASK:\n" + task
    )
    
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=100)
    answer3 = reply3.strip()
    
    if is_valid_answer(answer3):
        return answer3
    
    # Return the best available answer
    for a in [answer1, answer2, answer3]:
        if is_valid_answer(a):
            return a
    
    return answer1 if answer1 else (answer2 if answer2 else (answer3 if answer3 else ""))


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try other code block formats
        parts = reply.split(FENCE + "\n")[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = []
    if parts:
        blocks.append((FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
    for p in parts:
        blocks.append(p.split(FENCE, 1)[0])
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0] if blocks else reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    hints = ""
    if wrong:
        hints = "Common mistakes to avoid:\n"
        for r in wrong:
            hints += f"- Expected: {r['expected'][:60]}, Got: {r['got'][:60]}\n"
        hints += "\nKey insights:\n"
        hints += "- Small model is bad at mental math - always have it write Python code\n"
        hints += "- Program must print ONLY the answer, no extra text\n"
        hints += "- Be careful with hex arithmetic, logic puzzles, and counting\n"
        hints += "- For relationship puzzles, explicitly model all relationships\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve() and improve() functions with their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nWRONG TASKS:\n" + cases
        + "\n\n" + hints
        + "\n\n"
        "Strategy:\n"
        "1. Always have the small model write Python code to compute answers (never mental math)\n"
        "2. Code must print ONLY the final answer - no labels, no explanations\n"
        "3. Use multiple prompt attempts with different emphases\n"
        "4. For arithmetic: use Python's int/hex operations\n"
        "5. For logic puzzles: encode relationships explicitly in code\n"
        "6. For counting: carefully enumerate each category\n"
        "7. Validate answers are not error messages\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
```

Let me refine this further based on the specific failures. The key issues were:
1. Hex arithmetic error - need to ensure code uses Python's native hex handling
2. Family logic - need better prompting for relationship puzzles
3. Output format - need to ensure only the answer is printed
4. Counting - need to be more careful

```python
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try the widest block first, then each block alone."""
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
        stdout = result.get("stdout", "").strip()
        return stdout
    except Exception:
        return ""


def is_valid_answer(answer):
    """Check if the answer looks like a valid final answer."""
    if not answer:
        return False
    lower = answer.lower()
    bad_words = ["error", "traceback", "exception", "undefined", "nan", "keyerror", "valueerror", "typeerror", "attributeerror"]
    for w in bad_words:
        if w in lower:
            return False
    if len(answer) > 200:
        return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Write Python code to solve
    prompt1 = (
        "Write a Python program that solves this task. "
        "The program must print ONLY the final answer - a single value with no extra text, labels, or explanation.\n\n"
        "TASK:\n" + task + "\n\n"
        "RULES:\n"
        "- Print only the answer. Example: if the answer is 42, print '42'. If it's a word, print just the word.\n"
        "- For hex numbers, use Python integer arithmetic. E.g., (0x6df5 - 0x86f5) should be computed as integers, then converted back to hex with format or hex().\n"
        "- For logic/relationship puzzles, carefully parse every sentence and model all relationships.\n"
        "- For counting problems, list out each category and count carefully.\n"
        "- Do NOT do mental math. Let Python compute it.\n\n"
        "Write the code in a ```python code block."
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    answer1 = run_code(code1, env)
    
    if is_valid_answer(answer1):
        return answer1
    
    # Strategy 2: Emphasize careful step-by-step
    prompt2 = (
        "Carefully solve this task by writing Python code.\n\n"
        "Think through the problem step by step:\n"
        "1. What is being asked?\n"
        "2. What information is given?\n"
        "3. What computation or reasoning is needed?\n"
        "4. Write code that performs this computation.\n\n"
        "TASK:\n" + task + "\n\n"
        "The code must print ONLY the final answer (one line, no extra text).\n"
        "For hex: use int arithmetic and format back. For words: print just the word.\n\n"
        "Write the code in a ```python code block."
    )
    
    reply2 = env.small(prompt2, temperature=0.3, max_tokens=400)
    code2 = extract_code(reply2)
    answer2 = run_code(code2, env)
    
    if is_valid_answer(answer2):
        return answer2
    
    # Strategy 3: Direct answer
    prompt3 = (
        "Solve this task. Reply with ONLY the final answer. No explanation.\n\n"
        "TASK:\n" + task
    )
    
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=100)
    answer3 = reply3.strip()
    
    if is_valid_answer(answer3):
        return answer3
    
    for a in [answer1, answer2, answer3]:
        if is_valid_answer(a):
            return a
    
    return answer1 or answer2 or answer3 or ""


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE + "\n")[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = []
    if parts:
        blocks.append((FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
    for p in parts:
        blocks.append(p.split(FENCE, 1)[0])
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0] if blocks else reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    hints = ""
    if wrong:
        hints = "Mistakes to avoid:\n"
        for r in wrong:
            hints += f"- Expected: {r['expected'][:60]}, Got: {r['got'][:60]}\n"
        hints += "\n"
        hints += "- Always use Python code for computation, never mental math\n"
        hints += "- Print ONLY the answer, no extra text\n"
        hints += "- For hex: use integer arithmetic in Python\n"
        hints += "- For logic puzzles: model all relationships explicitly\n"
        hints += "- For counting: enumerate each category carefully\n"

    prompt = (
        "You are an agent that improves itself. Rewrite this file so solve() gets more tasks right.\n"
        "Improve the general method for unseen task types. Keep solve() and improve() with their arguments.\n\n"
        + env.doc
        + "\n\nCURRENT FILE:\n" + source
        + "\n\nSCORE: " + str(report["score"]) + "\n\nWRONG:\n" + cases
        + "\n\n" + hints
        + "\n\n"
        "Strategy: Have small model write Python code that computes answers. "
        "Code prints ONLY the answer. Use multiple prompts. Validate output.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
