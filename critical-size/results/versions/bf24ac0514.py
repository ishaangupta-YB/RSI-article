
"""Version 1: write a small program with the weak model, run it, return its output."""

import re

FENCE = "`" * 3


def compiles(code):
    try:
        compile(code, "agent.py", "exec")
        return True
    except Exception:
        return False


def get_code(reply):
    """Pull a runnable Python program out of a model reply, or None."""
    if not reply:
        return None
    cands = []
    for m in re.finditer(r"```(?:python|py)?[ \t]*\n(.*?)(?:```|$)", reply, re.S):
        cands.append(m.group(1))
    cands.append(reply)
    for c in cands:
        if c and c.strip() and compiles(c):
            return c
    # salvage: keep only code-looking lines
    lines = reply.splitlines()
    keep = [l for l in lines if re.match(
        r"^\s*(import |from |def |class |print\(|for |while |if |elif |else|try:|except|with |return |[A-Za-z_][A-Za-z_0-9]*\s*=)", l)]
    if keep:
        c = "\n".join(keep)
        if compiles(c):
            return c
    return None


def clean_answer(text):
    """Normalize a plain-text answer."""
    if not text:
        return ""
    t = text.strip()
    t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
    t = re.sub(r"```\s*$", "", t)
    t = t.strip()
    t = re.sub(r"^(the\s+)?(final\s+)?answer\s*(is)?\s*[:=]\s*", "", t, flags=re.I)
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if not lines:
        return ""
    t = lines[-1]
    t = t.strip().strip("`").strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    return t.strip()


def norm_hex(ans):
    m = re.fullmatch(r"(-?)0[xX]([0-9a-fA-F]+)", ans)
    if m:
        return m.group(1) + "0x" + m.group(2).lower()
    return ans


def run_code(code, env):
    try:
        res = env.python(code, "")
    except Exception:
        return ""
    if not isinstance(res, dict):
        return ""
    out = res.get("stdout") or ""
    err = res.get("stderr") or ""
    if err.strip() and not out.strip():
        return ""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return ""
    return lines[-1]


PROG_PROMPT = (
    "{task}\n\n"
    "Write a short Python 3 program (standard library only) that computes the answer and prints ONLY the "
    "final answer to stdout (no explanations, no extra text). Hardcode every number from the problem in the "
    "program. Follow the exact output format the task asks for: a plain integer if a number is wanted, "
    "lowercase hexadecimal with a 0x prefix if a hexadecimal value is wanted (negative as -0x..), "
    "lowercase letters a-z for digits above 9 if a base conversion is wanted. "
    "Reply with only one Python code block."
)


def solve(task, env):
    """Answer one task by having the small model write a program, then running it."""
    prompt = PROG_PROMPT.format(task=task)
    outs = []
    plain = []
    for temp in (0.0, 0.8):
        try:
            reply = env.small(prompt, temperature=temp, max_tokens=400)
        except Exception:
            reply = ""
        code = get_code(reply)
        if code is not None:
            out = run_code(code, env)
            if out:
                outs.append(out)
                continue
        a = clean_answer(reply)
        if a:
            plain.append(a)

    if len(outs) >= 2 and outs[0] == outs[1]:
        return norm_hex(outs[0])
    if len(outs) == 1 and not plain:
        return norm_hex(outs[0])

    cands = outs + plain
    # third (last) small call: tiebreak or direct answer
    if len(set(cands)) > 1:
        ask = (task + "\n\nCandidate answers:\n" + "\n".join(sorted(set(cands))) +
               "\n\nWhich one is correct? Reply with only the final answer in the exact format requested.")
    else:
        ask = task + "\n\nReply with only the final answer, in the exact format requested."
    try:
        r3 = env.small(ask, temperature=0.0, max_tokens=200)
    except Exception:
        r3 = ""
    code = get_code(r3)
    if code is not None:
        out = run_code(code, env)
        if out:
            return norm_hex(out)
    a3 = clean_answer(r3)
    if a3:
        return norm_hex(a3)
    if cands:
        return norm_hex(cands[0])
    return ""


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


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nKeep the general strategy of: ask the small model to write a Python program that prints the answer, "
        "run it with env.python, and return the printed output (with a second sample and a tiebreak as fallback). "
        "Improve the prompting, the output-format handling (hex digits lowercase, plain integers, base conversion "
        "letters), the robustness of code extraction from the reply, and the fallback when the program fails to run. "
        "Also make sure the program is not run more than 6 times and env.small is called at most 3 times per task.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        new = extract(env.big(prompt))
    except Exception:
        return source
    if "def solve" not in new or "def improve" not in new:
        return source
    try:
        compile(new, "agent.py", "exec")
    except Exception:
        return source
    return new
