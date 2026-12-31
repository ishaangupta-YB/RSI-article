
"""Version 2. Improved answer extraction and computation."""

import re
import math
import json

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


def _try_python(env, code, stdin=""):
    """Run code, return stripped stdout or None on failure."""
    try:
        res = env.python(code, stdin)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        if out == "" and err:
            return None
        return out
    except Exception:
        return None


def _looks_computational(task):
    """Heuristics: does this task likely have a computable answer?"""
    t = task.lower()
    # Bit / hex / binary operations
    if re.search(r"0x[0-9a-f]+", task) or re.search(r"\b(bit|binary|hex|hexadecimal|twos|two's|shift|>>|<<|base-\d+|convert.*base)\b", t):
        return True
    # Counting things
    if re.search(r"\bhow many\b", t) or re.search(r"\bcount\b", t):
        return True
    # Arithmetic-y words
    if re.search(r"\b(sum|product|difference|average|mean|median|total|factor|prime|gcd|lcm|modulus|remainder|divisible|probability|odds)\b", t):
        return True
    # Dice / probability with fractions
    if re.search(r"\bdice\b|\bdice roll|\bodds\b|\bprobability\b|\bd[0-9]+\b", t):
        return True
    # Explicit math expression in parens at the end
    if re.search(r"\(\s*[-+*/().\s0-9a-fA-Fx]+\s*\)\s*$", task.strip()):
        return True
    # Legs / animals style word problems with numbers
    if re.search(r"\blegs\b", t) and re.search(r"\d", task):
        return True
    # Word problems with numbers
    if re.search(r"\d+\s+(students|people|boys|girls|friends)", t) and re.search(r"\b(total|how many)\b", t):
        return True
    return False


def _solve_computational(task, env):
    """
    Ask the small model to write a short Python program that prints the answer,
    then run it.  Up to 3 attempts.
    """
    prompt = (
        "Write a short Python program that computes the answer to the task below "
        "and prints ONLY the final answer (no extra text).\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- Print the exact final answer and nothing else.\n"
        "- If the answer is a fraction like a/b, print it as a/b.\n"
        "- If it is a decimal, print the full decimal.\n"
        "- If it is a hex value, print it in the form 0x... as requested.\n\n"
        "Reply with the program in a ```python code block."
    )
    for _ in range(3):
        try:
            reply = env.small(prompt, max_tokens=400)
        except Exception:
            break
        # extract code
        code = None
        if FENCE + "python" in reply:
            try:
                code = extract(reply)
            except Exception:
                code = None
        if code is None:
            # try to take anything that looks like code
            cand = reply
            if FENCE in cand:
                parts = cand.split(FENCE)
                if len(parts) > 2:
                    cand = parts[1]
            if "print" in cand:
                code = cand
        if code is None:
            continue
        out = _try_python(env, code)
        if out:
            # take last non-empty line
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    return None


def _extract_short_answer(text, task):
    """
    Extract a short, clean answer from text. Handles 'respond only with X' style.
    """
    if not text:
        return ""
    
    # Check if task asks for a specific format
    task_lower = task.lower()
    
    # "Respond only with the word" or similar
    if re.search(r"respond only with|reply only with|answer only with|give only", task_lower):
        # Get last non-empty line, strip to first word or short phrase
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if lines:
            ans = lines[-1]
            # Take first word if it's a relationship word
            words = ans.split()
            if words:
                return words[0].lower() if len(words[0]) < 20 else ans
        return ""
    
    # "comma-separated list"
    if re.search(r"comma-separated|comma separated", task_lower):
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if lines:
            return lines[-1]
    
    # Default: last non-empty line, cleaned
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines:
        ans = lines[-1]
        # Remove common prefixes
        ans = re.sub(r"^(answer|final answer|result)\s*[:=]\s*", "", ans, flags=re.I)
        return ans
    return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) If it looks computational, try to compute it.
    if _looks_computational(task):
        ans = _solve_computational(task, env)
        if ans:
            return ans

    # 2) Fallback: ask the small model directly
    prompt = (
        task.strip()
        + "\n\nThink step by step, then reply with ONLY the final answer "
        "on the last line, with no extra commentary after it."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        reply = ""
    if not reply:
        return ""
    
    return _extract_short_answer(reply, task)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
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
