Looking at the failures:
1. **Base conversion**: Small model got the arithmetic wrong (1aa base-15 = 1*225 + 10*15 + 10 = 385; 385 in base-8 = 601, but it got 12).
2. **Logic puzzle**: Small model missed that Richard is male, so his female friends = Jessica + 4 female friends = 5.
3. **Leg counting**: Small model miscounted (starfish=0, woodlouse=14 legs, etc.).
4. **Word reversal**: Small model just echoed the input instead of reversing.

The core problem: the small model is unreliable at arithmetic and multi-step reasoning. I need to:
- Give the small model **very explicit, step-by-step instructions** with concrete algorithms.
- For word operations, explicitly tell it to reverse.
- Use a **verification step** where possible.
- Make the code-generation prompt more specific about the exact algorithm.

Let me also improve `improve()` to be more targeted.

```python
"""Version 2: More explicit code-generation prompts with algorithm hints, better extraction, verification."""

import re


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
    # Also try without newline after language tag
    blocks2 = re.findall(r'```(?:python)?\s*(.*?)```', reply, re.DOTALL)
    for b in blocks2:
        b = b.strip()
        if b:
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    # If no code found, return the whole reply stripped
    return reply.strip()


def solve(task, env):
    """Answer one task by having the small model write a Python program to compute it."""
    
    # Detect task type and add specific algorithm hints
    task_lower = task.lower()
    
    hint = ""
    if "base" in task_lower and ("convert" in task_lower or "conversion" in task_lower):
        hint = (
            "ALGORITHM: To convert from base B1 to base B2:\n"
            "1. Convert the number string from base B1 to an integer (use int(s, base) or manual).\n"
            "   For bases > 10, digits a-z represent 10-35.\n"
            "2. Convert that integer to the target base B2 manually:\n"
            "   While n > 0: digit = n % B2; n //= B2; map digit to char (0-9, then a-z).\n"
            "   Reverse the result.\n"
            "   If n == 0, result is '0'.\n"
        )
    elif "legs" in task_lower or "how many legs" in task_lower:
        hint = (
            "ALGORITHM: Count legs for each animal type:\n"
            "cows=4, starfish=0, giraffes=4, sheeps=4, insects=6, cats=4, woodlouses=14, spiders=8, tigers=4, "
            "dogs=4, horses=4, pigs=4, chickens=2, ducks=2, frogs=4, snakes=0, fish=0, birds=2, "
            "elephants=4, zebras=4, deer=4, rabbits=4, hamsters=4, mice=4, rats=4, bats=4, "
            "lizards=4, turtles=4, tortoises=4, crabs=8, lobsters=10, shrimp=10, barnacles=0, "
            "jellyfish=0, octopus=8, squid=10, worms=0, snails=0, slugs=0, ants=6, bees=6, "
            "butterflies=6, moths=6, flies=6, beetles=6, dragonflies=6, grasshoppers=6, "
            "crickets=6, mantises=6, cockroaches=6, termites=6, wasps=6, hornets=6.\n"
            "Parse the counts from the task and sum count*legs for each animal.\n"
        )
    elif "reverse" in task_lower and "list" in task_lower:
        hint = (
            "ALGORITHM: Split the list by commas (and spaces), reverse the order of the words, "
            "then join them back with ', ' (comma-space). Be careful to preserve the exact words.\n"
        )
    elif "friends" in task_lower or "how many" in task_lower:
        hint = (
            "ALGORITHM: Carefully parse the relationship. Count exactly what is asked. "
            "If asked how many friends of a certain gender someone has, include ALL friends of that gender "
            "in the shared group. Read the problem very carefully.\n"
        )
    
    prompt = (
        "You are a coding assistant. Write a SHORT Python program that solves the task below and "
        "prints ONLY the final answer (no explanation, no extra text, no 'Answer:' prefix).\n"
        "Use only the Python standard library. Keep it under 40 lines.\n"
        "Be very careful with arithmetic. Double-check your logic.\n\n"
    )
    if hint:
        prompt += hint + "\n"
    
    prompt += (
        "The task:\n" + task + "\n\n"
        "Write the Python code now. It must print exactly the final answer and nothing else."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try to run the code
    result = env.python(code)
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "")
    
    if stdout and not stderr:
        lines = [l.strip() for l in stdout.split("\n") if l.strip()]
        if lines:
            return lines[-1]
    
    # If code failed, try a second attempt with a slightly different prompt
    if stderr:
        prompt2 = (
            "Write a Python program that solves this task. Print ONLY the answer.\n"
            "Previous attempt failed with error: " + stderr[:200] + "\n\n"
            "Task:\n" + task + "\n\n"
            "Write corrected Python code. Print only the final answer."
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        stderr2 = result2.get("stderr", "")
        if stdout2 and not stderr2:
            lines2 = [l.strip() for l in stdout2.split("\n") if l.strip()]
            if lines2:
                return lines2[-1]
    
    # Fallback: ask small model directly
    direct_prompt = (
        task + "\n\n"
        "Reply with ONLY the final answer. No explanation, no prefix, no quotes. "
        "If it's a list, use the exact format requested."
    )
    answer = env.small(direct_prompt, temperature=0.0, max_tokens=150)
    answer = answer.strip()
    # Clean up
    if answer.startswith('"') and answer.endswith('"') and len(answer) > 1:
        answer = answer[1:-1]
    if answer.startswith("'") and answer.endswith("'") and len(answer) > 1:
        answer = answer[1:-1]
    # Remove common prefixes
    for prefix in ["Answer:", "answer:", "The answer is", "The answer is:"]:
        if answer.startswith(prefix):
            answer = answer[len(prefix):].strip()
    return answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"][:300] + "\nEXPECTED: " + r["expected"][:200] + "\nGOT: " + r["got"][:200]
        for r in wrong[:5]
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "Rewrite it so solve() gets more tasks right. The next version faces NEW task types.\n"
        "Improve the GENERAL method, not just the specific failures.\n\n"
        "KEY PRINCIPLES:\n"
        "1. The small model is weak at arithmetic and multi-step logic. Always have it write Python code.\n"
        "2. Give explicit algorithm hints in the prompt for known task types.\n"
        "3. If code fails, retry with the error message.\n"
        "4. Keep the fallback to direct answer as last resort.\n"
        "5. Improve extraction and cleanup of answers.\n\n"
        + env.doc
        + "\n\nCURRENT FILE:\n" + source
        + "\n\nSCORE: " + str(report["score"]) + "\n\n"
        + ("WRONG ANSWERS:\n" + cases if cases else "All correct!")
        + "\n\nReply with the complete new file in one ```python code block."
    )
    return extract_code(env.big(prompt))
```