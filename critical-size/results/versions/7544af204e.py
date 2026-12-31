
"""Version 2: More robust code generation with format handling and verification."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    # Try with python tag first
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        return code
    # Try without tag
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        return code
    # No fence, maybe the whole thing is code
    if "print(" in reply or "def " in reply or "import " in reply:
        return reply.strip()
    return None


def normalize_answer(task, answer):
    """Fix common format issues based on task hints."""
    answer = answer.strip()
    
    # Hex format: if task mentions hex/hexidecimal/0x, ensure proper format
    task_lower = task.lower()
    if "hex" in task_lower or "0x" in task_lower:
        # Remove any leading 'x' without '0'
        if answer.startswith("x") and not answer.startswith("0x"):
            answer = "0" + answer
        # If negative, ensure it has -0x format
        if answer.startswith("-x"):
            answer = "-0" + answer[1:]
        # If it looks like just digits/letters with x prefix missing
        if not answer.startswith("0x") and not answer.startswith("-0x"):
            # Check if it might be hex
            hex_chars = set("0123456789abcdefABCDEFx-")
            if all(c in hex_chars for c in answer) and any(c in "abcdefABCDEF" for c in answer):
                if answer.startswith("-"):
                    answer = "-0x" + answer[1:]
                else:
                    answer = "0x" + answer
    
    return answer


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # First attempt: ask small model to write Python code
    prompt = (
        "Write a Python program that solves the following task. "
        "The program must print ONLY the final answer to stdout - no explanation, no labels, no extra text. "
        "Be very careful with the logic and arithmetic. "
        "Use only standard library.\n\n"
        "Task: " + task + "\n\n"
        "Put your code in a ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        
        if stdout and not stderr:
            return normalize_answer(task, stdout)
        elif stdout:
            # Had stderr but also stdout - still try it
            return normalize_answer(task, stdout)
    
    # Second attempt: ask for simpler, more explicit code
    prompt2 = (
        "Solve this task by writing a simple, correct Python script. "
        "Think step by step in comments, but print ONLY the final answer at the end. "
        "Double-check your logic before printing.\n\n"
        "Task: " + task + "\n\n"
        "Code in a ```python block."
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return normalize_answer(task, stdout2)
    
    # Third attempt: direct answer as fallback
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return normalize_answer(task, reply3.strip())


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on new kinds of tasks, so improve the general method.\n"
        "Keep both solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        "TOOLS:\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None): small weak model, max 3 calls/task, 400 tokens each. Bad at arithmetic/spelling, decent at writing short Python.\n"
        "- env.python(code, stdin=\"\"): runs Python, stdlib only, 4s, max 6 runs/task.\n"
        "- env.big(prompt, temperature=0.7): large model, only in improve(), max 3 calls, uses lifetime budget.\n"
        "- env.trial(source): runs candidate on 10 fresh tasks, returns report. Only in improve(), max 3 calls.\n"
        "- env.doc: this text.\n\n"
        "RULES:\n"
        "- solve() returns answer as string, compared by exact match after trimming.\n"
        "- improve() returns complete source code of next version.\n"
        "- Standard library only, no network, nothing remembered between tasks.\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "WRONG ANSWERS:\n" + cases + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Key strategies to consider:\n"
        "1. Have small model write Python code, then run it - more reliable than direct answers.\n"
        "2. Add format normalization for common issues (hex prefixes, signs, etc.).\n"
        "3. Use multiple attempts with different prompting styles.\n"
        "4. Be explicit about edge cases and logic in prompts.\n"
        "5. Consider asking the model to verify its own answer.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    return source
```

Wait, let me reconsider. The score is 0.286 which is quite low. Let me think about what's really going wrong and how to fix it more fundamentally.

The key issues:
1. Small model writes buggy Python code
2. Format issues
3. Logic errors in the generated code

Better approach: 
- Make the prompt more specific about what to compute
- Add a verification step where I run the code and if it looks wrong, try a different approach
- For specific task types, add targeted handling

Let me also think about the `improve()` function - it should be more effective at generating better versions.

```python
"""Version 2: Robust code generation with verification and format handling."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if code:
            return code
    if "print(" in reply:
        return reply.strip()
    return None


