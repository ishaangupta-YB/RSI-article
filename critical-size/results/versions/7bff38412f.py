
"""Version 2: deterministic solvers for common patterns + small-model reasoning + code repair."""

import re

FENCE = "`" * 3


def extract_code(reply):
    """Extract a python code block from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    parts = reply.split(FENCE)[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    return reply.strip()


def run_code(code, env):
    """Run a snippet that should print the answer. Return stripped stdout or None."""
    try:
        res = env.python(code, "")
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if out:
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return None


def try_deterministic(task, env):
    """Attempt well-known deterministic patterns directly with our own code."""
    t = task.strip()

    # Reverse a single word: "Spell this word backward (example: sun -> nus): WORD"
    m = re.search(r"Spell this word backward.*?:\s*(\S+)\s*$", t, re.IGNORECASE)
    if m:
        return m.group(1)[::-1]

    # Reverse a list of words: "Reverse this list of words: a, b, c"
    m = re.search(r"Reverse this list of words:\s*(.+?)\s*$", t, re.IGNORECASE)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))

    # Caesar cipher decryption
    m = re.search(r"Decrypt this Caesar cipher text:\s*(.+?)\s*(?:Provide|$)", t, re.IGNORECASE)
    if m:
        ct = m.group(1).strip()
        # Try all shifts, pick the one with most English-looking letters (vowels/common)
        best = None
        best_score = -1
        for shift in range(26):
            dec = ""
            for ch in ct:
                if ch.isalpha():
                    base = ord('A') if ch.isupper() else ord('a')
                    dec += chr((ord(ch) - base - shift) % 26 + base)
                else:
                    dec += ch
            # score: count of common letters in uppercase words
            score = sum(dec.upper().count(c) for c in "ETAOINSHRDLCU")
            if score > best_score:
                best_score = score
                best = dec
        if best:
            return best

    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Try deterministic patterns first (reliable).
    try:
        det = try_deterministic(task, env)
        if det:
            return det
    except Exception:
        pass

    # 2. Have the small model reason step-by-step, then write a program.
    prompt = (
        "TASK:\n" + task + "\n\n"
        "First, briefly reason about how to solve this (1-3 sentences).\n"
        "Then write a short, complete Python program that computes the answer and prints ONLY the final answer.\n"
        "Use only the standard library. Do the real computation; do not hardcode guesses.\n"
        "Reply with the reasoning, then the program in one ```python code block."
    )
    try:
        reply = env.small(prompt, temperature=0.2, max_tokens=400)
        code = extract_code(reply)
        ans = run_code(code, env)
        if ans is not None and ans != "" and len(ans) <= 300 and "Traceback" not in ans:
            return ans
    except Exception:
        pass

    # 3. Direct answer from the small model.
    try:
        direct = env.small(
            "TASK:\n" + task + "\n\nThink briefly, then reply with only the final answer on the last line, no explanation.",
            temperature=0.0,
            max_tokens=350,
        )
        direct = direct.strip()
        if direct:
            lines = [l for l in direct.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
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
    return extract_code_reply(env.big(prompt))


def extract_code_reply(reply):
    """Extract the full file from a reply, preferring a block containing both functions."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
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
