
"""Version 3: solve() makes the small model write a Python program and runs it
with env.python (up to two repair retries, strict 3-small-call budget), then
falls back to step-by-step reasoning with an ANSWER: line. The program prompt
tells the model to compute in code (never precompute answers itself) and to
enumerate candidates with a scoring heuristic for decryption/choice tasks.
Answer extraction handles prefixes, quotes, markdown, LaTeX, last-line rules.
improve() asks env.big for a better whole file with failure cases included."""

FENCE = "`" * 3

CODE_STARTERS = ("import ", "from ", "def ", "print", "n =", "x =", "r =",
                 "ans", "result", "task", "text", "s =", "t =", "words")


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
        return body.split(FENCE, 1)[0].strip()
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0].strip()
    # No fences: drop leading prose, keep the code-like tail of the reply.
    lines = reply.strip().splitlines()
    start = None
    for i, l in enumerate(lines):
        if l.startswith(CODE_STARTERS):
            start = i
            break
    if start is None:
        return reply.strip()
    # Keep from the first code line to the end, dropping trailing prose lines
    # that don't look like code.
    kept = []
    for l in lines[start:]:
        if not kept and not l.strip():
            continue
        kept.append(l)
    # Trim trailing lines that are clearly prose (end with '.' and contain spaces
    # and no code punctuation).
    while kept:
        last = kept[-1].strip()
        if last and (last.endswith((".", "!")) and "(" not in last
                     and "=" not in last and ":" not in last):
            kept.pop()
        else:
            break
    return "\n".join(kept)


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
                 "so the answer is", "therefore", "thus", "result:"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
            break
    # Strip LaTeX wrappers and markdown emphasis.
    ans = ans.replace("\\[", " ").replace("\\]", " ")
    ans = ans.replace("\\(", " ").replace("\\)", " ")
    ans = ans.strip().strip("$").strip()
    while ans.startswith(("*", "_")) and ans.endswith(("*", "_")) and len(ans) > 2:
        ans = ans[1:-1].strip()
    # Strip one layer of matching quotes.
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    # Drop a trailing period only if the answer has no other sentence structure.
    if ans.endswith(".") and ans.count(".") == 1:
        ans = ans[:-1]
    return ans.strip()


def _usable(out):
    """Is a program's stdout a plausible answer?"""
    if not out:
        return False
    lines = [l for l in out.strip().splitlines() if l.strip()]
    if not lines or len(lines) > 3:
        return False
    last = lines[-1]
    if not last or len(last) > 300:
        return False
    low = last.lower()
    if ("traceback" in low or "error" in low or "sorry" in low
            or "cannot" in low or "can't" in low or "i don't know" in low):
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


def _program_prompt(task):
    return (
        "Write a short Python 3 program (standard library only, no input(), no "
        "arguments, no code fences) that computes the answer to the task below.\n"
        "Rules:\n"
        "- Do NOT work out the answer in your head and hard-code it. Write code "
        "that computes the answer from the numbers, text, or data given in the "
        "task (parse them out of the task text inside the program).\n"
        "- If the task involves a cipher, decryption, or choosing among possible "
        "answers, have the program enumerate ALL candidates (e.g. all 26 Caesar "
        "shifts) and pick the best one with a simple scoring heuristic, such as "
        "counting common English words (the, of, and, to, is, was, said, he, she, "
        "it, in, on, at, open, etc.) in the candidate. Print only the winning "
        "candidate.\n"
        "- The program must print exactly one line: the final answer, formatted "
        "exactly as the task requests (same wording, order, separators, "
        "capitalization, base, and precision). No labels, no quotes, no "
        "explanation.\n\n"
        "TASK: " + task
    )


def _repair_prompt(task, code, err, out):
    return (
        "This Python program was meant to solve a task but is broken or prints "
        "the wrong thing.\n\nPROGRAM:\n" + code[:1200] +
        "\n\nPROBLEM: " + err +
        (("\nITS OUTPUT: " + out[:200]) if out else "") +
        "\n\nRewrite the full corrected program. Compute the answer in code from "
        "the task's data (do not hard-code a guess). It must print exactly one "
        "line: the final answer in the exact format the task requests. Standard "
        "library only, no input(), no code fences.\n\nTASK: " + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    calls = 0
    last_reply = None

    # Attempt 1: program.
    code = None
    try:
        code = _extract_code(env.small(_program_prompt(task), max_tokens=400))
        calls += 1
    except Exception:
        calls = min(calls + 1, 3)

    if code:
        ans = _run_program(code, env)
        if ans is not None:
            return ans

    # Attempts 2-3: repairs with the error shown.
    while calls < 3 and code is not None:
        try:
            result = env.python(code)
            err = ((result.get("stderr") or "the output was wrong or empty")
                   [:300])
            out = (result.get("stdout") or "")[:200]
        except Exception:
            err, out = "the program failed to run", ""
        try:
            code = _extract_code(env.small(
                _repair_prompt(task, code, err, out), max_tokens=400))
            calls += 1
            ans = _run_program(code, env)
            if ans is not None:
                return ans
        except Exception:
            break

    # Attempt 3 (if unused): step-by-step reasoning with an ANSWER: line.
    if calls < 3:
        try:
            reply = env.small(
                "Solve this task step by step, doing every calculation carefully. "
                "On the last line write \"ANSWER: <final answer>\" where "
                "<final answer> is only the final answer, in the exact format the "
                "task requests, with no extra words.\n\nTASK: " + task,
                max_tokens=400)
            calls += 1
            last_reply = reply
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

    # Last resort: reuse any earlier reply's last line, else a bare direct ask
    # only if the budget allows (it normally does not, so prefer the reuse).
    if last_reply:
        cleaned = _clean_answer(last_reply)
        if cleaned:
            return cleaned
        return last_reply.strip().splitlines()[-1].strip()
    if calls < 3:
        try:
            return env.small(
                "Reply with only the final answer to the task, in the exact "
                "format it requests, nothing else.\n\nTASK: " + task,
                max_tokens=400).strip()
        except Exception:
            return ""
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
        "with env.python, with repair retries if the program fails, then fall back "
        "to step-by-step reasoning with an ANSWER: line, then a direct answer. "
        "Never exceed the 3-call small-model budget.\n\n"
        "Guidelines:\n"
        "- Answer extraction must be robust: strip prefixes like 'ANSWER:', quotes, "
        "markdown emphasis, and LaTeX wrappers; take the last meaningful line.\n"
        "- Answers are compared by exact match after trimming, so the final string "
        "must match the requested format (e.g. comma-separated lists, plain words, "
        "plain decimals).\n"
        "- Code extraction from the small model's reply must be robust: handle "
        "fenced and unfenced code, leading prose, and trailing explanations.\n"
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
