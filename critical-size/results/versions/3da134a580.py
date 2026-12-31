
"""Version 2: richer deterministic handlers + model-written programs + reasoned fallback."""

FENCE = "`" * 3
import re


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
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [p.split(FENCE, 1)[0] for p in parts]
    if not cands:
        cands = [reply.split(FENCE + "python")[-1]]
    for c in cands:
        try:
            compile(c, "prog.py", "exec")
            if "print" in c: return c
        except (SyntaxError, ValueError):
            continue
    try:
        compile(reply, "prog.py", "exec")
        if "print" in reply: return reply
    except (SyntaxError, ValueError):
        pass
    return None


def to_base(n, b):
    if n == 0: return "0"
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = ""
    while n:
        out = digs[n % b] + out
        n //= b
    return ("-" if neg else "") + out


def heuristic(task):
    """Cheap deterministic answers for common task shapes."""
    t = task.strip()
    # Reverse a comma-separated list of words
    m = re.search(r"[Rr]everse (?:this |the )?(?:list of )?words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    # Count occurrences of a letter in a text
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in (.+?)[\?\.\s]*$', t, re.S)
    if m and ("'" in m.group(2) or '"' in m.group(2)):
        letter, text = m.group(1), m.group(2)
        return str(text.count(letter))
    # Base conversion
    m = re.search(r"base[- ]?(\d+)[^\n]*?number\s+([0-9a-zA-Z]+)\s+to\s+base[- ]?(\d+)", t, re.I)
    if m:
        try:
            b1, s, b2 = int(m.group(1)), m.group(2), int(m.group(3))
            return to_base(int(s, b1), b2)
        except Exception:
            pass
    # Pure arithmetic expression
    m = re.search(r"(\d[\d\s]*(?:[+\-*/^().\s]*\d[\d\s]*)+)", t)
    if m and re.search(r"[+\-*/^]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer(): val = int(val)
            return str(val)
        except Exception:
            pass
    return None


CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it.\n"
    "Rules:\n"
    "- The program must print ONLY the final answer (exactly as it should be written), with no\n"
    "  explanation, no labels, no units, and no extra text. It must not read any input.\n"
    "- Use only the standard library. Hard-code all data from the task into the program.\n"
    "- Compute carefully: for probabilities and fractions use exact arithmetic (fractions.Fraction\n"
    "  or integer counting), then print as a plain decimal if the task shows decimals, otherwise\n"
    "  print the exact value.\n"
    "- For word problems, translate each sentence into code step by step.\n\n"
    "TASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return "\n".join(lines) if len(lines) == 1 else lines[-1]


def direct(env, task):
    """Last resort: ask the small model to reason then emit 'Answer: X'."""
    prompt = ("Solve this task step by step, then give the final answer.\n\nTASK: " + task +
              "\n\nEnd your reply with a line of the form: Answer: <final answer>")
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    m = list(re.finditer(r"[Aa]nswer\s*[:\-]?\s*(.+)", reply))
    if m:
        return m[-1].group(1).strip().strip('"').strip()
    return reply.strip().splitlines()[-1].strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    h = heuristic(task)
    if h is not None: return h

    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        r = env.python(code)
        err = ((r.get("stderr") or "").strip() or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nA previous attempt was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    try:
        return direct(env, task)
    except Exception:
        return env.small(task + "\n\nReply with only the final answer, nothing else.",
                         temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
