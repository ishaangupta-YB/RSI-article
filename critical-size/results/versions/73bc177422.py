
"""Version 2. Multi-strategy solve(): deterministic arithmetic eval, cipher brute-force,
robust code generation + execution, then a direct-answer fallback."""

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


def code_blocks(reply):
    """Extract candidate code snippets from a model reply."""
    if "```" in reply:
        out = []
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b[:6].lower() == "python": b = b[6:]
            out.append(b.strip())
        return out
    return [reply.strip()]


MATH_CHARS = set("0123456789abcdefABCDEFxX+-*/%()<>^|&~ ")


def try_math(task):
    """Deterministically evaluate an arithmetic expression embedded in the task.
    Only used for hex/binary style tasks, where the weak model is unreliable."""
    low = task.lower()
    if not ("0x" in low or "hex" in low or "binar" in low):
        return None
    cands = []
    for m in re.findall(r"[0-9a-fA-FxX()][0-9a-fA-FxX+\-*/%()<>=^|&~ ]*", task):
        s = m.strip()
        if (len(s) >= 6 and any(c in s for c in "+-*/%^")
                and any(c.isdigit() for c in s) and set(s) <= MATH_CHARS):
            cands.append(s)
    if not cands:
        return None
    expr = max(cands, key=len)
    try:
        val = eval(expr, {"__builtins__": {}}, {})
        if not isinstance(val, int):
            return None
    except Exception:
        return None
    if "hex" in low:
        return hex(val)          # hex(-3) == '-0x3', the requested negative format
    if "binar" in low:
        return bin(val)
    return str(val)


def try_cipher(task, env):
    """Brute-force Caesar/ROT shifts and pick the most English-looking plaintext."""
    low = task.lower()
    if not any(k in low for k in ("caesar", "cipher", "decrypt")):
        return None
    m = re.search(r"(?:text|message)\s*(?:is)?\s*[:\-]?\s*([A-Za-z][A-Za-z \n\t]*)", task)
    if not m:
        return None
    ct = re.sub(r"\s+", " ", m.group(1)).strip()
    ct = re.split(r"(?i)\s+(?:provide|respond|reply|give|what|answer|output|explain)\b", ct)[0].strip()
    if not ct:
        return None
    script = (
        "ct = " + repr(ct) + "\n"
        "words = ['THE','AND','TION','ING','THAT','WITH','HAVE','FROM','THIS','MENT']\n"
        "best = None; bs = -1\n"
        "for s in range(26):\n"
        "    p = ''.join(chr((ord(c.lower())-97-s)%26+97) if c.isalpha() else c for c in ct)\n"
        "    up = p.upper()\n"
        "    sc = sum(up.count(w) for w in words)\n"
        "    if sc > bs: bs = sc; best = p\n"
        "print(best)\n"
    )
    try:
        r = env.python(script)
    except Exception:
        return None
    out = r["stdout"].strip()
    return out if out and not r["stderr"] else None


def solve(task, env):
    """Answer one task with a layered strategy."""
    t = task.strip()

    # 1. Deterministic arithmetic (hex/binary expression tasks).
    a = try_math(t)
    if a is not None:
        return a

    # 2. Caesar-style ciphers: brute force in Python, no model calls.
    c = try_cipher(t, env)
    if c is not None:
        return c

    # 3. Code generation: have the small model write a program, run it.
    for temp, extra in ((0.0, ""), (0.3,
            " Double-check the exact output format the task requests (units, base, wording).")):
        prompt = (
            "Task: " + t + "\n\n"
            "Write a short Python 3 program (standard library only) that computes the answer "
            "to this task and prints it. Perform all calculation in code, never in your head. "
            "The program must print ONLY the final answer, exactly in the format the task "
            "requests, and nothing else. " + extra
        )
        reply = env.small(prompt, temperature=temp)
        for code in code_blocks(reply):
            if not code:
                continue
            try:
                r = env.python(code)
            except Exception:
                continue
            out = r["stdout"].strip()
            if out and not r["stderr"] and len(out) <= 300:
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                return lines[-1] if lines else out

    # 4. Direct-answer fallback.
    ans = env.small(
        "Task: " + t + "\n\nReply with only the final answer: no explanation, no working, "
        "no extra words. If the task asks for a word or a name, reply with exactly that word or name.",
        temperature=0.0)
    ans = ans.strip()
    return ans if ans else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes on the current design:\n"
        "- solve() layers strategies: (1) deterministic eval of hex/binary arithmetic expressions found in the task, "
        "(2) brute-force Caesar cipher cracking with env.python, (3) asking env.small to write a Python program which "
        "env.python executes (two attempts), (4) a direct-answer fallback from env.small.\n"
        "- Keep this layering. Strengthen the general method: make code extraction robust (handle fenced and unfenced "
        "replies, skip blocks that fail to compile), sanity-check outputs (reject empty, erroring, or absurdly long "
        "outputs and fall through to the next strategy), and make prompts demand the exact requested output format.\n"
        "- Stay within the tool limits: at most 3 env.small calls and 6 env.python calls per task.\n"
        "- Do not overfit to the listed tasks; improve general handling of math, word problems, ciphers, and "
        "short-reasoning questions.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
