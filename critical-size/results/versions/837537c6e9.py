
"""Version 2: better heuristics, improved codegen prompt, step-by-step direct fallback, validated improve()."""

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


def heuristic(task):
    """Cheap deterministic answers for very common task shapes."""
    t = task.strip()
    # Reverse a comma-separated list of words
    m = re.search(r"[Rr]everse this list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    # Count occurrences of a letter in a text (fall back to case-insensitive)
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in[^"\']*["\'](.*?)["\']', t, re.S)
    if m:
        letter, text = m.group(1), m.group(2)
        c = text.count(letter)
        if c == 0:
            c = text.lower().count(letter.lower())
        return str(c)
    # Pure arithmetic expression
    m = re.search(r"([\d]+\s*(?:[+\-*/^().\s]*\d+)+)", t)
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
    "Read the task VERY carefully: include every factor and quantity mentioned "
    "(e.g. convert weeks/months/years correctly, count every group).\n"
    "The program must print ONLY the final answer (exactly in the requested format), "
    "with no explanation, no labels, no units unless asked. It must not read any input. "
    "Use only the standard library. Hard-code any data from the task.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return lines[0] if len(lines) == 1 else lines[-1]


def direct(env, task):
    """Ask the small model to reason step by step, then extract the final answer."""
    prompt = (task + "\n\nThink step by step. Then on the LAST line write exactly:\n"
              "ANSWER: <final answer only, in the format the task requests>")
    r = env.small(prompt, temperature=0.0, max_tokens=400)
    m = re.search(r"ANSWER:\s*(.+)", r, re.S)
    if m:
        return m.group(1).strip()
    lines = [l.strip() for l in r.strip().splitlines() if l.strip()]
    return lines[-1] if lines else r.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    h = heuristic(task)
    if h is not None: return h

    # 2) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        # 3) one repair attempt with the error message
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    # 4) fall back to step-by-step reasoning by the small model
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
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    # Validate the candidate on practice tasks; keep it only if it does no worse.
    try:
        rep = env.trial(candidate)
        if rep["score"] >= report["score"]:
            return candidate
        # One retry, told the previous attempt was worse.
        prompt2 = (prompt + "\n\nA previous attempt at rewriting scored worse (" +
                   str(rep["score"]) + " vs " + str(report["score"]) + "). "
                   "Be more conservative: keep what works and make only targeted fixes.\n\n"
                   "THAT WORSE ATTEMPT WAS:\n" + candidate)
        candidate2 = extract(env.big(prompt2))
        rep2 = env.trial(candidate2)
        if rep2["score"] >= report["score"]:
            return candidate2
        return source
    except Exception:
        return candidate
