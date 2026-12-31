
"""Version 1: General-purpose solver with code-generation and verification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def _try_python_solution(task, env, code):
    """Run Python code that should print the answer. Return stdout or None."""
    try:
        result = env.python(code)
        if result.get("stdout"):
            return result["stdout"].strip()
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask the small model to write Python code to solve the task
    code_prompt = (
        "You are a Python programmer. Write a short Python program that solves the following task.\n"
        "The program should print ONLY the final answer (no explanation, no extra text).\n"
        "Use standard library only. The program will be run with python3.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the Python code in a ```python code block. The code should print the answer."
    )
    reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
    
    # Extract code from reply
    code = None
    parts = reply.split("```python")
    if len(parts) > 1:
        code = parts[1].split("```")[0].strip()
    elif "```" in reply:
        parts = reply.split("```")
        if len(parts) > 1:
            code = parts[1].strip()
    
    if code:
        # Make sure the code prints the answer
        if "print(" not in code:
            # Try to add a print statement
            lines = code.strip().split("\n")
            if lines:
                # Find the last assignment or expression
                for i in range(len(lines) - 1, -1, -1):
                    if "=" in lines[i] and not lines[i].strip().startswith("#"):
                        var_name = lines[i].split("=")[0].strip()
                        if var_name and var_name.isidentifier():
                            code += "\nprint(" + var_name + ")"
                        break
                else:
                    code += "\nprint(result)"
        
        answer = _try_python_solution(task, env, code)
        if answer:
            return answer
    
    # Strategy 2: Ask the small model directly for the answer
    direct_prompt = task + "\n\nReply with only the final answer. No explanation."
    answer = env.small(direct_prompt, temperature=0.0, max_tokens=200)
    
    if answer:
        # Clean up the answer
        answer = answer.strip()
        # Remove common prefixes
        for prefix in ["Answer:", "answer:", "The answer is", "Answer is", "Result:", "result:"]:
            if answer.startswith(prefix):
                answer = answer[len(prefix):].strip()
        return answer
    
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    # Analyze patterns in failures
    hints = ""
    if wrong:
        hints = "Key failure patterns to address:\n"
        for r in wrong:
            hints += "- Task type: " + r["task"][:100] + "\n  Expected: " + r["expected"] + ", Got: " + r["got"] + "\n"
        hints += "\nCommon issues: The small model is bad at arithmetic, base conversion, and complex reasoning. "
        hints += "Always prefer generating Python code to do the computation. "
        hints += "For hex/arithmetic: use Python's int() and format(). For base conversion: use int(x, base) and custom conversion. "
        hints += "For word problems: parse numbers and do arithmetic in code."
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\n" + hints
        + "\n\nKey improvements to make:\n"
        "1. Always try to generate Python code first for any computational task.\n"
        "2. For hex arithmetic: parse hex, do math, format back to hex with 0x prefix.\n"
        "3. For base conversion: use int(number, base) then convert to target base manually.\n"
        "4. For word problems with animals/people: extract numbers and compute in code.\n"
        "5. If code generation fails, fall back to direct answer.\n"
        "6. Clean up answers by removing prefixes like 'Answer:'.\n"
        "7. Use env.python to verify/execute generated code.\n"
        "8. Handle edge cases: negative numbers, leading zeros, case sensitivity.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
