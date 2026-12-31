
"""Version 2. Robust solve(): code generation with output sanitizing, a built-in
Caesar solver, better formatting instructions, and a direct-answer fallback."""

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


def _code_of(reply):
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python")[1].split(FENCE)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE)[1].split(FENCE)[0].strip()
    return reply.strip()


def _clean(out):
    """Take the last non-empty line, drop quotes and trailing periods."""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines: return ""
    ans = lines[-1].strip().strip('"').strip("'").rstrip(".").strip()
    return ans


_COMMON = set("""THE OF AND TO IN AS ON AT IS IT BE OR AN WE IF OUT NOT ARE WAS HAS
A I HE SHE THEY THAT THIS WITH FOR FROM BY BUT CAN ALL WAS WERE YOU YOUR WILL
HAVE HAD DID GET GOT ONE TWO WHEN THEN THAN WHO WHOM WHAT WHICH THERE THEIR
ABOUT AFTER AGAIN COULD EVERY FIRST FOUND GREAT HOUSE KEEP KNOW LARGE LIKE
MADE MOST MUCH NEVER ONLY OVER OWN SMALL STILL SUCH TAKE TELL TURN VERY WHERE
WHY WORD WORK WORLD WOULD WRITE YEAR YEARS EACH EVEN DOWN LONG MAY MIGHT MUST
NEW NO NOW OFF OLD OTHER OUR PEOPLE PLACE POINT SAME SAY SEE SEEM SIDE SOME
SOUND SPELL STILL SUCH NUMBER WAY DAY DAYS MAN MEN WOMEN CHILD CHILDREN GOOD
JUST ITS BACK GIVE GO COME MAKE THINK SAY SAID""".split())


def _caesar(task):
    """Brute-force Caesar decode with English scoring; return best plaintext."""
    import re
    m = re.search(r"(?:cipher(?: text)?|text)\s*[:\-]?\s*([A-Za-z0-9 ,.'\-!?;:]+)", task)
    if not m: return None
    text = m.group(1)
    text = re.split(r"\b(?:Provide|Reply|What|Give|Decrypt)\b", text)[0].strip(" .!?")
    if not text: return None
    words = re.findall(r"[A-Za-z]+", text)
    if not words: return None
    best, best_score = None, -1
    for s in range(26):
        dec = "".join(chr((ord(c.lower()) - 97 - s) % 26 + 97) if c.isalpha() else c for c in text.lower())
        toks = re.findall(r"[a-z]+", dec)
        score = sum(1 for t in toks if t.upper() in _COMMON) * 10
        score += sum(1 for t in toks if re.search(r"[aeiou]", t))
        if score > best_score:
            best_score, best = score, dec.upper()
    return best


def solve(task, env):
    # Built-in: Caesar ciphers (small model is bad at these).
    if "caesar" in task.lower():
        ans = _caesar(task)
        if ans: return ans

    prompt = (
        "Task: " + task + "\n\n"
        "Write a short Python 3 program (standard library only) that computes the answer "
        "to this task and ends with a single line: print(answer)\n"
        "Rules for the program:\n"
        "- The printed answer must be ONLY the final value, with no label, no units, "
        "no explanation, no extra words, unless the task explicitly requires a format.\n"
        "- If the answer is a whole number, print it as an integer (no .0).\n"
        "- If the task asks for hexadecimal, print it like 0x1a2 or -0x3 (negative sign, "
        "not two's complement) exactly as the task's examples show.\n"
        "- Read carefully: word problems may need a twist of perspective (e.g. 'how many "
        "sisters does Susan's brother have' means the brother's sisters = Susan's sisters "
        "+ Susan herself).\n"
        "- Print exactly one line."
    )
    code = _code_of(env.small(prompt, temperature=0.0))
    try:
        result = env.python(code)
        out = _clean(result.get("stdout", ""))
        if out and not result.get("stderr"):
            return out
    except Exception:
        out = ""

    # Fallback 1: direct answer from the small model.
    direct = env.small(
        "Task: " + task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0).strip()
    direct = _clean(direct)
    if direct: return direct

    # Fallback 2: one repair attempt on the code.
    err = result.get("stderr", "no output") if 'result' in dir() else "no output"
    fix = _code_of(env.small(
        "Task: " + task + "\n\nThis program:\n" + code +
        "\n\nfailed with error:\n" + str(err)[:200] +
        "\n\nReturn a corrected program ending with print(answer) that prints only the final value.",
        temperature=0.0))
    try:
        result2 = env.python(fix)
        out2 = _clean(result2.get("stdout", ""))
        if out2: return out2
    except Exception:
        pass
    return direct or out


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just the listed cases.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: keep the generate-code-then-run core; make output sanitizing "
        "strict (last line only, no labels); add cheap built-in solvers for pattern tasks "
        "(Caesar ciphers, hex arithmetic, counting) that avoid the weak model's arithmetic; "
        "use the small calls wisely (max 3 per task) with a direct-answer fallback for pure "
        "reasoning riddles. Consider adding more built-in helpers for common formats.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
