
"""Version 2. Improved answer extraction, better computational detection, and
stronger prompts for the small model."""

import re
import math
import json

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # No explicit python fence; try any fence
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [FENCE.join(parts).rsplit(FENCE, 1)[0]] + [
            p.split(FENCE, 1)[0] for p in parts
        ]
    else:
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


# ---------------------------------------------------------------------------
# Answer extraction from a model reply
# ---------------------------------------------------------------------------

def _extract_answer(reply, task=""):
    """Pull the most likely final answer out of a free-form reply."""
    if not reply:
        return ""
    reply = reply.strip()

    # 1) Look for a line that starts with "Answer:" or similar
    m = re.search(
        r"(?:final\s+answer|answer)\s*[:=]\s*(.+)", reply, re.I
    )
    if m:
        val = m.group(1).strip()
        # take just the first line of it
        val = val.splitlines()[0].strip()
        if val:
            return val

    # 2) Look for text after "is:" at end of a sentence
    m = re.search(r"\bis\s*:\s*(.+)$", reply.strip(), re.I | re.M)
    if m:
        val = m.group(1).strip().splitlines()[0].strip()
        if val:
            return val

    # 3) Take the last non-empty line, but strip trailing punctuation
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        last = lines[-1]
        # strip trailing period / colon if not part of a number
        last = re.sub(r"[.:;]$", "", last) if not re.match(r"^[0-9a-fA-FxX.\-]+$", last) else last
        return last
    return reply


# ---------------------------------------------------------------------------
# Computational detection
# ---------------------------------------------------------------------------

def _looks_computational(task):
    """Heuristics: does this task likely have a computable answer?"""
    t = task.lower()
    # Bit / hex / binary operations
    if re.search(r"0x[0-9a-f]+", task):
        return True
    if re.search(r"\b(bit|binary|hex|hexadecimal|two'?s?\s*complement|shift|>>|<<)\b", t):
        return True
    # Counting things
    if re.search(r"\bhow many\b", t) or re.search(r"\bcount\b", t):
        return True
    # Arithmetic-y words
    if re.search(r"\b(sum|product|difference|average|mean|median|total|factor|prime|gcd|lcm|modulus|remainder|divisible)\b", t):
        return True
    # Dice / probability with fractions
    if re.search(r"\bdice\b|\bodds\b|\bprobability\b|\bd[0-9]+\b", t):
        return True
    # Legs / animals style word problems with numbers
    if re.search(r"\blegs\b", t) and re.search(r"\d", task):
        return True
    # Reversal / transformation tasks that are easy to program
    if re.search(r"\breverse\b|\bspell\b.*\bbackward\b|\bbackward\b", t):
        return True
    # Caesar / cipher
    if re.search(r"caesar|cipher|decrypt|encrypt", t):
        return True
    # Alternating / swap problems
    if re.search(r"\bswap", t) and re.search(r"\bminimum\b|\bmin\b", t):
        return True
    # Explicit math expression in parens at the end
    if re.search(r"\(\s*[-+*/().\s0-9a-fA-Fx]+\s*\)\s*$", task.strip()):
        return True
    return False


# ---------------------------------------------------------------------------
# Ask the small model to write a program
# ---------------------------------------------------------------------------

_CODE_PROMPT = (
    "Write a short Python program that computes the answer to the task below "
    "and prints ONLY the final answer (no extra text, no labels).\n\n"
    "TASK:\n{task}\n\n"
    "Rules:\n"
    "- Use only the standard library.\n"
    "- Print the exact final answer and nothing else.\n"
    "- If the answer is a fraction like a/b, print it as a/b.\n"
    "- If it is a hex value, print it in the form 0x... as requested.\n"
    "- If the task asks for a comma-separated list, print exactly that.\n\n"
    "Reply with the program in a ```python code block."
)


def _extract_code(reply):
    """Pull a python code block (or anything that looks like code) from a reply."""
    if FENCE + "python" in reply:
        try:
            return extract(reply)
        except Exception:
            pass
    # Any fenced block
    if FENCE in reply:
        chunks = reply.split(FENCE)
        # odd indices are inside fences
        for i in range(1, len(chunks), 2):
            cand = chunks[i]
            if cand.startswith("python"):
                cand = cand[6:]
            if "print" in cand:
                return cand
    # Bare code with print
    if "print" in reply and "def " not in reply:
        return reply
    return None


def _solve_computational(task, env):
    """Ask the small model to write a short Python program, then run it."""
    prompt = _CODE_PROMPT.format(task=task)
    for _ in range(3):
        try:
            reply = env.small(prompt, max_tokens=400)
        except Exception:
            break
        code = _extract_code(reply)
        if code is None:
            continue
        out = _try_python(env, code)
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    return None


# ---------------------------------------------------------------------------
# Direct small-model answer with better extraction
# ---------------------------------------------------------------------------

def _solve_direct(task, env):
    prompt = (
        task.strip()
        + "\n\nThink step by step, then reply with ONLY the final answer "
        "on the last line, with no extra commentary after it."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        reply = ""
    return _extract_answer(reply, task)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) If it looks computational, try to compute it.
    if _looks_computational(task):
        ans = _solve_computational(task, env)
        if ans:
            return ans

    # 2) Fallback: ask the small model directly.
    ans = _solve_direct(task, env)
    if ans:
        return ans
    return ""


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
