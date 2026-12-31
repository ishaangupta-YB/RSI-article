
"""Version 2: robust program synthesis with format preservation and majority voting."""

FENCE = "`" * 3
import re
from collections import Counter


def extract_code(reply):
    """Extract a Python code block from a reply, or find code-like lines."""
    m = re.search(r'```(?:python)?\s*\n(.*?)```', reply, re.S)
    if m:
        return m.group(1)
    lines = reply.splitlines()
    for i, line in enumerate(lines):
        if re.match(r'\s*(import |from |def |class |print\(|for |if |while |#)', line):
            return "\n".join(lines[i:])
    return ""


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


PROMPTS = [
    (
        "Write a short Python program that solves the following task. "
        "The program must compute the answer and print ONLY the final answer (no extra text, no explanation). "
        "Match the exact format requested by the task (e.g., include 0x for hexadecimal, use comma+space for lists). "
        "For Caesar ciphers, try all 26 shifts and pick the most English-looking result. "
        "For logic puzzles, encode the relationships and count carefully, including all parties mentioned. "
        "Use standard library only. Keep it under 40 lines. "
        "Put the code in a ```python code block.\n\nTASK:\n"
    ),
    (
        "Write a Python program to solve this task. Be careful with arithmetic, base conversion, "
        "and counting. For Caesar ciphers, try all 26 shifts and pick the one that produces the most "
        "English-looking text (count common words like THE, AND, IS, TO, OF). "
        "For logic puzzles, encode the relationships and count carefully, including all parties mentioned. "
        "Print only the final answer in the exact format requested. "
        "Use a ```python code block.\n\nTASK:\n"
    ),
    (
        "Write a Python program that solves this task and prints the final answer. "
        "The output must exactly match any format specification in the task "
        "(e.g., 0x prefix for hex, comma-separated with spaces for lists, no extra words). "
        "For ciphers, try all possible keys and pick the most English-looking result. "
        "For logic puzzles, encode the relationships and count carefully, including all parties mentioned. "
        "Verify your arithmetic with Python. Use standard library only. "
        "Put the code in a ```python code block.\n\nTASK:\n"
    ),
]


def run_program(task, env, temperature=0.0, variant=0):
    prompt = PROMPTS[variant % len(PROMPTS)] + task
    reply = env.small(prompt, temperature=temperature, max_tokens=400)
    code = extract_code(reply)
    if not code.strip():
        return None
    res = env.python(code)
    out = res.get("stdout", "").strip()
    if out:
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1]
    return None


def postprocess(ans, task):
    """Clean up and format the answer to match the task's format requirements."""
    if ans is None:
        return ans
    a = ans.strip()
    m = re.search(r'\\boxed\{(.*?)\}', a)
    if m:
        a = m.group(1).strip()
    if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'":
        a = a[1:-1].strip()
    a = re.sub(r'^(?:final\s+)?answer\s*[:=]\s*', '', a, flags=re.I).strip()
    tl = task.lower()
    if "hex" in tl or "hexadecimal" in tl or "hexidecimal" in tl:
        sign = ""
        body = a
        if body.startswith("-"):
            sign = "-"
            body = body[1:]
        if re.fullmatch(r'[0-9a-fA-F]+', body) and not body.lower().startswith("0x"):
            a = sign + "0x" + body.lower()
    return a


def reasoning_fallback(task, env):
    prompt = (
        "Solve the following task. Think step by step, then output the final answer on the last line by itself. "
        "Match the exact format requested by the task.\n\nTASK:\n" + task
    )
    reply = env.small(prompt, max_tokens=400)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return postprocess(lines[-1], task)
    return postprocess(reply.strip(), task)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []
    for i in range(2):
        ans = run_program(task, env, temperature=0.0 if i == 0 else 0.4, variant=i)
        if ans is not None:
            answers.append(ans)
    if len(answers) == 2 and answers[0] == answers[1]:
        return postprocess(answers[0], task)
    if len(answers) == 0:
        return reasoning_fallback(task, env)
    ans = run_program(task, env, temperature=0.5, variant=2)
    if ans is not None:
        answers.append(ans)
    c = Counter(answers)
    return postprocess(c.most_common(1)[0][0], task)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    candidate = extract(env.big(prompt))
    try:
        compile(candidate, "agent.py", "exec")
    except Exception:
        return source
    try:
        trial = env.trial(candidate)
        if trial.get("score", 0) >= report.get("score", 0) - 0.15:
            return candidate
        return source
    except Exception:
        return candidate
