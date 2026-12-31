```python
"""Version 2: Improved solver with better code extraction, multiple strategies, and self-correction."""

import re
import math
import itertools

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, handling various fence formats."""
    # Try to find code blocks
    blocks = re.findall(r'```(?:python)?\s*\n(.*?)```', reply, re.DOTALL)
    for b in blocks:
        b = b.strip()
        if b:
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    # Try the old method
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        for p in parts:
            b = p.split(FENCE, 1)[0].strip()
            if b:
                try:
                    compile(b, "code.py", "exec")
                    return b
                except (SyntaxError, ValueError):
                    continue
    # If no code found, return the whole reply stripped
    return reply.strip()


def clean_answer(text):
    """Clean up an answer string."""
    if text is None:
        return ""
    text = text.strip()
    # Remove markdown formatting
    text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    text = re.sub(r'__(.*?)__', r'\1', text)
    text = re.sub(r'`(.*?)`', r'\1', text)
    # Remove leading/trailing quotes
    if len(text) >= 2 and ((text[0] == '"' and text[-1] == '"') or (text[0] == "'" and text[-1] == "'")):
        text = text[1:-1].strip()
    # Remove trailing period if it looks like a sentence
    if text.endswith('.') and not re.search(r'\d\.$', text):
        text = text[:-1].strip()
    return text


def try_direct_answer(task, env):
    """Ask the small model directly for the answer."""
    prompt = (
        "Answer the following question. Reply with ONLY the final answer, no explanation, no extra text.\n"
        "If the answer is a number, give just the number.\n"
        "If the answer is a word, give just the word.\n"
        "If the answer is a list, separate items with commas.\n\n"
        "Task: " + task
    )
    answer = env.small(prompt, temperature=0.0, max_tokens=150)
    return clean_answer(answer)


def try_code_solution(task, env):
    """Ask the small model to write Python code that computes the answer."""
    prompt = (
        "You are a coding assistant. Write a short Python program that solves the following task.\n"
        "The program should compute the answer and print ONLY the final answer (no explanation, no extra text, no labels).\n"
        "Use only the standard library. Keep it under 60 lines.\n"
        "IMPORTANT: The code must print exactly the answer and nothing else.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the complete Python code. It should end with print(answer) or similar."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try to run the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        
        if stdout and not stderr:
            lines = [l.strip() for l in stdout.split("\n") if l.strip()]
            if lines:
                return clean_answer(lines[-1])
    except Exception:
        pass
    
    return None


def try_math_solution(task, env):
    """Try to solve math/computation tasks using Python directly."""
    # Detect if this looks like a math problem
    math_keywords = ['probability', 'how many', 'what is the', 'calculate', 'compute',
                     'sum', 'product', 'factorial', 'combination', 'permutation',
                     'coin flip', 'dice', 'chance', 'odds', 'average', 'mean',
                     'area', 'volume', 'distance', 'speed', 'velocity']
    task_lower = task.lower()
    is_math = any(kw in task_lower for kw in math_keywords)
    
    if not is_math:
        return None
    
    prompt = (
        "Write a Python program to solve this math/computation problem. "
        "The program should compute the answer using math or itertools modules if needed, "
        "and print ONLY the numeric answer (or exact value if it's a fraction/decimal). "
        "Do not print any explanation. Just the answer.\n\n"
        "Problem: " + task + "\n\n"
        "Python code:"
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        
        if stdout and not stderr:
            lines = [l.strip() for l in stdout.split("\n") if l.strip()]
            if lines:
                return clean_answer(lines[-1])
    except Exception:
        pass
    
    return None


def try_logic_solution(task, env):
    """Try to solve logic/reasoning tasks with a structured approach."""
    logic_keywords = ['sister', 'brother', 'mother', 'father', 'husband', 'wife',
                      'parent', 'child', 'cousin', 'uncle', 'aunt', 'nephew', 'niece',
                      'relationship', 'married to', 'has a child', 'spelled backward',
                      'reverse', 'backward']
    task_lower = task.lower()
    is_logic = any(kw in task_lower for kw in logic_keywords)
    
    if not is_logic:
        return None
    
    # For relationship tasks, ask for a careful step-by-step analysis
    prompt = (
        "Carefully analyze this logic/relationship problem. Think through it step by step.\n"
        "Then give ONLY the final answer (a single word or short phrase).\n\n"
        "Task: " + task + "\n\n"
        "Final answer:"
    )
    answer = env.small(prompt, temperature=0.0, max_tokens=200)
    return clean_answer(answer)


def solve(task, env):
    """Answer one task using multiple strategies."""
    task = task.strip()
    task_lower = task.lower()
    
    # Strategy 1: Try direct answer first for simple tasks
    # Strategy 2: Try code solution for computation tasks
    # Strategy 3: Try specialized approaches
    
    answers = []
    
    # Try direct answer
    direct_ans = try_direct_answer(task, env)
    if direct_ans:
        answers.append(("direct", direct_ans))
    
    # Try code solution
    code_ans = try_code_solution(task, env)
    if code_ans:
        answers.append(("code", code_ans))
    
    # Try math solution if it looks like math
    math_ans = try_math_solution(task, env)
    if math_ans:
        answers.append(("math", math_ans))
    
    # Try logic solution if it looks like logic
    logic_ans = try_logic_solution(task, env)
    if logic_ans:
        answers.append(("logic", logic_ans))
    
    if not answers:
        # Last resort: just return the direct answer attempt
        return try_direct_answer(task, env)
    
    # Now we need to pick the best answer
    # If all answers agree, return that
    unique_answers = set(a[1] for a in answers)
    if len(unique_answers) == 1:
        return answers[0][1]
    
    # If they disagree, use a tiebreaker
    # Prefer code/math answers for computation tasks
    task_lower = task.lower()
    is_computation = any(kw in task_lower for kw in [
        'probability', 'how many', 'calculate', 'compute', 'sum', 'product',
        'factorial', 'combination', 'permutation', 'coin flip', 'dice',
        'chance', 'odds', 'average', 'mean', 'area', 'volume', 'distance',
        'speed', 'velocity', 'math', 'equation', 'solve for'
    ])
    
    if is_computation:
        # Prefer code or math answers
        for src, ans in answers:
            if src in ("code", "math"):
                return ans
        # Otherwise return the first one
        return answers[0][1]
    
    # For non-computation tasks, prefer logic or direct answers
    for src, ans in answers:
        if src in ("logic", "direct"):
            return ans
    return answers[0][1]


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
        + "\n\nCommon failure patterns to fix:\n"
        "1. Relationship/family tree problems - need careful step-by-step reasoning\n"
        "2. Probability calculations - need exact math, not approximations\n"
        "3. String manipulation (reverse, etc.) - simple but easy to get wrong\n"
        "4. Word problems that require tracking entities carefully\n\n"
        "Key improvements to make:\n"
        "- Better detection of task type\n"
        "- More careful prompting for relationship problems\n"
        "- Ensure math problems use exact arithmetic where possible\n"
        "- Handle string operations (reverse, etc.) with explicit code generation\n"
        "- Better answer cleaning and validation\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code(env.big(prompt))
```