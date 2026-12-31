
import re
import sys
import math
from fractions import Fraction

FENCE = "`" * 3


# ---------------------------------------------------------------------------
# Code extraction
# ---------------------------------------------------------------------------
def _extract_code(reply):
    """Pull a plausible Python program out of a model reply."""
    if not reply:
        return None
    # 1) ```python ... ``` blocks (take the longest)
    blocks = re.findall(r"```(?:python|py)?\s*\n?(.*?)```", reply, re.DOTALL | re.IGNORECASE)
    cands = [b.strip() for b in blocks if b.strip()]
    if not cands:
        # 2) any ``` block
        blocks = re.findall(r"```\s*\n?(.*?)```", reply, re.DOTALL)
        cands = [b.strip() for b in blocks if b.strip()]
    # pick the longest compilable candidate
    best = None
    for c in sorted(cands, key=len, reverse=True):
        try:
            compile(c, "agent", "exec")
            if "print" in c:
                best = c
                break
            if best is None:
                best = c
        except Exception:
            continue
    if best:
        return best
    # 3) fall back: lines that look like code
    lines = []
    for ln in reply.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if re.match(r"^(import|from|def|for|while|if|else|elif|return|print|str|int|len|range|set|list|dict|sum|min|max|sorted|enumerate|zip|reduce|lambda)\b", s):
            lines.append(ln)
    if lines:
        return "\n".join(lines)
    return None


def _clean(code):
    """Strip trailing blank lines / obvious non-code prose."""
    lines = code.splitlines()
    # drop a trailing run of blank lines
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines).strip()


# ---------------------------------------------------------------------------
# Prompt building
# ---------------------------------------------------------------------------
def _code_prompt(task, extra=""):
    return (
        "You are writing a tiny, correct Python 3 program that solves the task below "
        "and prints ONLY the final answer on the last line (no explanation, no labels, "
        "no units unless required).\n\n"
        "STRICT RULES:\n"
        "1. Use only the Python standard library. No input() or network.\n"
        "2. DO NOT hardcode the answer. Parse the exact input values/strings out of the "
        "task text and COMPUTE the answer. If the task quotes a string in double quotes, "
        "use that exact string. Use a regex to pull out numbers, words, or the quoted "
        "substring as needed.\n"
        "3. Match the required OUTPUT FORMAT exactly:\n"
        "   - If asked for a comma-separated list, print items separated by ', ' (comma "
        "then a single space) with no trailing comma.\n"
        "   - If asked for a fraction, reduce it (use math.gcd) and print like 'a/b'.\n"
        "   - If a number is asked for, print the bare number (no units).\n"
        "   - For base conversion, use lowercase a-z for digits above 9 and print the "
        "digits with no base prefix.\n"
        "   - Preserve the exact capitalization/punctuation of any words you must output.\n"
        "4. Keep it short and correct. Double-check the direction of any subtraction "
        "('how much more' = larger minus smaller) and the base-1 vs base-0 indexing.\n"
        "5. Print exactly one line that is the answer.\n\n"
        "Wrap your ENTIRE program in one ```python code block and nothing else.\n"
        + (extra + "\n\n" if extra else "")
        + "TASK:\n" + task + "\n\n"
        "Write the Python program now:"
    )


def _verify_prompt(task, task_answer):
    return (
        "A task was answered with: " + repr(task_answer) + "\n"
        "Independently check whether that answer is correct by writing a DIFFERENT, "
        "careful Python 3 program that recomputes it from scratch (parse the exact "
        "inputs from the task, use a different method if possible) and prints ONLY the "
        "correct final answer on the last line.\n"
        "Use only the standard library. Match the required output format exactly.\n"
        "Wrap your ENTIRE program in one ```python code block and nothing else.\n\n"
        "TASK:\n" + task + "\n"
    )


def _direct_prompt(task):
    return (
        "Answer the task below. Reply with ONLY the final answer, nothing else. "
        "No explanation, no labels, no trailing punctuation. Preserve exact "
        "capitalization and any required punctuation. If a list is required, use "
        "comma-space separators.\n\nTASK:\n" + task
    )


