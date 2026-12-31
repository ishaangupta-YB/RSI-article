
"""Version 3: solve() first tries to compute the answer deterministically in
plain Python for common task families (reverse a word list, spell a word
backward, hex/bitwise expressions, minimum swaps to make a binary string
alternating) -- these cost zero env.small calls and avoid the small model's
weaknesses entirely. Otherwise it has the small model write a Python program,
runs it with env.python (reusing the captured error for one repair retry),
then falls back to step-by-step reasoning with an ANSWER: line, then a direct
answer. Answer extraction strips prefixes, quotes, emphasis and LaTeX.
improve() asks env.big for a better whole file with a clearer prompt."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
            p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Pull Python source out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    text = reply.strip()
    if text.startswith(("import ", "from ", "def ", "print")):
        return text
    lines = text.splitlines()
    code_lines = [l for l in lines if l.startswith((" ", "\t", "import ", "from ",
                                                    "def ", "print", "x", "n", "r"))]
    return "\n".join(code_lines) if code_lines else text


def _clean_answer(text):
    """Trim a raw answer down to the final value."""
    if text is None:
        return ""
    lines = [l.strip() for l in str(text).strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    low = ans.lower()
    for pref in ("answer:", "final answer:", "the answer is", "answer is",
                 "so the answer is"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
            break
    ans = ans.strip().strip("$").strip()
    ans = ans.replace("\\[", " ").replace("\\]", " ").replace("\\(", " ").replace("\\)", " ")
    ans = ans.strip().strip("$").strip()
    while ans.startswith(("*", "_")) and ans.endswith(("*", "_")) and len(ans) > 2:
        ans = ans[1:-1].strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    if ans.endswith(".") and ans.count(".") == 1:
        ans = ans[:-1]
    return ans.strip()


def _usable(out):
    """Is a program's stdout a plausible single-line answer?"""
    if not out:
        return False
    lines = [l for l in out.strip().splitlines() if l.strip()]
    if not lines or len(lines) > 3:
        return False
    last = lines[-1]
    if len(last) > 300:
        return False
    low = last.lower()
    if "traceback" in low or "error" in low:
        return False
    return True


def _try_run(code, env):
    """Run code once. Return (cleaned_answer, error_message)."""
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError) as e:
        return None, "SyntaxError: " + str(e)[:200]
    try:
        result = env.python(code)
    except Exception as e:
        return None, "the program failed to run: " + str(e)[:150]
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if _usable(out):
        return _clean_answer(out), ""
    if err:
        return None, err[:300]
    return None, "the program printed nothing useful (stdout was: " + out[:100] + ")"


def _min_swaps_alternating(s):
    """Minimum swaps to make binary string s alternating, or -1."""
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    best = -1
    for first in ("0", "1"):
        second = "1" if first == "0" else "0"
        need_first = (n + 1) // 2
        need_second = n // 2
        if (first == "0" and zeros != need_first) or \
           (first == "1" and ones != need_first):
            continue
        mism = sum(1 for i, c in enumerate(s)
                   if c != (first if i % 2 == 0 else second))
        cand = mism // 2
        if best == -1 or cand < best:
            best = cand
    return best


