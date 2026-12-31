
"""Version 2: smarter routing (compute vs. direct), better prompts, hex/number post-fixes."""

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


PROGRAM_PROMPT = (
    "Write a complete Python 3 program (standard library only) that solves the task "
    "below. The program must print exactly one line to stdout: the final answer, "
    "formatted exactly as the task requests, with no labels, words, or explanation.\n"
    "Rules the program must follow:\n"
    "- Compute the answer in code (math, itertools, re, etc.); never hardcode a guess.\n"
    "- If the task asks for a hex value, print it with hex() (e.g. 0x1a3), including a "
    "leading 0x; for negative values print -0x... not two's complement.\n"
    "- If the task asks for a probability or decimal, print the exact decimal value "
    "(use fractions.Fraction and float(), or math.comb for counting), not scientific "
    "notation.\n"
    "- If the task asks for a count, print the integer.\n"
    "- Print only the answer, nothing else.\n\nTASK:\n"
)

DIRECT_PROMPT = (
    "Answer the task below. Think it through step by step silently, then reply with "
    "ONLY the final answer, formatted exactly as requested — no explanation, no "
    "restating of the question, no period at the end. If it asks for a hex value, "
    "give one like 0x1a3. If it asks for one word, give exactly one word.\n\nTASK:\n"
)

MATH_WORDS = ("probability", "calculate", "compute", "sum", "product", "evaluate",
              "how many", "total", "average", "percent", "odds", "flip", "dice",
              "coin", "bitwise", "0x", "integer", "arithmetic")


def looks_like_math(task):
    t = task.lower()
    digits = sum(ch.isdigit() for ch in task)
    if any(w in t for w in MATH_WORDS) and digits >= 2:
        return True
    return digits >= 4


def extract_code(reply):
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    return reply


def run_program(code, env):
    out = env.python(code)
    text = (out.get("stdout") or "").strip()
    if not text or (out.get("stderr") and "=" in out["stderr"]):
        return None
    return text.splitlines()[-1].strip()


def fix_number(task, ans):
    """If the task wants hex but we printed a plain int, convert it."""
    t = task.lower()
    if "hex" in t and ans is not None:
        s = ans.strip()
        if "0x" not in s:
            try:
                n = int(s, 0) if s.startswith(("0x", "-0x")) else int(s)
                return ("-" if n < 0 else "") + hex(abs(n))
            except ValueError:
                pass
    return ans


def answer(task, env):
    """Compute-strategy: small model writes a program; repair once; else direct."""
    prompt = (PROGRAM_PROMPT + task +
              "\n\nReply with the program in one " + FENCE + "python code block and nothing else.")
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError):
        code = None
    if code is not None:
        ans = run_program(code, env)
        if ans is not None:
            return ans
        out = env.python(code)
        err = ((out.get("stderr") or "").strip() or "no output; make it print the answer")[-300:]
        fix = env.small(
            "This Python program was meant to solve a task but failed.\n\nPROGRAM:\n"
            + code + "\n\nERROR/PROBLEM:\n" + err +
            "\n\nReply with the corrected complete program in one " + FENCE +
            "python code block and nothing else.",
            temperature=0.0, max_tokens=400)
        code2 = extract_code(fix)
        try:
            compile(code2, "task.py", "exec")
            ans = run_program(code2, env)
            if ans is not None:
                return ans
        except (SyntaxError, ValueError):
            pass
    return None


def direct(task, env):
    return env.small(DIRECT_PROMPT + task +
                     "\n\nReply with only the final answer.",
                     temperature=0.0, max_tokens=400).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if looks_like_math(task):
        ans = answer(task, env)
        if ans is not None:
            return fix_number(task, ans)
        # One direct attempt with the remaining call budget.
        try:
            d = direct(task, env)
            if d:
                return fix_number(task, d)
        except Exception:
            pass
        return ""
    # Non-math task: try direct first (better at wording/relations).
    d = direct(task, env)
    if d:
        return d.splitlines()[-1].strip()
    ans = answer(task, env)
    return fix_number(task, ans) if ans is not None else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "The current version routes tasks: math-looking tasks go to a small model that writes a Python program (with one repair retry), other tasks are answered directly by the small model. It stays within 3 env.small calls and 6 env.python calls per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
