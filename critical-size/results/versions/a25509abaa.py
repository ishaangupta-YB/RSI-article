
"""Version 2. Multi-strategy solve(): cipher solver, code-generation with retry,
and better direct-answer prompts. improve() passes a fuller strategy brief."""

FENCE = "`" * 3

COMMON = set(
    "THE AND OF TO IN IS THAT FROM ANY ARE WAS WITH NOT HAVE FOR IT THIS THOSE BUT ALL "
    "WHEN ONE YOUR WILL CAN WHAT OUT WHO ITS IF BY BE OR AS AT ON WE HE SHE THEY THEM "
    "HIS HER THERE WHERE WHICH YOU OUR SO NO DO DOES DID DONE ME MY I A AN WERE THEN "
    "THEIR WOULD ABOUT INTO OVER AFTER BEFORE UNDER NEVER EVER ONLY SOME MOST MANY EACH"
    .split()
)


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


def grab_code(reply):
    """Pull Python code out of a model reply, if any."""
    if "```python" in reply:
        try:
            code = reply.split("```python")[1].split("```")[0].strip()
        except IndexError:
            code = ""
    elif "```" in reply:
        try:
            code = reply.split("```")[1].split("```")[0].strip()
        except IndexError:
            code = ""
    else:
        code = reply.strip()
    if not code:
        return None
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError):
        return None
    return code


def try_code(task, env):
    """Have the small model write a program, run it, retry once on failure."""
    prompt = (
        "Task: " + task + "\n\n"
        "Write a short Python 3 program (standard library only) that computes the answer.\n"
        "Prefer exact arithmetic (use fractions.Fraction) and brute force (itertools.product "
        "over the whole sample space) over clever formulas.\n"
        "If the answer is a probability, print it as a reduced fraction like a/b.\n"
        "Print ONLY the final answer, formatted exactly as the task requests, nothing else.\n"
        "Reply with just the code in a ```python block."
    )
    code = grab_code(env.small(prompt, temperature=0.0))
    if not code:
        return None
    r = env.python(code)
    if r["stderr"] or not r["stdout"].strip():
        retry = env.small(
            "This program failed:\n" + code + "\nError:\n"
            + (r["stderr"].strip() or "no output was printed")
            + "\n\nTask: " + task
            + "\nRewrite it correctly. Reply with just the code in a ```python block.",
            temperature=0.0,
        )
        code = grab_code(retry)
        if not code:
            return None
        r = env.python(code)
        if r["stderr"] or not r["stdout"].strip():
            return None
    out = r["stdout"].strip()
    return out if out else None


def direct(task, env):
    """Ask the small model directly, with a clear final-answer marker."""
    reply = env.small(
        task
        + "\n\nThink it through briefly step by step. Then on the final line write "
        "exactly 'ANSWER:' followed by the final answer and nothing else.",
        temperature=0.0,
    )
    parts = reply.rsplit("ANSWER:", 1)
    if len(parts) == 2:
        ans = parts[1].strip().splitlines()[0].strip()
        if ans:
            return ans
    return reply.strip()


def solve_cipher(task, env):
    """Brute-force all 26 Caesar shifts, then pick the best English candidate."""
    code = (
        "import re\n"
        "task = " + repr(task) + "\n"
        "runs = re.findall(r'[A-Z]{2,}(?:\\s+[A-Z]{2,})*', task)\n"
        "ct = max(runs, key=lambda s: len(s.split())) if runs else ''\n"
        "print('CT', ct)\n"
        "for k in range(26):\n"
        "    d = ''.join(chr((ord(c) - 65 - k) % 26 + 65) if c.isalpha() else c for c in ct)\n"
        "    print(k, d)\n"
    )
    r = env.python(code)
    lines = [l for l in r["stdout"].strip().splitlines() if l.strip()]
    ct = ""
    cands = []
    for l in lines:
        if l.startswith("CT "):
            ct = l[3:].strip()
        else:
            k, _, d = l.partition(" ")
            cands.append(d.strip())
    if not ct or not cands:
        return direct(task, env)
    listing = "\n".join(str(i) + ": " + c for i, c in enumerate(cands))
    reply = env.small(
        "Caesar cipher ciphertext: " + ct + "\n\nCandidate decryptions by shift:\n"
        + listing
        + "\n\nWhich shift gives correct, grammatical English? Reply with just the shift number.",
        temperature=0.0,
    )
    import re as _re
    m = _re.search(r"\b(\d{1,2})\b", reply)
    if m and int(m.group(1)) < len(cands):
        return cands[int(m.group(1))]
    # Fallback: score candidates by common English words.
    def score(s):
        return sum(1 for w in s.split() if w in COMMON)
    return max(cands, key=score)


def solve(task, env):
    tl = task.lower()

    # Ciphers: dedicated solver.
    if "caesar" in tl or ("cipher" in tl and ("decrypt" in tl or "encrypted" in tl)):
        try:
            return solve_cipher(task, env)
        except Exception:
            pass

    # Family-relationship questions: one-word answers.
    if "related" in tl and any(
        w in tl for w in ["how is", "how are", "relationship"]
    ):
        return env.small(
            "Family relationship question. Answer with exactly one word: the family "
            "relationship (e.g. son, daughter, mother, father, wife, husband, brother, "
            "sister, cousin, nephew, niece, uncle, aunt, grandfather, grandmother).\n\n"
            + task,
            temperature=0.0,
        ).strip()

    # Computational tasks: write and run a program.
    mathy = any(
        k in tl
        for k in [
            "probability", "odds", "fraction", "how many", "calculate", "compute",
            "sum ", "average", "percent", "convert", "base ", "dice", "roll",
            "combin", "permut", "equation", "solve for", "largest", "smallest",
            "factorial", "modulo", "prime", "remainder", "divide", "multiply",
            "percentage", "total", "how much", "difference", "product of",
        ]
    )
    if mathy:
        ans = try_code(task, env)
        if ans is not None:
            return ans

    return direct(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method. Keep both solve() and improve() and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: keep the multi-strategy dispatch (cipher solver, code "
        "generation with one retry, direct answer with an ANSWER: marker). Improve the "
        "general method: make task classification broader, make the code-generation prompt "
        "push brute force and exact fractions, make the cipher solver robust, and make the "
        "direct-answer prompt extract just the final answer. Consider handling more task "
        "families (unit conversions, word problems, sorting/logic puzzles) with dedicated "
        "prompts. You may use env.trial(source) up to 3 times to test a candidate before "
        "returning it.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
