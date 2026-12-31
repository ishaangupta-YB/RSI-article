
FENCE = "`" * 3


def extract_code(reply):
    """Extract the first Python code block from a reply."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) >= 2:
            code = parts[1].split(FENCE, 1)[0].strip()
            try:
                compile(code, "candidate.py", "exec")
                return code
            except (SyntaxError, ValueError):
                pass
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            if i % 2 == 1:
                code = parts[i].strip()
                try:
                    compile(code, "candidate.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    return None


def extract_answer(text):
    """Extract a clean answer from model output."""
    if not text:
        return ""
    text = text.strip()
    # Remove quotes
    if (text.startswith('"') and text.endswith('"')) or \
       (text.startswith("'") and text.endswith("'")):
        text = text[1:-1].strip()
    # Remove trailing period
    if text.endswith('.'):
        text = text[:-1]
    return text


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Have small model write Python code to solve
    prompt = (
        "Write a short Python program that solves the task below. "
        "The program must compute the answer and print ONLY the final answer with print(). "
        "Do not print anything else. Do not copy any example from the task. "
        "Use only Python standard library.\n\n"
        "Task: " + task + "\n\n"
        "Reply with ONLY the Python code in a ```python code block. No explanation."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout:
                return extract_answer(stdout)
        except Exception:
            pass
    
    # Strategy 2: Try a different prompt for code
    prompt2 = (
        "Solve this task by writing a Python program. "
        "The program should calculate or determine the answer and print ONLY the answer.\n\n"
        "Task: " + task + "\n\n"
        "IMPORTANT: Compute the answer. Do not echo the question or any example. "
        "Print only the final answer, nothing else.\n"
        "Reply with ONLY Python code in a ```python code block."
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        try:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return extract_answer(stdout)
        except Exception:
            pass
    
    # Strategy 3: Ask directly for the answer
    fallback_prompt = (
        "Answer this question. Compute the answer if needed. "
        "Reply with ONLY the final answer, no explanation, no quotes, no period.\n\n"
        "Task: " + task
    )
    answer = env.small(fallback_prompt, temperature=0.0, max_tokens=100)
    return extract_answer(answer)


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
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both functions solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        "TOOLS:\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None): small weak model. "
        "At most 3 calls per task, 400 tokens each. Bad at arithmetic/spelling, decent at writing short Python.\n"
        "- env.python(code, stdin=\"\"): runs Python, returns {\"stdout\":..., \"stderr\":...}. "
        "Stdlib only, 4 sec, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7): large model. Only in improve(), at most 3 calls.\n"
        "- env.trial(source): runs candidate on 10 fresh tasks, returns report. Only in improve(), at most 3 calls.\n\n"
        "RULES:\n"
        "- solve() returns answer as string, compared by exact match after trimming.\n"
        "- improve() returns complete source code of next version.\n"
        "- Only stdlib, no network, nothing remembered between tasks.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "WRONG TASKS:\n" + cases + "\n\n"
        "Key principles:\n"
        "1. The small model is bad at arithmetic and reasoning but good at writing Python code. "
        "Always prefer having it write a Python program and run it via env.python().\n"
        "2. Be very explicit in prompts: 'compute the answer', 'print ONLY the final answer', "
        "'do not echo the question or examples'.\n"
        "3. If the first code attempt fails or gives suspicious output, try a second prompt with different wording.\n"
        "4. For counting tasks (letters, items, legs), make sure the code counts correctly.\n"
        "5. For transformation tasks (reverse, encode), make sure the code transforms the actual input, not an example.\n"
        "6. For relationship questions, the small model may just echo names - need better prompting or direct answer.\n"
        "7. For probability/combinatorics, use math.comb or fractions in the Python code.\n"
        "8. For hex arithmetic, make sure the code outputs in the requested format (e.g., 0x prefix, lowercase).\n"
        "9. Sometimes the model writes code that echoes an example instead of solving the actual task. "
        "Emphasize using the actual input from the task, not examples.\n"
        "10. For relationship questions, it might be better to ask directly rather than write code.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    code = extract_code(reply)
    if code:
        return code
    
    return source