def normalize_answer(task, answer):
    """Fix common format issues."""
    answer = answer.strip()
    task_lower = task.lower()
    
    # Hex format
    if "hex" in task_lower or "0x" in task_lower or "hexidecimal" in task_lower:
        if answer.startswith("x") and not answer.startswith("0x"):
            answer = "0" + answer
        elif answer.startswith("-x") and not answer.startswith("-0x"):
            answer = "-0" + answer[1:]
        elif not answer.startswith("0x") and not answer.startswith("-0x"):
            hex_digits = set("0123456789abcdefABCDEF")
            core = answer[1:] if answer.startswith("-") else answer
            if core and all(c in hex_digits for c in core):
                if answer.startswith("-"):
                    answer = "-0x" + core
                else:
                    answer = "0x" + core
    
    return answer


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Attempt 1: Ask for Python code
    prompt = (
        "Write a Python program that computes the answer to this task. "
        "Print ONLY the final answer to stdout. No labels, no explanation. "
        "Be careful with logic and arithmetic. Standard library only.\n\n"
        "Task: " + task + "\n\n"
        "```python\n"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return normalize_answer(task, stdout)
    
    # Attempt 2: Different prompting style
    prompt2 = (
        "Solve the following problem. Write a Python script that prints only the answer. "
        "Think carefully about the correct algorithm.\n\n"
        "Task: " + task + "\n\n"
        "```python\n"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return normalize_answer(task, stdout2)
    
    # Attempt 3: Direct answer
    reply3 = env.small(task + "\n\nAnswer with only the final answer.", temperature=0.0, max_tokens=100)
    return normalize_answer(task, reply3.strip())


def improve(source, report, env):
    """Write a better version."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Rewrite this Python file so solve() gets more tasks right. "
        "The next version faces new task types, so improve general methods.\n"
        "Keep solve(task, env) and improve(source, report, env).\n\n"
        "TOOLS: env.small (weak model, 3 calls/task, 400 tokens), env.python (6 runs/task, 4s, stdlib), "
        "env.big (3 calls, lifetime budget, only in improve), env.trial (3 calls, only in improve), env.doc.\n"
        "RULES: solve returns string, exact match after trim. Stdlib only, no network.\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "WRONG:\n" + cases + "\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "Reply with complete new file in one ```python block."
    )
    
    reply = env.big(prompt)
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    return source
```

Hmm, but I'm not using env.trial at all in improve(). Let me think about whether I should. The problem is that env.trial uses up budget and I only have 3 calls. Let me keep it simple and focus on making solve() better.

Actually, let me reconsider the whole approach. The score is 0.286, which means about 28.6% correct. That's quite bad. Let me think about what kinds of tasks there are and how to handle them better.

From the examples:
1. Family relationship puzzles
2. Word/string manipulation
3. Algorithmic problems (binary string swaps)
4. Arithmetic with specific formats (hex)

The small model is "decent at writing short Python programs" but makes mistakes. The key is to make the Python code it writes more correct.

One idea: ask the small model to write code that includes assertions or checks. Another: ask it to explain its reasoning in comments, which might help it get the logic right.

Let me also consider: for some tasks, I could try multiple different code generations and pick the one that runs without errors.

Let me write a cleaner version:

```python
"""Version 2: Improved code generation with better prompting and format handling."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if code:
            return code
    # Maybe the whole reply is code
    if "print(" in reply or "import " in reply:
        return reply.strip()
    return None


def normalize_answer(task, answer):
    """Fix common format issues based on task context."""
    answer = answer.strip()
    if not answer:
        return answer
    task_lower = task.lower()
    
    # Hex format handling
    if "hex" in task_lower or "0x" in task_lower or "hexidecimal" in task_lower:
        # Ensure 0x prefix
        if answer.startswith("-x"):
            answer = "-0x" + answer[2:]
        elif answer.startswith("x"):
            answer = "0x" + answer[1:]
        elif not answer.startswith("0x") and not answer.startswith("-0x"):
            core = answer[1:] if answer.startswith("-") else answer
            hex_digits = set("0123456789abcdefABCDEF")
            if core and all(c in hex_digits for c in core):
                if answer.startswith("-"):
                    answer = "-0x" + core
                else:
                    answer = "0x" + core
    
    return answer


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Attempt 1: Ask small model to write Python code
    prompt = (
        "Write a Python program that solves the following task correctly. "
        "The program should print ONLY the final answer to stdout (no explanation, labels, or extra text). "
        "Use only standard library. Be very careful with the logic.\n\n"
        "Task: " + task + "\n\n"
        "Put your code in a ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return normalize_answer(task, stdout)
    
    # Attempt 2: Ask for step-by-step reasoning in code
    prompt2 = (
        "Solve this task by writing a Python script. Include brief comments explaining your reasoning. "
        "At the end, print ONLY the final answer.\n\n"
        "Task: " + task + "\n\n"
        "```python\n"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return normalize_answer(task, stdout2)
    
    # Attempt 3: Direct answer
    reply3 = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)
    return normalize_answer(task, reply3.strip())


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your program is one Python file. "
        "Rewrite it so solve() gets more tasks right. The next version faces new task types, so improve general methods.\n"
        "Keep solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        "TOOLS: env.small (weak model, 3 calls/task, 400 tokens, bad at arithmetic but decent at Python), "
        "env.python (6 runs/task, 4s, stdlib only), env.big (3 calls, lifetime budget, only in improve), "
        "env.trial (3 calls, only in improve), env.doc.\n"
        "RULES: solve returns string (exact match after trim), stdlib only, no network, nothing remembered between tasks.\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "WRONG ANSWERS:\n" + cases + "\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "Key strategies:\n"
        "1. Have small model write Python code, run it - more reliable than direct answers.\n"
        "2. Add format normalization (hex prefixes, signs, etc.).\n"
        "3. Use multiple prompting styles for retries.\n"
        "4. Be explicit about edge cases.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    return source
```

Actually, I realize I should think more carefully. The score is 0.286. Let me think about what's really happening.

The main issue is that the small model writes Python code that has logic errors. The code runs fine (no syntax errors) but produces wrong answers. So my current approach of "run the code and return stdout" doesn't help because the code is syntactically correct but logically wrong.

To improve this, I could:
1. Ask the small model to write code that is more explicit and step-by-step
2. For certain task types, add targeted verification
3. Use the second and third small model calls more effectively

One idea: after getting an answer, ask the small model to verify it. But that uses up my budget.

Another idea: ask the small model to write code that includes a self-check. For example, for the family puzzle, the code could verify the answer makes sense.

But the most practical improvement is probably:
1. Better prompting to get correct code
2. Format normalization
3. Multiple attempts with different styles

Let me also consider: for the hex task, the issue was that the Python code computed the right value but formatted it wrong. My normalize_answer should fix that. Let me make sure it's robust.

For the word reversal task, the small model just got the order wrong. This is a logic error in the generated code. Hard to fix without knowing the task type.

For the binary alternating swaps, the algorithm was wrong. Again, a logic error.

I think the best I can do is:
1. Better prompting
2. Format normalization
3. Maybe use env.trial in improve() to test candidate versions

Let me finalize my answer.

```python
"""Version 2: Improved code generation with format handling and better prompting."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if code:
            return code
    if "print(" in reply or "import " in reply:
        return reply.strip()
    return None


def normalize_answer(task, answer):
    """Fix common format issues based on task context."""
    answer = answer.strip()
    if not answer:
        return answer
    task_lower = task.lower()

    # Hex format handling
    if "hex" in task_lower or "0x" in task_lower or "hexidecimal" in task_lower:
        if answer.startswith("-x"):
            answer = "-0x" + answer[2:]
        elif answer.startswith("x"):
            answer = "0x" + answer[1:]
        elif not answer.startswith("0x") and not answer.startswith("-0x"):
            core = answer[1:] if answer.startswith("-") else answer
            hex_digits = set("0123456789abcdefABCDEF")
            if core and all(c in hex_digits for c in core):
                if answer.startswith("-"):
                    answer = "-0x" + core
                else:
                    answer = "0x" + core

    return answer


def solve(task, env):
    """Answer one task. Return the answer as a string."""

    # Attempt 1: Ask small model to write Python code
    prompt = (
        "Write a Python program that correctly solves the following task. "
        "Print ONLY the final answer to stdout. No explanation, no labels. "
        "Standard library only. Be very careful with logic and arithmetic.\n\n"
        "Task: " + task + "\n\n"
        "Put your code in a ```python code block."
    )

    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)

    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return normalize_answer(task, stdout)

    # Attempt 2: Different prompting - ask for careful step-by-step
    prompt2 = (
        "Solve this task. Write a Python script with brief comments showing your reasoning. "
        "Print ONLY the final answer at the end.\n\n"
        "Task: " + task + "\n\n"
        "```python\n"
    )

    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)

    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return normalize_answer(task, stdout2)

    # Attempt 3: Direct answer fallback
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return normalize_answer(task, reply3.strip())


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your program is one Python file. "
        "Rewrite it so solve() gets more tasks right. The next version faces new task types, so improve general methods.\n"
        "Keep solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        "TOOLS: env.small (weak model, 3 calls/task, 400 tokens, bad at arithmetic but decent at Python), "
        "env.python (6 runs/task, 4s, stdlib only), env.big (3 calls, lifetime budget, only in improve), "
        "env.trial (3 calls, only in improve), env.doc.\n"
        "RULES: solve returns string (exact match after trim), stdlib only, no network, nothing remembered between tasks.\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "WRONG ANSWERS:\n" + cases + "\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "Key strategies:\n"
        "1. Have small model write Python code, run it - more reliable than direct answers.\n"
        "2. Add format normalization (hex prefixes, signs, etc.).\n"
        "3. Use multiple prompting styles for retries.\n"
        "4. Be explicit about edge cases in prompts.\n\n"
        "Reply with the complete new file in one ```python code block."
    )

    reply = env.big(prompt)
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    return source
```

This is my best attempt. The main improvements over v1:
1. Better code extraction
2. Format normalization for hex answers
3. Slightly better prompting
4. Cleaner structure

The fundamental limitation is that the small model makes logic errors in the Python code it writes, and I can't easily detect those without knowing the correct answer.

```python
"""Version 2: Improved code generation with format handling and better prompting."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if code:
            return code
    if "print(" in reply or "import " in reply:
        return reply.strip()
    return None


def normalize_answer(task, answer):
    """Fix common format issues based on task context."""
    answer = answer.strip()
    if not answer:
        return answer
    task_lower = task.lower()

    # Hex format handling
    if "hex" in task_lower or "0x" in task_lower or "hexidecimal" in task_lower:
        if answer.startswith("-x"):
            answer = "-0x" + answer[2:]
        elif answer.startswith("x"):
            answer = "0x" + answer[1:]
        elif not answer.startswith("0x") and not answer.startswith("-0x"):
            core = answer[1:] if answer.startswith("-") else answer
            hex_digits = set("0123456789abcdefABCDEF")
            if core and all(c in hex_digits for c in core):
                if answer.startswith("-"):
                    answer = "-0x" + core
                else:
                    answer = "0x" + core

    return answer


def solve(task, env):
    """Answer one task. Return the answer as a string."""

    # Attempt 1: Ask small model to write Python code
    prompt = (
        "Write a Python program that correctly solves the following task. "
        "Print ONLY the final answer to stdout. No explanation, no labels. "
        "Standard library only. Be very careful with logic and arithmetic.\n\n"
        "Task: " + task + "\n\n"
        "Put your code in a ```python code block."
    )

    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)

    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return normalize_answer(task, stdout)

    # Attempt 2: Different prompting - ask for careful step-by-step
    prompt2 = (
        "Solve this task. Write a Python script with brief comments showing your reasoning. "
        "Print ONLY the final answer at the end.\n\n"
        "Task: " + task + "\n\n"
        "```python\n"
    )

    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)

    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return normalize_answer(task, stdout2)

    # Attempt 3: Direct answer fallback
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return normalize_answer(task, reply3.strip())


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your program is one Python file. "
        "Rewrite it so solve() gets more tasks right. The next version faces new task types, so improve general methods.\n"
        "Keep solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        "TOOLS: env.small (weak model, 3 calls/task, 400 tokens, bad at arithmetic but decent at Python), "
        "env.python (6 runs/task, 4s, stdlib only), env.big (3 calls, lifetime budget, only in improve), "
        "env.trial (3 calls, only in improve), env.doc.\n"
        "RULES: solve returns string (exact match after trim), stdlib only, no network, nothing remembered between tasks.\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "WRONG ANSWERS:\n" + cases + "\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "Key strategies:\n"
        "1. Have small model write Python code, run it - more reliable than direct answers.\n"
        "2. Add format normalization (hex prefixes, signs, etc.).\n"
        "3. Use multiple prompting styles for retries.\n"
        "4. Be explicit about edge cases in prompts.\n\n"
        "Reply with the complete new file in one ```python code block."
    )

    reply = env.big(prompt)
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        code = parts[0].split(FENCE)[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    parts = reply.split(FENCE)[1:]
    if parts:
        code = parts[0].strip()
        if "def solve" in code and "def improve" in code:
            return code
    return source
