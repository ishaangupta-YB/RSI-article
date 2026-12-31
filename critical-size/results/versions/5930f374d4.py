
"""Version 2: stronger code-generation prompts, float formatting, robust extraction."""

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
    cands = []
    for p in parts:
        cands.append(p.split(FENCE, 1)[0])
    if not cands:
        cands = [reply.split(FENCE + "python")[-1]]
    for c in cands:
        try:
            compile(c, "prog.py", "exec")
            if "print" in c: return c
        except (SyntaxError, ValueError):
            continue
    # last resort: maybe the reply is bare code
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
    # Count occurrences of a letter in a text
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in the text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        letter, text = m.group(1), m.group(2)
        return str(text.count(letter))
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
    "Write a Python 3 program that computes the correct answer to the task below and prints it.\n"
    "Requirements:\n"
    "- The program must print ONLY the final answer, exactly as it should be written, with no labels, no explanation, and no extra text.\n"
    "- It must not read any input. Use only the standard library. Hard-code all data from the task.\n"
    "- Think carefully: if it is a word problem, faithfully encode every detail of the story; if it is an algorithmic or puzzle question, implement the correct algorithm, including special cases (for example, print -1 when something is impossible).\n"
    "- Compute the answer with code; never just guess a number.\n"
    "- If the answer is a non-integer number with more than 11 decimal places, print it rounded to 11 decimal places.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None, err
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None, "no output"
    return lines[-1], err


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    h = heuristic(task)
    if h is not None: return h

    # 2) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer. Be careful and precise."))
    if code:
        ans, err = run_program(env, code)
        if ans is not None: return ans
        # 3) one repair attempt with the error message
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans, err2 = run_program(env, code2)
            if ans is not None: return ans
            # try the first program's output one more time in case repair broke it
            ans_a, _ = run_program(env, code)
            if ans_a is not None: return ans_a

    # 4) fall back to answering directly
    return env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    hist = ""
    for h in report.get("history", [])[-2:]:
        hist += "\nPRIOR ATTEMPT (accepted=" + str(h.get("accepted")) + ") score: " + str(h.get("score", "?"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + hist
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
