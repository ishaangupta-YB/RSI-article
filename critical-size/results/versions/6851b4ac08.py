
"""Version 1: deterministic handlers for common task families + small-model fallback."""

import re
from fractions import Fraction

FENCE = "`" * 3

ENGLISH_FREQ = {
    'E': 12.7, 'T': 9.1, 'A': 8.2, 'O': 7.5, 'I': 7.0, 'N': 6.7, 'S': 6.3,
    'H': 6.1, 'R': 6.0, 'D': 4.3, 'L': 4.0, 'C': 2.8, 'U': 2.8, 'M': 2.4,
    'W': 2.4, 'F': 2.2, 'G': 2.0, 'Y': 2.0, 'P': 1.9, 'B': 1.5, 'V': 1.0,
    'K': 0.8, 'J': 0.15, 'X': 0.15, 'Q': 0.1, 'Z': 0.07,
}
COMMON_WORDS = {
    "THE", "AND", "THAT", "WITH", "HAVE", "THIS", "FROM", "THEY", "WILL",
    "WOULD", "THERE", "THEIR", "WHAT", "SOME", "OF", "IN", "TO", "IS", "AS",
    "IT", "BE", "ARE", "ON", "OR", "AT", "BY", "NOT", "YOU", "YOUR", "FOR",
}


def _strip_answer(s):
    s = s.strip().strip('"`\'').rstrip('.').strip()
    return s


def _extract_answer(text):
    matches = re.findall(r"(?i)answer\s*[:\-]\s*(.+)", text)
    if matches:
        return _strip_answer(matches[-1])
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return _strip_answer(lines[-1]) if lines else ""


# ---------------- deterministic handlers ----------------

def _caesar(task):
    low = task.lower()
    if 'caesar' not in low and 'decrypt' not in low:
        return None
    ct = None
    m = re.search(r":\s*([A-Z][A-Z\s]+)", task)
    if m:
        ct = m.group(1)
    else:
        best = ""
        for c in re.findall(r"[A-Z][A-Z\s]+", task):
            wl = c.lower()
            if any(k in wl for k in ('caesar', 'decrypt', 'provide', 'final', 'answer', 'respond', 'only')):
                continue
            if len(c) > len(best):
                best = c
        ct = best
    if not ct or len(ct.replace(" ", "")) < 8:
        return None
    ct = ct.strip()
    best_shift, best_score = None, None
    for s in range(26):
        dec = ''.join(chr((ord(c) - 65 + s) % 26 + 65) if c.isalpha() else c for c in ct)
        obs = {}
        n = 0
        for c in dec:
            if c.isalpha():
                obs[c] = obs.get(c, 0) + 1
                n += 1
        if n == 0:
            continue
        score = -sum((obs.get(L, 0) * 100.0 / n - f) ** 2 / f for L, f in ENGLISH_FREQ.items())
        words = re.findall(r"[A-Z]+", dec)
        score += 10 * sum(1 for w in words if w in COMMON_WORDS)
        if best_score is None or score > best_score:
            best_score, best_shift = score, s
    if best_shift is None:
        return None
    return ''.join(chr((ord(c) - 65 + best_shift) % 26 + 65) if c.isalpha() else c for c in ct).strip()


def _dice(task):
    low = task.lower()
    if not re.search(r"\bd\s*\d+|\bdice\b|\bdie\b", low):
        return None
    run = re.search(r"((?:\d*\s*d\s*\d+\s*,\s*)+\d*\s*d\s*\d+)", task, re.I)
    if run:
        pairs = re.findall(r"(\d*)\s*d\s*(\d+)", run.group(1), re.I)
    else:
        pairs = re.findall(r"(\d*)\s*d\s*(\d+)", task, re.I)
    dice = []
    for cnt, sides in pairs:
        sides = int(sides)
        cnt = int(cnt) if cnt else 1
        if sides < 1 or cnt < 1 or cnt > 50:
            continue
        dice += [sides] * cnt
    if not dice:
        return None
    T, direction = None, None
    m = re.search(r"(\d+)\s*or\s*(higher|more|greater|less|lower)", low)
    if m:
        T = int(m.group(1))
        direction = '>=' if m.group(2) in ('higher', 'more', 'greater') else '<='
    else:
        m = re.search(r"at least\s+(\d+)", low)
        if m:
            T, direction = int(m.group(1)), '>='
        else:
            m = re.search(r"at most\s+(\d+)", low)
            if m:
                T, direction = int(m.group(1)), '<='
            else:
                m = re.search(r"exactly\s+(\d+)", low)
                if m:
                    T, direction = int(m.group(1)), '=='
                else:
                    m = re.search(r"sum\s+of\s+(\d+)", low)
                    if m:
                        T, direction = int(m.group(1)), '=='
    if T is None:
        return None
    dist = {0: 1}
    for s in dice:
        nd = {}
        for k, v in dist.items():
            for f in range(1, s + 1):
                nd[k + f] = nd.get(k + f, 0) + v
        dist = nd
    total = sum(dist.values())
    if direction == '>=':
        hits = sum(v for k, v in dist.items() if k >= T)
    elif direction == '<=':
        hits = sum(v for k, v in dist.items() if k <= T)
    else:
        hits = dist.get(T, 0)
    return str(Fraction(hits, total))


def _safe_eval(expr):
    if not re.fullmatch(r"[0-9a-fA-FxX\+\-\*/\(\)\s\.]*", expr):
        return None
    if not re.search(r"\d", expr):
        return None
    try:
        return eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None


