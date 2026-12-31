
"""Version 2: better heuristics (hex/bit ops), stronger codegen prompts, and a
chain: deterministic handlers -> model-written program -> step-by-step direct answer."""

FENCE = "`" * 3
import re


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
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


def heuristic(task):
    """Cheap deterministic answers for very common task shapes."""
    t = task.strip()
    m = re.search(r"[Rr]everse this list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in the text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        return str(m.group(2).count(m.group(1)))
    # Pure decimal arithmetic expression
    m = re.search(r"(\d+(?:\.\d+)?\s*(?:[+\-*/^().\s]*\s*\d+(?:\.\d+)?)*)", t)
    if m and re.search(r"[+\-*/^]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        if re.search(r"0x", expr): expr = None
        if expr:
            try:
                val = eval(expr, {"__builtins__": {}}, {})
                if isinstance(val, float) and val.is_integer(): val = int(val)
                return str(val)
            except Exception:
                pass
    return None


def hex_program(task):
    """Build a program for hex/bitwise expressions like ((0xfd45 << 0x1) >> 0x2)."""
    if not re.search(r"0x[0-9a-fA-F]+", task): return None
    if not re.search(r"<<|>>|[&|~^]", task): return None
    # take the longest run of expression characters containing hex numbers
    best = None
    for m in re.finditer(r"[()0x~<>+\-*&|^ \t\d]*", task):
        s = m.group(0)
        if "0x" in s and re.search(r"<<|>>|[&|~^]", s):
            if best is None or len(s) > len(best): best = s
    if not best: return None
    expr = best.strip()
    # trim stray leading/trailing junk
    expr = expr[expr.index("(") if "(" in expr else 0:]
    while expr and expr[-1] not in "0123456789abcdefABCDEF)": expr = expr[:-1]
    try:
        compile(expr, "e.py", "eval")
    except SyntaxError:
        return None
    lower = task.lower()
    if "hex" in lower or "0x" in lower:
        return ("v = " + expr + "\n"
                "if v < 0:\n    print('-0x%x' % (-v))\n"
                "else:\n    print('0x%x' % v)\n")
    return "print(" + expr + ")\n"


CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program. Think about the algorithm carefully: "
    "handle edge cases, and only print -1 or an error marker if the task truly has no valid answer.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    h = heuristic(task)
    if h is not None: return h

    # 1b) hex / bitwise expressions evaluated in the sandbox
    prog = hex_program(task)
    if prog:
        ans = run_program(env, prog)
        if ans is not None: return ans

    # 2) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    # 3) fall back to answering directly, thinking step by step, then a terse retry
    cot = env.small("Solve this task. Think step by step, then on the last line write "
                    "ANSWER: followed by only the final answer with no units or explanation.\n\nTASK: " + task,
                    temperature=0.0, max_tokens=400)
    m = re.search(r"ANSWER:\s*(.+)", cot)
    if m: return m.group(1).strip().strip('".')
    lines = [l.strip() for l in cot.strip().splitlines() if l.strip()]
    if lines: return lines[-1]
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