def _deterministic(task):
    """Try to compute the answer directly in Python. Return None if the task
    does not match a known pattern."""
    low = task.lower()
    try:
        # 1. Spell a word backward.
        m = re.search(r"spell this word backward[^:\n]*:\s*([A-Za-z]+)\s*$",
                      task, re.IGNORECASE | re.MULTILINE)
        if m:
            return m.group(1)[::-1]

        # 2. Reverse a list of words.
        if "reverse this list of words" in low or "reverse this list" in low:
            lines = [l.strip() for l in task.strip().splitlines() if l.strip()]
            items = None
            for l in reversed(lines):
                if "," in l and not l.lower().startswith(("reverse", "provide", "answer")):
                    items = [w.strip() for w in l.split(",") if w.strip()]
                    break
            if items and len(items) > 1:
                sep = ", " if "space after the comma" in low else ","
                return sep.join(reversed(items))

        # 3. Hexadecimal bitwise expression.
        if "hexidecimal" in low or "hexadecimal" in low:
            expr = None
            for l in reversed(task.strip().splitlines()):
                l = l.strip()
                if "0x" in l and re.fullmatch(r"[0-9a-fA-FxX()\s<<>>+\-*&|^~]+", l):
                    expr = l
                    break
            if expr:
                val = eval(expr, {"__builtins__": {}}, {})
                if isinstance(val, int):
                    return hex(val)

        # 4. Minimum swaps to make a binary string alternating.
        if "alternating" in low and "swap" in low:
            cands = re.findall(r"[01]{10,}", task)
            if cands:
                s = cands[-1]
                r = _min_swaps_alternating(s)
                if r is not None:
                    return str(r)
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Zero-cost deterministic attempts first.
    ans = _deterministic(task)
    if ans is not None:
        return ans

    calls = 0
    prog_prompt = (
        "Write a short Python 3 program (standard library only, no input(), no "
        "arguments) that computes the answer to the task below. The program must "
        "actually compute the answer, not echo the input. It must print exactly "
        "one line: the final answer, formatted exactly as the task requests "
        "(same wording, order, separators, and capitalization). No explanation, "
        "no labels, no quotes around the answer, no code fences.\n\n"
        "TASK: " + task
    )
    code = None
    err = "no program was produced"
    try:
        code = _extract_code(env.small(prog_prompt, max_tokens=400))
        calls += 1
    except Exception:
        pass

    if code is not None:
        ans, err = _try_run(code, env)
        if ans is not None:
            return ans
        # One repair attempt, reusing the captured error (no extra run).
        if calls < 3:
            fix_prompt = (
                "This Python program was meant to solve a task but is broken or "
                "prints the wrong thing.\n\nPROGRAM:\n" + code[:1200] +
                "\n\nPROBLEM: " + err +
                "\n\nRewrite the full corrected program. It must compute the "
                "answer (not echo the input) and print exactly one line: the "
                "final answer in the exact format the task requests. Standard "
                "library only, no input(), no code fences.\n\n"
                "TASK: " + task
            )
            try:
                code2 = _extract_code(env.small(fix_prompt, max_tokens=400))
                calls += 1
                ans, err = _try_run(code2, env)
                if ans is not None:
                    return ans
            except Exception:
                pass

    # Reasoning fallback with an ANSWER: line.
    if calls < 3:
        try:
            reply = env.small(
                "Solve this task step by step. On the last line write "
                "\"ANSWER: <final answer>\" where <final answer> is only the final "
                "answer, in the exact format the task requests, with no extra "
                "words.\n\nTASK: " + task,
                max_tokens=400)
            calls += 1
            lines = [l.strip() for l in reply.splitlines() if l.strip()]
            for l in reversed(lines):
                if l.upper().startswith("ANSWER"):
                    cleaned = _clean_answer(l)
                    if cleaned:
                        return cleaned
            cleaned = _clean_answer(reply)
            if cleaned:
                return cleaned
        except Exception:
            pass

    # Last resort: direct answer.
    try:
        return env.small(
            "Reply with only the final answer to the task, in the exact format it "
            "requests, nothing else.\n\nTASK: " + task).strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) +
        "\nGOT: " + str(r["got"]) + ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Its whole program is one Python "
        "file with two functions: solve(task, env) and improve(source, report, env). "
        "Rewrite the file so that solve() gets more tasks right.\n\n"
        "Hard limits solve() must respect: at most 3 env.small calls per task "
        "(each under 400 tokens), at most 6 env.python runs per task, standard "
        "library only.\n\n"
        "What the small model is good/bad at: it is WEAK at mental arithmetic and "
        "spelling, and DECENT at writing short Python programs. So solve() should "
        "prefer computing answers directly in Python when the task matches a "
        "recognizable pattern (costing zero small-model calls), otherwise have the "
        "small model write a program that computes the answer and run it with "
        "env.python, with a repair retry if the program fails, then fall back to "
        "step-by-step reasoning with an ANSWER: line, then a direct answer.\n\n"
        "Guidelines:\n"
        "- Answer extraction must be robust: strip prefixes like 'ANSWER:', quotes, "
        "markdown emphasis, and LaTeX wrappers; take the last meaningful line.\n"
        "- Answers are compared by exact match after trimming, so the final string "
        "must match the requested format (e.g. comma-separated lists, plain words, "
        "plain decimals).\n"
        "- Deterministic Python handling of common families (reversing word lists, "
        "spelling words backward, hex/bitwise expressions, binary-string swap "
        "problems) removes the small model's arithmetic/spelling weakness for "
        "those tasks entirely.\n"
        "- Keep both functions and their signatures. Only the standard library.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code "
        "block, and nothing else."
    )
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
