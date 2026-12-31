
"""Version 1: solve() routes between the small model and Python execution."""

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()

    # --- Arithmetic / probability / counting tasks: write code, run it, read the number. ---
    code_ish = any(k in t for k in [
        "probability", "odds", "fraction", "percent", "how many", "how much",
        "compute", "calculate", "sum of", "product of", "dice", "roll",
        "permutation", "combination", "prime", "divisor", "factorial",
        "average", "mean", "median", "modulo", "remainder", "digits",
    ])
    if code_ish:
        prompt = (
            "Write a short Python 3 program that prints the exact answer to this problem. "
            "Use only the standard library. Print ONLY the final answer (e.g. a reduced fraction like 1289/1920, "
            "or an integer) with no extra text. Do not print explanations.\n\n"
            "PROBLEM:\n" + task + "\n\nPython code:"
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
        code = reply
        if FENCE in code:
            try:
                code = extract(reply)
            except Exception:
                pass
        # strip stray prose lines before code
        lines = code.splitlines()
        start = 0
        for i, ln in enumerate(lines):
            if ln.strip().startswith(("import ", "from ", "def ", "print", "n ", "n=", "#")):
                start = i
                break
        code = "\n".join(lines[start:])
        try:
            out = env.python(code)
            ans = (out.get("stdout") or "").strip()
            if ans:
                # take last non-empty line
                for ln in reversed(ans.splitlines()):
                    if ln.strip():
                        return ln.strip()
        except Exception:
            pass

    # --- Caesar cipher decryption: brute-force in Python. ---
    if "caesar" in t or "cipher" in t or "decrypt" in t or "shift" in t:
        # find the ciphertext: text with uppercase words / spaces after a colon
        import re
        m = re.search(r"[A-Z]{2,}(?:\s+[A-Z]{2,})+(?:\s+[A-Z]+)?", task)
        if m:
            ct = m.group(0)
            code = (
                "ct = " + repr(ct) + "\n"
                "for s in range(26):\n"
                "    out = ''.join(chr((ord(c)-65-s)%26+65) if c.isalpha() else c for c in ct)\n"
                "    print(s, out)\n"
            )
            try:
                out = env.python(code)
                # pick the shift whose output looks most like English
                common = set("THE OF AND TO IN IS IT THAT FOR ON WITH AS WAS AT BY AN BE THIS FROM OR HAVE NOT BUT".split())
                best, best_score = None, -1
                for ln in (out.get("stdout") or "").splitlines():
                    parts = ln.split(" ", 1)
                    if len(parts) < 2:
                        continue
                    txt = parts[1]
                    score = sum(1 for w in txt.split() if w in common)
                    if score > best_score:
                        best_score, best = score, txt
                if best:
                    return best.strip()
            except Exception:
                pass

    # --- Relationship questions: ask small model with a tight instruction. ---
    if "related to" in t or "relationship" in t or "married to" in t:
        prompt = (
            "Read the family description and answer the relationship question with ONE word "
            "(e.g. son, daughter, mother, father, brother, sister, husband, wife, aunt, uncle, cousin).\n\n"
            + task + "\n\nOne-word answer:"
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=20)
        w = reply.strip().split()
        if w:
            return w[0].strip(".,!?").lower()

    # --- Fallback: ask the small model for a direct answer. ---
    reply = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200)
    return reply.strip()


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
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
