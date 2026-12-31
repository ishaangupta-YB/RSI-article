Looking at the failures, I can identify several issues:

1. **Relationship tasks**: The small model gave a wrong answer ("Married" instead of "father")
2. **Simple math**: The model returned the total (19) instead of computing the difference
3. **Word reversal**: The model didn't properly reverse the list
4. **Probability**: The model returned a decimal instead of a reduced fraction

The core problems are:
- The small model's code generation is unreliable
- The fallback direct answer is also unreliable
- We're not handling output format requirements (fractions, specific formats)
- We're not retrying with different approaches when the first attempt fails

Let me write an improved version:

```python
"""Version 2: More robust code generation with retries, format handling, and better fallbacks."""

import re
import math
from fractions import Fraction


def extract_code(reply):
    """Extract Python code from a reply, handling various fence formats."""
    blocks = re.findall(r'```(?:python)?\s*\n(.*?)```', reply, re.DOTALL)
    for b in blocks:
        b = b.strip()
        if b:
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    # Try without fence markers
    if 'def ' in reply or 'import ' in reply or 'print(' in reply:
        # Try to find the main code block
        lines = reply.split('\n')
        code_lines = []
        in_code = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith('#') or stripped == '':
                if code_lines:
                    code_lines.append(line)
                continue
            if any(kw in stripped for kw in ['import', 'def ', 'print(', 'for ', 'while ', 'if ', 'return', 'x =', 'y =', 'ans', 'result', 'total']):
                in_code = True
            if in_code:
                code_lines.append(line)
        if code_lines:
            code = '\n'.join(code_lines)
            try:
                compile(code, "code.py", "exec")
                return code
            except (SyntaxError, ValueError):
                pass
    return reply.strip()


def clean_answer(answer, task):
    """Clean up the answer based on task requirements."""
    answer = answer.strip()
    # Remove quotes
    if len(answer) >= 2 and answer[0] == answer[-1] and answer[0] in ('"', "'"):
        answer = answer[1:-1].strip()
    
    # Check if task asks for a fraction
    if re.search(r'fraction|reduced fraction', task, re.IGNORECASE):
        # Try to convert decimal to fraction
        try:
            if '.' in answer and '/' not in answer:
                frac = Fraction(answer).limit_denominator(1000000)
                answer = f"{frac.numerator}/{frac.denominator}"
        except (ValueError, ZeroDivisionError):
            pass
    
    # Remove trailing period
    if answer.endswith('.'):
        answer = answer[:-1].strip()
    
    return answer


def solve(task, env):
    """Answer one task using small model code generation with retries."""
    # Strategy 1: Ask small model to write Python code
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "Use only standard library. Keep it under 40 lines.\n"
        "The code must print exactly the answer with no extra text.\n\n"
        "TASK:\n" + task + "\n\n"
        "Python code:"
    )
    
    best_answer = None
    best_confidence = -1
    
    for attempt in range(2):
        temp = 0.0 if attempt == 0 else 0.3
        reply = env.small(prompt, temperature=temp, max_tokens=350)
        code = extract_code(reply)
        
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            
            if stdout and not stderr:
                lines = [l.strip() for l in stdout.split("\n") if l.strip()]
                if lines:
                    candidate = clean_answer(lines[-1], task)
                    if candidate:
                        best_answer = candidate
                        best_confidence = 1
                        break
    
    # Strategy 2: If code generation failed, ask for direct answer
    if best_answer is None:
        direct_prompt = task + "\n\nReply with ONLY the final answer. No explanation, no punctuation unless part of the answer."
        answer = env.small(direct_prompt, temperature=0.0, max_tokens=150)
        best_answer = clean_answer(answer, task)
    
    return best_answer if best_answer else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    
    cases = ""
    for r in wrong:
        cases += "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] + "\n\n"
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "Rewrite it so solve() gets more tasks right. The next version will face new task types.\n"
        "Keep both solve(task, env) and improve(source, report, env) functions.\n\n"
        + env.doc + "\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "WRONG ANSWERS:\n" + cases + "\n\n"
        "Key issues to fix:\n"
        "1. Small model is unreliable at mental math - always generate Python code\n"
        "2. Handle output format requirements (fractions, specific formats)\n"
        "3. For relationship tasks, the model needs clearer instructions\n"
        "4. For word manipulation, ensure the code actually performs the operation\n"
        "5. Add retry logic with different temperatures\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    reply = env.big(prompt)
    return extract_code(reply)
```