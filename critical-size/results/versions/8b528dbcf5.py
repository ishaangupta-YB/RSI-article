
"""Version 2. Improved solve() with better code extraction, verification, and fallback strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
    """Extract Python code from a model reply, handling various formats."""
    if not reply:
        return None
    # Try fenced blocks first
    for marker in ["```python", "```py", "```"]:
        if marker in reply:
            try:
                code = reply.split(marker, 1)[1]
                # Find closing fence
                if "```" in code:
                    code = code.split("```", 1)[0]
                code = code.strip()
                if code:
                    return code
            except Exception:
                pass
    # No fence - try the whole thing if it looks like code
    stripped = reply.strip()
    if stripped.startswith(("import ", "from ", "def ", "print", "#", "for ", "if ", "x =", "n =")):
        return stripped
    return None


def run_script(env, code, stdin=""):
    """Run code and return (stdout, stderr) or (None, error)."""
    try:
        result = env.python(code, stdin=stdin)
        return result.get("stdout", ""), result.get("stderr", "")
    except Exception as e:
        return None, str(e)


def solve(task, env):
    """
    Multi-strategy solver:
    1. Ask small model to write a Python script that computes the answer.
    2. Run it, check output, retry with fixes if needed.
    3. Fall back to direct answer from small model.
    """
    # Strategy 1: code generation with verification
    prompt = (
        "Write a Python program that solves the following task and prints ONLY the final answer.\n"
        "Rules:\n"
        "- Use only the Python standard library.\n"
        "- Compute the answer programmatically (do not hardcode it).\n"
        "- Print exactly the answer string, nothing else (no labels, no extra lines).\n"
        "- If the task asks for a specific format (e.g. comma-separated, fraction, number), match it exactly.\n"
        "- Be careful with: probability (use fractions.Fraction for exact results), counting (list every item), "
        "reversing (use list slicing), dice sums (use itertools.product to enumerate outcomes).\n\n"
        f"Task: {task}\n\n"
        "Output only the Python code in a single ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    
    if code:
        out, err = run_script(env, code)
        if out and out.strip() and not err:
            answer = out.strip()
            # Sanity: single-line answer, not obviously wrong
            if "\n" not in answer and len(answer) < 500:
                return answer
        # Retry once with error feedback
        if err:
            fix_prompt = (
                f"The following Python code failed with an error.\n\n"
                f"Code:\n```python\n{code}\n```\n\n"
                f"Error:\n{err[:500]}\n\n"
                f"Fix the code so it prints ONLY the final answer for this task:\n{task}\n\n"
                "Output only the corrected Python code in a ```python code block."
            )
            reply2 = env.small(fix_prompt, temperature=0.0, max_tokens=400)
            code2 = extract_code(reply2)
            if code2:
                out2, err2 = run_script(env, code2)
                if out2 and out2.strip() and not err2:
                    answer = out2.strip()
                    if "\n" not in answer and len(answer) < 500:
                        return answer
    
    # Strategy 2: direct answer from small model
    direct_prompt = (
        f"Task: {task}\n\n"
        "Think step by step, then give ONLY the final answer with no explanation, no labels, no quotes. "
        "Match the exact format requested (e.g. a fraction like 1/60, a comma-separated list, a number)."
    )
    direct = env.small(direct_prompt, temperature=0.0, max_tokens=400)
    if direct:
        # Take last non-empty line as the answer
        lines = [l.strip() for l in direct.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1]
    return direct.strip() if direct else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey improvements to consider:\n"
        "- Small model is bad at mental arithmetic and spelling; always route computation through env.python.\n"
        "- For probability tasks, generate code using fractions.Fraction and itertools.product.\n"
        "- For counting tasks (legs, etc.), generate code with an explicit dict of item->count and sum.\n"
        "- For list-reversal tasks, generate code that splits the list and reverses it.\n"
        "- Validate the script output: single line, non-empty, no error.\n"
        "- If the script fails, retry once with the error message as feedback.\n"
        "- Fall back to a direct-answer prompt only if code generation fails twice.\n"
        "- Extraction must handle ```python, ```py, ``` fences, and plain code.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
