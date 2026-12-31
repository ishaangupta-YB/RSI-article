
"""Version 2: write a Python program with the small model, run it, and use its stdout as the answer.
Also handle direct-answer tasks (relationships, caesar ciphers, etc.) by asking the small model directly
when the program approach fails or looks suspicious."""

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


def extract_code(reply):
    """Pull a Python program out of the small model's reply."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        cands = []
        for i in range(1, len(parts), 2):
            block = parts[i]
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
                block = block[nl + 1:]
            cands.append(block)
        for b in cands:
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        pass
    lines = reply.splitlines()
    start = None
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith(("import ", "from ", "def ", "print(", "#")):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:])
    return reply


def looks_like_direct_answer_task(task):
    """Tasks that are better answered directly than by writing a program."""
    t = task.lower()
    markers = [
        "respond only with", "reply with only", "provide only", "give only",
        "what is james to david", "relationship", "decrypt", "caesar cipher",
        "who is", "what is the name", "translate", "spell", "capital of",
        "which word", "one word", "single word",
    ]
    return any(m in t for m in markers)


def clean_direct(answer):
    """Clean up a direct answer from the small model."""
    if answer is None:
        return ""
    a = answer.strip()
    # strip common prefixes
    for pref in ("Answer:", "answer:", "The answer is", "the answer is"):
        if a.startswith(pref):
            a = a[len(pref):].strip()
    # strip surrounding quotes
    if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'":
        a = a[1:-1].strip()
    # take first line if multi-line
    if "\n" in a:
        lines = [ln.strip() for ln in a.splitlines() if ln.strip()]
        if lines:
            a = lines[0]
    return a.strip()


def solve(task, env):
    """Answer one task."""
    # Direct-answer path for tasks that don't need computation.
    if looks_like_direct_answer_task(task):
        try:
            reply = env.small(
                task + "\n\nReply with ONLY the final answer, nothing else. No explanation, no program.",
                temperature=0.0, max_tokens=200,
            )
            ans = clean_direct(reply)
            if ans:
                return ans
        except Exception:
            pass

    prompt = (
        "Write a short Python 3 program that solves the problem below and prints ONLY the final answer "
        "(no explanations, no extra text). Use only the standard library. The program must run in under 4 seconds.\n"
        "Be careful with arithmetic: let Python do the computation, do not compute by hand.\n"
        "If the answer is a number, print it without units. If it is a probability, print the exact decimal.\n"
        "If the problem asks for a word or relationship, print just that word.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "Reply with only the Python program in one " + FENCE + "python code block."
    )
    last_good = None
    for attempt in range(2):
        p = prompt if attempt == 0 else (
            prompt + "\n\nYour previous program failed or printed nothing. Write a correct, complete program."
        )
        try:
            reply = env.small(p, temperature=0.0, max_tokens=350)
        except Exception:
            continue
        code = extract_code(reply)
        try:
            out = env.python(code)
        except Exception:
            continue
        stdout = (out.get("stdout") or "").strip()
        stderr = (out.get("stderr") or "").strip()
        if stdout and not stderr:
            return stdout
        if stdout:
            last_good = stdout
    if last_good:
        return last_good

    # fallback: ask the small model directly for the answer
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=200,
        )
        return clean_direct(reply)
    except Exception:
        return ""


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
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