def _hexmath(task):
    low = task.lower()
    if 'hex' not in low:
        return None
    toks = re.findall(r"0x[0-9a-fA-F]+|[+\-*/()]", task)
    nums = [t for t in toks if t.startswith('0x')]
    val = None
    if nums:
        expr = ' '.join(toks)
        val = _safe_eval(expr)
    if val is None:
        # decimal expression, hex output requested
        for cand in re.findall(r"[\d\+\-\*/\(\)\s\.]{3,}", task):
            c = cand.strip()
            if re.search(r"[+\-*/]", c):
                v = _safe_eval(c)
                if v is not None and not isinstance(v, list):
                    val = v
    if val is None:
        return None
    if isinstance(val, float):
        val = int(val)
    return ('-0x%x' % -val) if val < 0 else ('0x%x' % val)


def _arith(task):
    best = None
    for cand in re.findall(r"[\d\+\-\*/\(\)\s\.]{3,}", task):
        c = cand.strip()
        if not re.search(r"[+\-*/]", c):
            continue
        if not re.search(r"\d\s*[\+\-\*/]\s*[\d\(]", c):
            continue
        v = _safe_eval(c)
        if v is None or isinstance(v, bool):
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if best is None or len(c) > len(best[0]):
            best = (c, v)
    if best is None:
        return None
    v = best[1]
    return str(v)


# ---------------- small-model fallback ----------------

def _small_solve(task, env):
    out = env.small(
        task + "\n\nSolve this step by step. On the last line, write exactly "
               "'Answer: <final answer>' with only the final answer."
    )
    ans = _extract_answer(out)
    if ans and re.fullmatch(r"-?\d+(\.\d+)?", ans):
        # verify numeric answers with a generated program
        code = env.small(
            "Write a short Python 3 program (standard library only) that computes and prints "
            "only the final numeric answer for this task:\n\n" + task +
            "\n\nReply with only the code, no explanation."
        )
        m = re.search(r"```(?:python)?\s*(.*?)```", code, re.S)
        src = m.group(1) if m else code
        try:
            res = env.python(src)
            o = (res.get("stdout") or "").strip().splitlines()
            if not res.get("stderr") and o and re.fullmatch(r"-?\d+(\.\d+)?", o[-1].strip()):
                return o[-1].strip()
        except Exception:
            pass
    return ans if ans else out.strip()[-300:]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    small_out = None
    try:
        small_out = env.small(
            task + "\n\nSolve this step by step. On the last line, write exactly "
                   "'Answer: <final answer>' with only the final answer."
        )
    except Exception:
        small_out = None
    for handler in (_caesar, _dice, _hexmath, _arith):
        try:
            r = handler(task)
        except Exception:
            r = None
        if r is not None and str(r).strip():
            return str(r).strip()
    if small_out is not None:
        ans = _extract_answer(small_out)
        if ans and re.fullmatch(r"-?\d+(\.\d+)?", ans):
            code = env.small(
                "Write a short Python 3 program (standard library only) that computes and prints "
                "only the final numeric answer for this task:\n\n" + task +
                "\n\nReply with only the code, no explanation."
            )
            m = re.search(r"```(?:python)?\s*(.*?)```", code, re.S)
            src = m.group(1) if m else code
            try:
                res = env.python(src)
                o = (res.get("stdout") or "").strip().splitlines()
                if not res.get("stderr") and o and re.fullmatch(r"-?\d+(\.\d+)?", o[-1].strip()):
                    return o[-1].strip()
            except Exception:
                pass
        return ans if ans else small_out.strip()[-300:]
    return ""


def _extract_code(reply):
    m = re.search(r"```(?:python)?\s*\n(.*?)```", reply, re.S)
    return m.group(1) if m else reply


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve "
        "the GENERAL method, not just these examples. Keep deterministic handlers for task "
        "families that can be solved exactly (ciphers, dice probabilities, hex/decimal "
        "arithmetic, plain arithmetic) and use env.small with step-by-step prompting plus a "
        "generated-Python verification as the fallback for everything else.\n"
        "Constraints: solve(task, env) must call env.small at least once; at most 3 env.small "
        "calls and 6 env.python runs per task; standard library only. Keep both solve() and "
        "improve() with the same arguments. improve() may call env.big at most 3 times and "
        "env.trial at most 3 times.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        cand = _extract_code(env.big(prompt))
        compile(cand, "cand", "exec")
        if "def solve(" in cand and "def improve(" in cand:
            try:
                trial = env.trial(cand)
            except Exception:
                trial = None
            if trial is None or trial.get("score", 0) >= report["score"]:
                return cand
            # one refinement attempt with trial feedback
            prompt2 = (
                prompt + "\n\nA candidate version scored " + str(trial.get("score"))
                + " on practice tasks (current score " + str(report["score"]) + "). "
                + "Its failures:\n"
                + "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"]
                              + "\nGOT: " + r["got"]
                              for r in trial.get("results", []) if not r.get("correct"))[:4]
                + "\n\nFix the general method and reply with the complete new file in one "
                + FENCE + "python code block."
            )
            cand2 = _extract_code(env.big(prompt2))
            compile(cand2, "cand2", "exec")
            if "def solve(" in cand2 and "def improve(" in cand2:
                try:
                    trial2 = env.trial(cand2)
                except Exception:
                    trial2 = None
                if trial2 is None or trial2.get("score", 0) >= report["score"]:
                    return cand2
    except Exception:
        pass
    return source
