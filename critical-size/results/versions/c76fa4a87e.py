
"""Version 2: write small Python programs, verify them, and fall back to careful reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    blocks = []
    if FENCE + "python" in reply:
        joined = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
        blocks.append(joined)
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0] if blocks else reply


def extract_code(reply):
    """Extract a Python code block from a small-model reply."""
    if not reply:
        return None
    if FENCE in reply:
        parts = reply.split(FENCE)
        best = None
        for i in range(1, len(parts), 2):
            block = parts[i]
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
                block = block[nl + 1:]
            try:
                compile(block, "x.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if best is None or len(block) > len(best):
                best = block
        if best is not None:
            return best
    try:
        compile(reply, "x.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def clean_answer(text):
    """Strip common wrappers from a model answer."""
    if text is None:
        return ""
    t = text.strip()
    # remove surrounding quotes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1].strip()
    # remove leading "Answer:" style prefixes
    low = t.lower()
    for pref in ("answer:", "final answer:", "the answer is", "answer is"):
        if low.startswith(pref):
            t = t[len(pref):].strip()
            break
    # take first line if multiple lines and first line looks like an answer
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if len(lines) > 1:
        t = lines[0]
    return t.strip()


def looks_like_echo(answer, task):
    """Detect when the answer is just part of the task echoed back."""
    if not answer:
        return True
    a = answer.strip().lower()
    if len(a) < 2:
        return True
    # if the whole answer appears verbatim in the task and is long, suspicious
    if len(a) > 12 and a in task.lower():
        return True
    return False


def run_program(env, code):
    """Run code, return (stdout, stderr)."""
    try:
        result = env.python(code)
    except Exception as e:
        return "", str(e)
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    return out, err


def solve(task, env):
    """Answer one task by writing and running a small Python program."""
    task = task or ""
    candidates = []

    # Attempt 1: write a program
    prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must print ONLY the final answer to stdout (no extra text, no explanation). "
        "Use the standard library only. Do not read input; the task data is already in the problem.\n"
        "Be careful with: family relationships (mother/father/sister/brother/aunt/uncle/cousin), "
        "bitwise arithmetic on hex integers, Caesar ciphers (try all shifts), list reversals, "
        "and dice probability (enumerate all outcomes with itertools.product and count).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    if code:
        out, err = run_program(env, code)
        if out and not err and not looks_like_echo(out, task):
            return out
        if out and err and not looks_like_echo(out, task):
            candidates.append(out)

    # Attempt 2: ask for the answer directly with careful instructions
    hint = ""
    low = task.lower()
    if "caesar" in low or "cipher" in low:
        hint = " For Caesar ciphers, try all 26 shifts and pick the one that gives readable English words."
    elif "dice" in low or "probability" in low or "odds" in low:
        hint = " For dice probability, enumerate every combination and count favorable outcomes, then reduce the fraction."
    elif "related" in low or "married" in low or "child" in low:
        hint = " For family relationships, build the family tree and trace the relationship carefully."
    elif "reverse" in low:
        hint = " For reversing a list, reverse the exact order of items and keep the same separator format."
    elif "0x" in low or ">>" in low or "<<" in low:
        hint = " For bitwise expressions, compute exactly with Python integers and output in the requested format."

    reply2 = env.small(
        task + "\n\n" + hint +
        "\n\nThink step by step briefly, then on the last line output ONLY the final answer, nothing else.",
        temperature=0.0,
        max_tokens=300,
    )
    ans2 = clean_answer(reply2)
    if ans2 and not looks_like_echo(ans2, task):
        candidates.append(ans2)

    # Attempt 3: another program attempt with a different framing
    prompt3 = (
        "Solve this task by writing a Python program. The program must print only the answer.\n"
        "If the task involves a cipher, try all shifts. If it involves dice, brute-force all rolls. "
        "If it involves family relations, model the family as a graph. "
        "If it involves bitwise math, just evaluate the expression in Python.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single ```python code block."
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
    code3 = extract_code(reply3)
    if code3:
        out3, err3 = run_program(env, code3)
        if out3 and not err3 and not looks_like_echo(out3, task):
            return out3
        if out3 and not looks_like_echo(out3, task):
            candidates.append(out3)

    if candidates:
        # prefer the most recent non-echo candidate
        return candidates[-1]

    # last resort
    return clean_answer(reply2)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r["got"] or "")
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
        + "\n\nCommon failure modes to fix: echoing the task instead of answering, "
        "off-by-one or wrong-direction Caesar shifts, wrong list reversal, wrong dice probability, "
        "and family relationship confusion. Make solve() verify outputs and try multiple strategies.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