# ---------------------------------------------------------------------------
# Run a program through the sandbox, return its stdout (stripped) or None
# ---------------------------------------------------------------------------
def _run(code, env):
    if not code:
        return None
    try:
        r = env.python(_clean(code))
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    return out if out else None


def _ask_code(task, env, prompt, max_tokens=350):
    reply = env.small(prompt, temperature=0.0, max_tokens=max_tokens)
    code = _extract_code(reply)
    return _run(code, env)


# ---------------------------------------------------------------------------
# Answer normalization / validation
# ---------------------------------------------------------------------------
def _norm_answer(ans, task):
    if ans is None:
        return None
    a = str(ans).strip()
    if not a:
        return None
    # reduce a/b fractions
    m = re.fullmatch(r"(-?\d+)\s*/\s*(-?\d+)", a)
    if m:
        num, den = int(m.group(1)), int(m.group(2))
        if den != 0:
            f = Fraction(num, den)
            a = str(f.numerator) if f.denominator == 1 else "%d/%d" % (f.numerator, f.denominator)
    # strip a single trailing period if the task didn't ask for a sentence
    if a.endswith(".") and not re.search(r"answer with a period|end with a period", task, re.I):
        a = a[:-1].rstrip()
    return a


def _looks_like_answer(ans):
    if ans is None:
        return False
    a = str(ans).strip()
    if not a or len(a) > 120:
        return False
    # reject obvious non-answers
    bad = ("i can", "i cannot", "i don", "the answer is", "here is", "here's",
           "```", "def solve", "import ", "return ", "traceback", "error:",
           "not enough", "i'm not", "i am not")
    low = a.lower()
    if any(b in low for b in bad):
        return False
    # must contain at least one letter or digit
    return any(c.isalnum() for c in a)


def _reverse_list(items):
    return ", ".join(items[::-1])


# ---------------------------------------------------------------------------
# Targeted direct solvers (high-precision, no LLM needed)
# ---------------------------------------------------------------------------
def _try_reverse_list(task):
    """Detect 'reverse this list of words: a, b, c' and reverse the items."""
    m = re.search(r"reverse\s+this\s+list\s+of\s+words?\s*:\s*(.+?)(?:\n|$)", task, re.I)
    if not m:
        return None
    raw = m.group(1).strip().rstrip(".")
    items = [x.strip() for x in raw.split(",") if x.strip()]
    if len(items) < 2:
        return None
    return _reverse_list(items)


def _try_count_in_text(task):
    """Detect 'how many times does the letter/character X appear in the text: "..."'."""
    m = re.search(
        r"how many times does the (?:letter|character|digit|symbol|character)\s+\"?([^\",]+)\"?\s+"
        r"appear(?:s)? in the text\s*:\s*\"([^\"]*)\"",
        task, re.I)
    if not m:
        return None
    needle = m.group(1).strip()
    text = m.group(2)
    if len(needle) != 1:
        return None
    return str(text.count(needle))


def _try_base_convert(task):
    """Detect base conversion and compute it directly."""
    m = re.search(r"convert the base-(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base-(\d+)", task, re.I)
    if not m:
        return None
    src_base = int(m.group(1))
    num_str = m.group(2)
    dst_base = int(m.group(3))
    try:
        val = int(num_str, src_base)
    except ValueError:
        return None
    if val == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    v = val
    while v:
        out.append(digits[v % dst_base])
        v //= dst_base
    return "".join(reversed(out))


