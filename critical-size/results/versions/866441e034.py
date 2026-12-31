"""Version 2, self-improved. Better prompting, format handling, and verification."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    # Try fenced code blocks first
    if FENCE + "python" in reply:
        idx = reply.index(FENCE + "python") + len(FENCE + "python")
        rest = reply[idx:]
        if FENCE in rest:
            end_idx = rest.index(FENCE)
            whole = rest[:end_idx].strip()
            if whole:
                try:
                    compile(whole, "code.py", "exec")
                    return whole
                except (SyntaxError, ValueError):
                    pass
    
    # Try any fenced block
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            if block.startswith("python"):
                block = block[6:].strip()
            if block:
                try:
                    compile(block, "code.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    
    # No fence: try to find code-like lines
    lines = reply.strip().split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(('print(', 'import ', 'from ', 'def ', 'class ', 'x =', 'y =', 'z =', 'result', 'answer', 'n =', 'total', 'count', 'num', 'den', 'prob', 'frac', 'import math', 'import fractions')):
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
    
    # If it looks like pure code (has print or =), return it
    if 'print(' in reply or 'import ' in reply:
        return reply.strip()
    
    return reply.strip()


def solve(task, env):
    """Answer one task. Use small model to write Python, then execute it."""
    
    # Determine if this is likely a computation task or a reasoning/knowledge task
    task_lower = task.lower()
    is_computation = any(kw in task_lower for kw in [
        'how many', 'how much', 'calculate', 'compute', 'what is the value',
        'evaluate', 'solve for', 'find the', 'probability', 'odds', 'fraction',
        'hex', 'binary', 'octal', 'decimal', '<<', '>>', '&', '|', '^',
        'pounds', 'feet', 'miles', 'hours', 'minutes', 'dollars', 'cents',
        'sum', 'product', 'average', 'total', 'per', 'each', 'times',
        '0x', '0b', '0o', 'd20', 'd6', 'd8', 'd10', 'd12', 'd4', 'd100',
    ])
    
    # For non-computation tasks, ask directly
    if not is_computation:
        prompt = (
            "Answer the following question. Be precise and concise.\n"
            "If the question asks for a specific word or term, give just that word.\n"
            "If the question asks for a relationship, give the relationship word (e.g., husband, wife, mother, father, brother, sister).\n"
            "Reply with ONLY the final answer, no extra text.\n\n"
            + task
        )
        direct = env.small(prompt, temperature=0.0, max_tokens=150)
        return direct.strip()
    
    # For computation tasks, ask the small model to write Python code
    prompt = (
        "Write a short Python program that computes the answer to the task below.\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- Print ONLY the final answer on the last line, with no extra text, labels, or units.\n"
        "- Be very careful with the arithmetic. Double-check your formula.\n"
        "- If the task asks for a hex value with 0x prefix, include the 0x prefix.\n"
        "- If the task asks for a reduced fraction, use the fractions module to reduce it and print as 'numerator/denominator'.\n"
        "- If the task asks for a probability as a fraction, compute it exactly using fractions.\n"
        "- Do NOT print intermediate results. Only the final answer.\n"
        "- If the answer should be an integer, print an integer (no decimal point).\n\n"
        "Task: " + task + "\n\n"
        "Python code (just the code, no explanation):"
    )
    
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(code)
    
    # Execute the code
    answer = None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        if stdout:
            lines = [l.strip() for l in stdout.split('\n') if l.strip()]
            if lines:
                answer = lines[-1].strip()
    except Exception:
        pass
    
    # Check if answer looks reasonable
    if answer:
        # Check for suspicious values
        try:
            val = float(answer)
            # If task expects positive but we got negative, retry
            if val < 0 and any(kw in task_lower for kw in ['how many', 'how much', 'pounds', 'feet', 'miles', 'total', 'sum']):
                answer = None
        except (ValueError, TypeError):
            pass
        
        # If answer is a float but task asks for fraction, retry
        if answer and '/' in task and '.' in answer and 'fraction' in task_lower:
            answer = None
    
    if answer:
        return answer
    
    # Retry with a more explicit prompt
    retry_prompt = (
        "Solve this by writing Python code. Be extremely careful with the math.\n"
        "Show your formula in a comment, then compute and print ONLY the final answer.\n"
        "The answer must be printed as the very last line of output.\n\n"
        "Task: " + task + "\n\n"
        "Python code:"
    )
    code2 = env.small(retry_prompt, temperature=0.0, max_tokens=350)
    code2 = extract_code(code2)
    
    try:
        result = env.python(code2)
        stdout = result.get("stdout", "").strip()
        if stdout:
            lines = [l.strip() for l in stdout.split('\n') if l.strip()]
            if lines:
                ans2 = lines[-1].strip()
                # Sanity check
                try:
                    val = float(ans2)
                    if val < 0 and any(kw in task_lower for kw in ['how many', 'how much', 'pounds', 'feet', 'miles', 'total', 'sum']):
                        pass
                    else:
                        return ans2
                except (ValueError, TypeError):
                    return ans2
    except Exception:
        pass
    
    # Final fallback: direct answer
    direct = env.small(task + "\n\nReply with only the final answer, no extra text.", temperature=0.0, max_tokens=100)
    return direct.strip()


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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "KEY INSIGHT: The small model is bad at mental math but decent at writing Python. "
        "So solve() should ask the small model to write Python code that computes the answer, then execute that code with env.python().\n"
        "Make sure the Python code prints ONLY the final answer.\n"
        "Handle format carefully: hex needs 0x prefix, fractions should be reduced, integers should not have decimal points.\n"
        "For non-computation tasks (relationships, logic, knowledge), ask the small model directly.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    return extract_code(reply)