
"""Version 3: solve() writes and runs a Python program via env.small/env.python,
with a repair retry that feeds back both errors AND format problems (units,
one-word answers, impossibility cases), then step-by-step reasoning, then a
direct answer. Adds task-format validation and unit stripping so the final
string matches the requested format. improve() asks env.big for a better file."""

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


_NUMBER_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")


def _wants_plain_number(task):
    t = task.lower()
    return bool(re.search(r"do not include units|without units|no units|"
                          r"as a (?:plain )?(?:number|decimal)", t))


def _strip_units(task, ans):
    """If the task demands a bare number, drop any unit words around it."""
    if _wants_plain_number(task):
        if _NUMBER_RE.fullmatch(ans):
            return ans
        hits = _NUMBER_RE.findall(ans)
        if len(hits) == 1:
            return hits[0].replace(",", "")
    return ans


def _format_ok(task, ans):
    """Does the cleaned answer look like the format the task requests?"""
    if not ans:
        return False
    t = task.lower()
    if re.search(r"\bone word\b", t):
        return bool(_WORD_RE.fullmatch(ans))
    if _wants_plain_number(task):
        return bool(_NUMBER_RE.fullmatch(ans))
    return True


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
                 "so the answer is", "therefore"):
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


def _run_program(code, env):
    """Run code and return a cleaned answer, or None."""
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError):
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if err and not out:
        return None
    if _usable(out):
        return _clean_answer(out)
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    calls = 0
    prog_prompt = (
        "Write a short Python 3 program (standard library only, no input(), no "
        "arguments) that computes the answer to the task below.\n"
        "Rules for the program:\n"
        "- Put every piece of data from the task into the program as literals; "
        "compute the answer, never guess it.\n"
        "- If the task includes a worked example, first make the program verify "
        "its logic against that example.\n"
        "- Handle edge cases: if the task says something may be impossible, check "
        "for impossibility and print the specified value (often -1).\n"
        "- Print exactly one line: the bare final answer in the exact format the "
        "task requests. If the task asks 'how many' or 'how much', print just the "
        "number with no units, labels, or quotes. If the task asks for one word, "
        "print just that word. No code fences, no explanation.\n\n"
        "TASK: " + task
    )
    code = None
    try:
        code = _extract_code(env.small(prog_prompt, max_tokens=400))
        calls += 1
    except Exception:
        pass

    ans = _run_program(code, env) if code is not None else None
    if ans is not None and _format_ok(task, ans):
        return _strip_units(task, ans)

    # Repair attempt: report the error and/or the format problem.
    if code is not None and calls < 3:
        try:
            result = env.python(code)
            err = (result.get("stderr") or "").strip()
            out = (result.get("stdout") or "").strip()
        except Exception:
            err, out = "", ""
        if not err:
            err = "the program ran but its output was wrong or empty"
        problem = err[:300]
        if out:
            problem += "\nIt printed: " + out.strip().splitlines()[-1][:120]
        if ans is not None and not _format_ok(task, ans):
            problem += ("\nThe output has the wrong format. The task requires this "
                        "exact format; if it asks for a number, print the bare "
                        "number with no units; if it asks for one word, print only "
                        "that word; if the situation is impossible, print -1.")
        fix_prompt = (
            "This Python program was meant to solve a task but is broken or "
            "prints the wrong thing.\n\nPROGRAM:\n" + code[:1200] +
            "\n\nPROBLEM: " + problem +
            "\n\nRewrite the full corrected program. Put all task data in as "
            "literals, compute the answer, check for impossible cases, and print "
            "exactly one line: the bare final answer in the exact format the task "
            "requests. Standard library only, no input(), no code fences.\n\n"
            "TASK: " + task
        )
        try:
            code2 = _extract_code(env.small(fix_prompt, max_tokens=400))
            calls += 1
            ans2 = _run_program(code2, env)
            if ans2 is not None and _format_ok(task, ans2):
                return _strip_units(task, ans2)
            if ans2 is not None:
                ans2 = _strip_units(task, ans2)
                if _format_ok(task, ans2):
                    return ans2
        except Exception:
            pass

    # Reasoning fallback with an ANSWER: line.
    if calls < 3:
        try:
            reply = env.small(
                "Solve this task step by step, computing every sum or count "
                "explicitly. Consider whether the situation might be impossible. "
                "On the last line write \"ANSWER: <final answer>\" where <final "
                "answer> is only the final answer, in the exact format the task "
                "requests (bare number with no units if it asks how many/much; "
                "one word if it asks for one word), with no extra words.\n\n"
                "TASK: " + task,
                max_tokens=400)
            calls += 1
            lines = [l.strip() for l in reply.splitlines() if l.strip()]
            cand = None
            for l in reversed(lines):
                if l.upper().startswith("ANSWER"):
                    cand = _clean_answer(l)
                    break
            if not cand:
                cand = _clean_answer(reply)
            if cand:
                cand = _strip_units(task, cand)
                return cand
        except Exception:
            pass

    # Last resort: direct answer.
    try:
        raw = env.small(
            "Reply with only the final answer to the task, in the exact format it "
            "requests, nothing else.\n\nTASK: " + task).strip()
        return _strip_units(task, _clean_answer(raw))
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
        "prefer making it write a program that computes the answer and running it "
        "with env.python, with a repair retry if the program fails, then fall back "
        "to step-by-step reasoning with an ANSWER: line, then a direct answer.\n\n"
        "Guidelines:\n"
        "- Answer extraction must be robust: strip prefixes like 'ANSWER:', quotes, "
        "markdown emphasis, and LaTeX wrappers; take the last meaningful line.\n"
        "- Answers are compared by exact match after trimming, so the final string "
        "must match the requested format (e.g. comma-separated lists, plain words, "
        "plain decimals). Strip unit words when the task says not to include them; "
        "return exactly one word when it asks for one word; return -1 when a "
        "requested transformation is impossible.\n"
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