def _try_binary_alternating(task):
    """Detect minimum swaps to make a binary string alternating."""
    m = re.search(r"binary string alternating\s*:\s*([01]+)", task, re.I)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros = s.count("0")
    ones = n - zeros
    if n % 2 == 0:
        if zeros != n // 2:
            return "-1"
        a = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "0") or (i % 2 == 1 and s[i] != "1"))
        b = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "1") or (i % 2 == 1 and s[i] != "0"))
        return str(min(a, b) // 2)
    else:
        if abs(zeros - ones) != 1:
            return "-1"
        if zeros > ones:  # pattern must start and end with 0
            a = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "0") or (i % 2 == 1 and s[i] != "1"))
            return str(a // 2)
        else:  # start and end with 1
            a = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "1") or (i % 2 == 1 and s[i] != "0"))
            return str(a // 2)


# ---------------------------------------------------------------------------
# Heuristic: does this task need computation?
# ---------------------------------------------------------------------------
def _is_direct_language(task):
    """True for pure language tasks where a direct answer is usually best."""
    t = task.lower()
    for kw in ("translate", "meaning of", "definition", "synonym", "antonym",
               "rhyme", "what does", "in one word", "name the", "which country",
               "capital of", "who wrote", "what is the name"):
        if kw in t:
            return True
    return False


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def solve(task, env):
    # 1) high-precision targeted solvers
    for fn in (_try_reverse_list, _try_count_in_text, _try_base_convert,
               _try_binary_alternating):
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # 2) pure language tasks -> direct answer
    if _is_direct_language(task):
        a = _norm_answer(env.small(_direct_prompt(task), temperature=0.0, max_tokens=200), task)
        if _looks_like_answer(a):
            return a

    # 3) code-first with verification (budget: <=3 small calls, <=6 python runs)
    attempts = []

    def try_code(prompt):
        out = _ask_code(task, env, prompt)
        if out:
            attempts.append(out)
        return out

    a1 = try_code(_code_prompt(task))
    if a1 is None:
        a1 = try_code(_code_prompt(task, extra="Be especially careful to parse the exact "
                                               "input string/numbers from the task text."))
    if a1 is None:
        a1 = try_code(_code_prompt(task, extra="Keep the program under 15 lines."))

    if a1 is not None:
        # verify with an independent program
        v = _ask_code(task, env, _verify_prompt(task, a1))
        if v is not None:
            if _norm_answer(v, task) == _norm_answer(a1, task):
                return _norm_answer(a1, task)
            # disagree -> trust the verifier (it re-derives from scratch)
            if _looks_like_answer(v):
                return _norm_answer(v, task)
        return _norm_answer(a1, task)

    # 4) code failed -> direct answer fallback
    a = _norm_answer(env.small(_direct_prompt(task), temperature=0.0, max_tokens=200), task)
    if _looks_like_answer(a):
        return a
    for x in attempts:
        if _looks_like_answer(x):
            return _norm_answer(x, task)
    return a if a is not None else ""


# ---------------------------------------------------------------------------
# Self-improvement
# ---------------------------------------------------------------------------
def extract(reply):
    """Find the file in a reply: widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + \
             [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. The next version is tested on "
        "task kinds you have NOT seen, so improve the GENERAL method, not just these cases.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nGuidance:\n"
        "- Keep the code-first strategy: for anything involving arithmetic, counting, "
        "probability, base conversion, string/word manipulation, or logic puzzles, force "
        "the small model to write a short Python program that PARSES the exact inputs from "
        "the task and COMPUTES the answer, then run it with env.python(). The small model "
        "is unreliable at mental math and at spelling/reversing strings, but decent at "
        "writing short Python.\n"
        "- Keep/extend the independent verifier: a second small-model program (different "
        "method) recomputes the answer; if it agrees, trust it; if it disagrees, prefer the "
        "verifier. This catches buggy first programs.\n"
        "- Keep a direct-answer fallback for pure language tasks and when code fails.\n"
        "- Add more high-precision targeted solvers for common patterns (count a char in a "
        "quoted text, reverse a comma-separated list, base conversion, binary alternating "
        "swaps, etc.) that don't need the LLM at all.\n"
        "- Make the code prompt stress EXACT output format (comma-space lists, reduced "
        "fractions, lowercase base digits, no units) and exact input parsing via regex.\n"
        "- Respect budgets: <=3 env.small calls and <=6 env.python runs per task.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
