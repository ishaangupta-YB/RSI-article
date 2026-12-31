
"""Version 2. Improved solve() with multi-strategy approach: code execution, direct reasoning, and verification."""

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


def _extract_code(reply):
    """Extract Python code from a reply, handling various formats."""
    if not reply:
        return None
    # Try fenced code blocks first
    if "```python" in reply:
        try:
            return reply.split("```python")[1].split("```")[0].strip()
        except IndexError:
            pass
    if "```" in reply:
        try:
            return reply.split("```")[1].split("```")[0].strip()
        except IndexError:
            pass
    # Otherwise return as-is if it looks like code
    return reply.strip()


def solve(task, env):
    """
    Multi-strategy solver:
    1. Detect task type and route to specialized handling
    2. Use small model to generate Python code, execute and verify
    3. For simple/ambiguous tasks, ask small model directly
    4. Use verification to catch obvious errors
    """
    tl = task.lower()

    # --- Strategy A: Caesar cipher / ROT decryption (small model is bad at this) ---
    if "caesar" in tl or "cipher" in tl or "decrypt" in tl:
        # Extract the cipher text
        import re
        # Try to find the ciphertext after a colon
        m = re.search(r"cipher\s*text[:\s]+(.+?)(?:\.\s*Provide|\.$|$)", task, re.IGNORECASE | re.DOTALL)
        cipher = m.group(1).strip() if m else None
        if not cipher:
            # Try last line
            lines = [l.strip() for l in task.split("\n") if l.strip()]
            for l in reversed(lines):
                if len(l) > 10 and any(c.isalpha() for c in l):
                    cipher = l
                    break
        if cipher:
            code = (
                "cipher = " + repr(cipher) + "\n"
                "def caesar(s, shift):\n"
                "    out = []\n"
                "    for ch in s:\n"
                "        if ch.isalpha():\n"
                "            base = 65 if ch.isupper() else 97\n"
                "            out.append(chr((ord(ch) - base - shift) % 26 + base))\n"
                "        else:\n"
                "            out.append(ch)\n"
                "    return ''.join(out)\n"
                "best = None\n"
                "for shift in range(26):\n"
                "    d = caesar(cipher, shift)\n"
                "    # score by common English letters\n"
                "    score = sum(d.upper().count(c) for c in 'ETAOINSHRDLCUMWFGYPBVKJXQZ')\n"
                "    if best is None or score > best[0]:\n"
                "        best = (score, d)\n"
                "print(best[1])\n"
            )
            r = env.python(code)
            if r["stdout"].strip():
                return r["stdout"].strip()

    # --- Strategy B: Kinship / relationship reasoning ---
    if any(w in tl for w in ["married", "child", "father", "mother", "son", "daughter", "brother", "sister", "relationship"]):
        # Ask small model to write code building a family graph
        prompt = (
            "Task: " + task + "\n\n"
            "Write Python code that models the family relationships described and computes the answer. "
            "Build a dictionary of relationships (parent, spouse) and infer the requested relationship. "
            "Print ONLY the final answer word (e.g., 'father', 'mother', 'son', 'daughter', 'brother', 'sister', 'uncle', 'aunt', 'cousin', 'grandfather', 'grandmother')."
        )
        reply = env.small(prompt, temperature=0.0)
        code = _extract_code(reply)
        if code:
            r = env.python(code)
            if r["stdout"].strip() and not r["stderr"]:
                ans = r["stdout"].strip().split("\n")[-1].strip()
                if ans and len(ans.split()) <= 3 and ans.lower() not in ("married", "spouse"):
                    return ans
        # Fallback: ask small model directly with careful wording
        reply = env.small(
            task + "\n\nRespond with ONLY the single relationship word (e.g., father, mother, son, daughter, brother, sister, uncle, aunt, cousin, grandfather, grandmother, husband, wife).",
            temperature=0.0
        )
        ans = reply.strip().split("\n")[0].strip().strip(".").lower()
        if ans:
            return ans

    # --- Strategy C: Arithmetic / hex / bit operations ---
    if any(w in tl for w in ["0x", "hex", "bit", ">>", "<<", "&", "|", "xor", "signed"]):
        # Ask small model to write Python that evaluates the expression
        prompt = (
            "Task: " + task + "\n\n"
            "Write Python code that evaluates the expression exactly as described. "
            "For hex output, use hex() and ensure the result is formatted as 0x... with no leading zeros beyond needed. "
            "Print ONLY the final answer."
        )
        reply = env.small(prompt, temperature=0.0)
        code = _extract_code(reply)
        if code:
            r = env.python(code)
            if r["stdout"].strip() and not r["stderr"]:
                return r["stdout"].strip().split("\n")[-1].strip()

    # --- Strategy D: Word problem arithmetic ---
    # Ask small model to write code that computes the answer
    prompt = (
        "Task: " + task + "\n\n"
        "Write a Python script that computes the exact answer. "
        "Read the problem carefully, extract all numbers, and perform the arithmetic. "
        "Print ONLY the final answer (a number or short string, no units, no explanation)."
    )
    reply = env.small(prompt, temperature=0.0)
    code = _extract_code(reply)
    if code:
        r = env.python(code)
        if r["stdout"].strip() and not r["stderr"]:
            ans = r["stdout"].strip().split("\n")[-1].strip()
            if ans:
                return ans
        # Retry once with stricter instructions
        reply = env.small(
            "Write ONLY Python code (no markdown, no explanation) that solves this and prints the final answer:\n" + task,
            temperature=0.0
        )
        code = _extract_code(reply)
        if code:
            r = env.python(code)
            if r["stdout"].strip() and not r["stderr"]:
                ans = r["stdout"].strip().split("\n")[-1].strip()
                if ans:
                    return ans

    # --- Fallback: direct answer from small model ---
    reply = env.small(
        task + "\n\nReply with ONLY the final answer, no explanation.",
        temperature=0.0
    )
    return reply.strip().split("\n")[0].strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"][:500] + "\nEXPECTED: " + str(r["expected"])[:200] + "\nGOT: " + str(r["got"])[:200]
        for r in wrong[:8]
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey improvements to make:\n"
        + "- Detect task type (cipher, kinship, arithmetic, hex/bit ops, word problems) and route to specialized handlers\n"
        + "- For Caesar ciphers, brute-force all 26 shifts and score by English letter frequency\n"
        + "- For kinship, build a family graph in Python\n"
        + "- For arithmetic/hex, generate code that evaluates the expression and prints the formatted result\n"
        + "- Always verify the small model's code output is non-empty and sensible before returning\n"
        + "- Use env.python aggressively for anything computational; use env.small only for code generation or simple direct answers\n"
        + "- Keep at most 3 small calls and 6 python runs per task\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
