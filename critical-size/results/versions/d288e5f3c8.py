def solve(task, env):
    # Strategy 1: Ask the small model to write a Python program
    prompt = f"""Write a complete Python program that solves this task and prints ONLY the final answer on one line. No labels, no explanation, no extra text.

Rules:
- Use only Python standard library
- Do not use input()
- Print exactly one line with the answer
- If the answer is a number, print just the number (no decimals unless needed)
- Be very careful with the logic - translate the problem step by step into code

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

    # Strategy 2: More explicit prompt
    prompt2 = f"""Solve this by writing Python code. The code must print only the answer on one line.

TASK: {task}

Write the Python code:"""
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    if code2:
        code2 = clean_code(code2)
        answer2 = try_run_code(code2, env)
        if answer2:
            return answer2

    # Strategy 3: Fallback - ask directly
    prompt3 = f"""Answer this question. Reply with ONLY the final answer, nothing else.

{task}

Answer:"""
    answer3 = env.small(prompt3, temperature=0.0, max_tokens=100)
    answer3 = answer3.strip()
    for prefix in ["Answer:", "The answer is", "Answer is", "ans:"]:
        if answer3.lower().startswith(prefix.lower()):
            answer3 = answer3[len(prefix):].strip()
    return answer3