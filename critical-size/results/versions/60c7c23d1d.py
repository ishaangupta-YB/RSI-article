"""Version 3: Self-improving agent with robust Python-based solving."""

import re
import sys
from math import comb, gcd
from fractions import Fraction

FENCE = "`" * 3


def extract_code(response):
    """Extract Python code from a response robustly."""
    # Try ```python ... ``` blocks
    pattern = r'```python\s*(.*?)```'
    matches = re.findall(pattern, response, re.DOTALL)
    if matches:
        for m in matches:
            code = m.strip()
            if code:
                return code
    
    # Try ``` ... ``` blocks
    pattern = r'```\s*(.*?)```'
    matches = re.findall(pattern, response, re.DOTALL)
    if matches:
        for m in matches:
            code = m.strip()
            if code:
                return code
    
    # Try to find code that looks like Python
    stripped = response.strip()
    lines = stripped.split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        if line.strip().startswith(('def ', 'import ', 'from ', '#', 'print(', 'result', 'answer', 'n =', 'x =', 's =', 'total', 'count', 'bit', 'leg', 'import', 'from')):
            in_code = True
        if in_code:
            code_lines.append(line)
    
    if code_lines:
        code = '\n'.join(code_lines).strip()
        if code:
            return code
    
    # If the whole thing looks like code
    if stripped.startswith(('def ', 'import ', 'from ', '#', 'print(', 'result', 'answer', 'n =', 'x =', 's =')):
        return stripped
    
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy: Ask the small model to write Python code that computes the answer.
    # Then run that code. If it works, use the result.
    # If code generation fails, fall back to direct answer.
    
    # Enhanced prompt with more specific guidance
    prompt = f"""You are a Python programmer. Given a task, write a SHORT Python program that computes the answer and prints ONLY the final answer (a number, word, or short phrase - nothing else).

CRITICAL RULES:
- Use only standard library
- Print only the answer, no explanation, no extra text
- For counting problems (legs, items): be VERY careful with exact values per item
- For probability: use exact fractions or decimals as required
- For string manipulation: handle edge cases (impossibility -> -1)
- For relationship questions: print a SINGLE WORD
- Define any lookup tables explicitly (e.g., leg counts per animal)
- For dice/probability: compute exact counts, don't approximate

Task: {task}

Write the Python code. Remember: print ONLY the final answer."""

    response = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = extract_code(response)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()
            if stdout and not stderr:
                answer = stdout.strip()
                if answer:
                    return answer
        except Exception:
            pass
    
    # If code didn't work, try a second attempt with a different prompt
    prompt2 = f"""Solve this problem by writing Python code. The code must print only the final answer.

IMPORTANT: 
- For counting: explicitly define the value per item (e.g., cat=4 legs, lobster=10, etc.)
- For probability: compute exact counts using combinatorics
- For string problems: check if solution is possible first
- Print ONLY the answer, nothing else

Task: {task}

Think step by step about what the answer should be, then write code to compute it. Print only the answer."""

    response2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(response2)
    
    if code2:
        try:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()
            if stdout and not stderr:
                answer = stdout.strip()
                if answer:
                    return answer
        except Exception:
            pass
    
    # Final fallback: ask directly
    direct_prompt = f"""Answer this question with ONLY the final answer. No explanation, no extra words.

{task}

Answer:"""
    return env.small(direct_prompt, temperature=0.0, max_tokens=100).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"
        for r in wrong
    )
    
    # Analyze failure patterns
    failure_types = []
    for r in wrong:
        task_lower = r['task'].lower()
        if any(c in task_lower for c in ['bit', 'binary', 'hex', 'octal', 'base']):
            failure_types.append('bit/arithmetic')
        elif any(c in task_lower for c in ['leg', 'count', 'how many']):
            failure_types.append('counting')
        elif any(c in task_lower for c in ['related', 'relationship', 'who is']):
            failure_types.append('relationship')
        elif any(c in task_lower for c in ['swap', 'alternating', 'string']):
            failure_types.append('string manipulation')
        elif any(c in task_lower for c in ['probability', 'odds', 'dice', 'coin']):
            failure_types.append('probability')
        else:
            failure_types.append('other')
    
    type_summary = ", ".join(set(failure_types)) if failure_types else "mixed"
    
    prompt = f"""You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.
The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.
Keep both functions solve(task, env) and improve(source, report, env) with their exact arguments.

TOOLS (the env object)
- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, but decent at writing short Python programs.
- env.python(code, stdin="") runs a Python program and returns {{"stdout": ..., "stderr": ...}}. Standard library only, 4 seconds, at most 6 runs per task.
- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.
- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.
- env.doc is this text.

RULES
- solve(task, env) returns the answer as a string. Exact match after trimming.
- improve(source, report, env) returns the complete source code of the next version.
- Only Python standard library. No network. Nothing remembered between tasks.

YOUR CURRENT FILE:
{source}

YOUR SCORE: {report['score']}

FAILURE TYPES: {type_summary}

SOME TASKS YOU GOT WRONG:
{cases}

KEY IMPROVEMENTS TO MAKE:
1. The small model is BAD at arithmetic and counting. ALWAYS generate Python code and execute it via env.python().
2. For bit operations: use bin(n).count('1') or similar.
3. For counting problems (legs, items, etc.): the small model often gets the per-item values wrong. In the prompt, remind it to be careful with exact values. Consider having it define a dictionary of values.
4. For probability problems: use exact combinatorial counts. For dice, compute total outcomes and favorable outcomes. For coin flips, use comb(n, k) / 2^n.
5. For string manipulation (alternating, swaps, etc.): the Python code needs to handle edge cases like impossibility (return -1). Check if the counts of 0s and 1s allow an alternating pattern first.
6. For relationship/family questions: the answer should be a SINGLE WORD. Emphasize this strongly in the prompt.
7. Make code extraction more robust - handle various formats the small model might use.
8. If the first code attempt fails or produces empty output, try a second code generation with a slightly different prompt.
9. Always prefer the Python execution result over the small model's direct answer.
10. For the direct fallback, keep max_tokens low (50-100) to get just the answer.
11. For probability answers: if the expected format is a fraction, use Fraction to reduce it. If decimal, use exact decimal representation.
12. For "reverse this list" tasks: the code should split by comma, reverse, and join with comma+space.

Reply with the complete new file in one {FENCE}python code block. Make it robust and general."""

    reply = env.big(prompt)
    
    # Extract the code from the big model's response
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if "def solve" in b and "def improve" in b:
                return b.strip()
        # Return first compilable block
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                return b.strip()
            except:
                continue
    
    # Fallback: return the original source
    return source