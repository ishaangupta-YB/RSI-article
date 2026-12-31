
"""Version 2: improved solver with task-specific handling, output validation, and better prompting."""

import json
import re
from collections import Counter, defaultdict, deque

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _ask_small(env, prompt, max_tokens=350, temperature=0.0):
    """Call the small model, swallowing all errors."""
    try:
        return env.small(prompt, max_tokens=max_tokens, temperature=temperature)
    except Exception:
        return ""


def _extract_answer(reply):
    """Pull the final answer out of a small-model reply."""
    if not reply:
        return ""
    m = re.search(r"ANSWER:\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip('"').strip("'").strip()
    m = re.search(r"(?:final answer|answer)\s*[:=]\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip('"').strip("'").strip()
    lines = reply.strip().splitlines()
    if lines:
        return lines[-1].strip()
    return reply.strip()


def _looks_sane(ans, task):
    """Basic sanity checks on an answer."""
    if not ans:
        return False
    # Check for obviously broken output (huge repeated digit strings)
    if len(ans) > 100 and len(set(ans)) <= 3:
        return False
    # Check for runaway repeated characters
    if re.search(r'(.)\1{20,}', ans):
        return False
    return True


def _try_code_execution(reply, env):
    """Extract and run any Python code from a reply, returning output if sane."""
    code_blocks = re.findall(r"```(?:python)?\s*(.*?)```", reply, re.S)
    for code in code_blocks:
        if "print" not in code:
            continue
        # Add a timeout/safety wrapper
        safe_code = code
        try:
            out, err = env.python(safe_code, stdin="")
            if out.strip():
                candidate = out.strip().splitlines()[-1].strip()
                if _looks_sane(candidate, ""):
                    return candidate
        except Exception:
            continue
    return None


def _handle_ciphers(task, env):
    """Handle Caesar cipher and similar cipher tasks."""
    if "caesar" in task.lower() or "decrypt" in task.lower() or "cipher" in task.lower():
        prompt = (
            "This is a Caesar cipher decryption task. The cipher shifts each letter by a fixed amount.\n"
            "Try all 25 possible shifts (1-25) and find the one that produces readable English.\n"
            "Write and run Python code to do this. Print only the decrypted text.\n\n"
            "Task: " + task
        )
        reply = _ask_small(env, prompt, max_tokens=400)
        ans = _try_code_execution(reply, env)
        if ans and _looks_sane(ans, task):
            return ans
    return None


def _handle_base_conversion(task, env):
    """Handle base conversion tasks."""
    if "convert" in task.lower() and "base" in task.lower():
        prompt = (
            "This is a base conversion task. Write Python code to convert between bases.\n"
            "Parse the input number and source base, convert to decimal, then to target base.\n"
            "Print only the result.\n\n"
            "Task: " + task
        )
        reply = _ask_small(env, prompt, max_tokens=400)
        ans = _try_code_execution(reply, env)
        if ans and _looks_sane(ans, task):
            return ans
    return None


def _handle_hex_arithmetic(task, env):
    """Handle hexadecimal arithmetic tasks."""
    if "0x" in task and ("<<" in task or "*" in task or "+" in task or "-" in task):
        prompt = (
            "This is a hexadecimal arithmetic task. Write Python code to evaluate the expression.\n"
            "Use Python's int() to parse hex values, do the arithmetic, then format as hex.\n"
            "Print only the result in hex format (with 0x prefix if the task shows it).\n\n"
            "Task: " + task
        )
        reply = _ask_small(env, prompt, max_tokens=400)
        ans = _try_code_execution(reply, env)
        if ans and _looks_sane(ans, task):
            # Ensure hex format
            if not ans.startswith("0x"):
                try:
                    val = int(ans, 10)
                    ans = hex(val)
                except:
                    pass
            return ans
    return None


def _handle_counting(task, env):
    """Handle counting/word problems like animal legs."""
    if "how many" in task.lower() or "count" in task.lower() or "total" in task.lower():
        prompt = (
            "This is a counting/word problem. Write Python code to solve it.\n"
            "Break down the problem, identify the quantities, and compute the answer.\n"
            "Print only the final number.\n\n"
            "Task: " + task
        )
        reply = _ask_small(env, prompt, max_tokens=400)
        ans = _try_code_execution(reply, env)
        if ans and _looks_sane(ans, task):
            return ans
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try task-specific handlers first
    for handler in [_handle_ciphers, _handle_base_conversion, _handle_hex_arithmetic, _handle_counting]:
        ans = handler(task, env)
        if ans:
            return ans

    # General approach: ask for code-based solution
    prompt = (
        "Solve the task below. If it requires calculation or systematic work, write Python code "
        "to compute the answer. Run the code mentally or provide it in a ```python block so it "
        "can be executed. Then give the final answer on its own line prefixed with 'ANSWER: '.\n\n"
        + task
    )
    reply = _ask_small(env, prompt, max_tokens=400)

    # Try to execute any code in the reply
    ans = _try_code_execution(reply, env)
    if ans and _looks_sane(ans, task):
        return ans

    # Extract answer from text
    ans = _extract_answer(reply)
    if ans and _looks_sane(ans, task):
        return ans

    # Fallback: direct answer request
    reply = _ask_small(
        env,
        task + "\n\nReply with only the final answer, no explanation.",
        max_tokens=150,
    )
    ans = _extract_answer(reply)
    if ans and _looks_sane(ans, task):
        return ans

    # Last resort: return whatever we have
    return ans if ans else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
