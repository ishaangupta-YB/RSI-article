
"""Version 8: writes, runs, verifies and repairs Python programs; guards against code leaking as answers."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if reply is None:
        raise ValueError("no file in the reply")
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # try plain fences
        parts = reply.split(FENCE)[1::2]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = []
        for p in parts:
            body = p
            if body.startswith("python"):
                body = body[len("python"):]
            blocks.append(body)
    else:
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


def _clean(reply):
    """Strip code fences / leading prose from a model reply, returning code text."""
    if reply is None:
        return ""
    r = reply.strip()
    if FENCE in r:
        # take the first fenced block, preferring python-tagged
        idx = r.find(FENCE + "python")
        if idx >= 0:
            body = r[idx + len(FENCE + "python"):]
        else:
            idx = r.find(FENCE)
            body = r[idx + len(FENCE):]
        body = body.split(FENCE, 1)[0]
        return body.strip()
    return r


def _run(env, code, stdin=""):
    try:
        res = env.python(code, stdin)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        return out, err
    except Exception as e:
        return "", str(e)


def _looks_like_code(text):
    """Rough check whether a reply looks like a Python program rather than an answer."""
    if not text:
        return False
    markers = ("import ", "def ", "print(", "for ", "while ", " = ", "if ", "return ", "```")
    return any(m in text for m in markers)


def _looks_like_code_output(text):
    """Detect output that is actually leaked source code (e.g. 'print(x)')."""
    if not text:
        return False
    t = text.strip()
    if len(t) > 60:
        return False
    for m in ("print(", "def ", "import ", "return ", " = ", "==", "!="):
        if m in t:
            return True
    # bare variable name / expression echo
    if t.replace("_", "").replace(".", "").isalnum() and t[0].isalpha() and len(t) > 8:
        return True
    return False


def _is_prose(text):
    """Detect an explanation-style reply that should not be used as a final answer."""
    if not text:
        return True
    t = text.strip()
    if "\n\n" in t and len(t) > 120:
        return True
    low = t.lower()
    for m in ("step-by-step", "here's the", "here is the", "to convert", "we need to",
              "let's", "first,", "so the answer is", "therefore", "the final answer is"):
        if m in low:
            return True
    return False


def _clean_answer(text):
    """Clean a direct-answer reply: take last non-empty line, strip quotes/fences."""
    if text is None:
        return ""
    t = text.strip()
    if FENCE in t:
        t = _clean(t)
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pre in ("Answer:", "Final answer:", "The answer is", "answer:", "Result:"):
        if ans.lower().startswith(pre.lower()):
            ans = ans[len(pre):].strip()
    ans = ans.strip("`").strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans.strip()


def _strip_boxed(text):
    """If the answer is wrapped in \\boxed{...}, extract the contents."""
    if "\\boxed{" in text:
        i = text.index("\\boxed{") + len("\\boxed{")
        depth = 1
        j = i
        while j < len(text) and depth > 0:
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
            j += 1
        return text[i:j - 1].strip()
    return text


def _finalize(text):
    """Final cleanup of an answer string."""
    if text is None:
        return ""
    t = text.strip()
    t = _strip_boxed(t)
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if lines:
        t = lines[-1]
    t = t.strip().strip("`").strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    return t.strip()


def _run_and_capture(env, code):
    """Run code and return (output, error)."""
    out, err = _run(env, code)
    return out.strip(), err.strip()


def _prog_prompt(task):
    return (
        "Write a short Python 3 program (standard library only) that computes the answer to the task below "
        "and prints ONLY the final answer to stdout, with no extra text, no labels, no units.\n"
        "Rules:\n"
        "- Use exact integer / Fraction arithmetic where relevant. Never use floats for money or probabilities unless asked.\n"
        "- For probability questions, compute numerator and denominator exactly, then print as a reduced fraction "
        "OR as a decimal if the task expects a decimal (use Fraction and format carefully).\n"
        "- For 'net proceeds' / percentage problems: compute the fee amounts, subtract all fees and loan, print the integer.\n"
        "- For bit counting: use bin(n).count('1').\n"
        "- For base conversion: implement conversion manually or use int(s, base) and format.\n"
        "- For family relationships: build a dict of parent->children and spouse pairs, then derive the relationship "
        "by walking the graph (e.g., parent's child = son/daughter; spouse of parent = mother/father).\n"
        "- For decryption/ciphers: implement the cipher exactly as described.\n"
        "- Do NOT hardcode the answer; compute it.\n"
        "- The program must print exactly one line: the answer.\n"
        "Reply with only a ```python code block.\n\n"
        "TASK:\n" + task
    )


def _verify_prompt(task, code, out):
    return (
        "You wrote this Python program for the task below. It printed the output shown. "
        "Check carefully whether the output truly answers the task: correct arithmetic, correct counting, "
        "correct decryption, correct format, correct units (none if not asked). "
        "If it is wrong, reply with a corrected ```python program that prints the right answer. "
        "If it is correct, reply with exactly: OK\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:\n" + code + "\n\nOUTPUT:\n" + out
    )


def _is_valid_answer(ans):
    """Reject answers that are empty, code, or obviously wrong-shaped."""
    if not ans:
        return False
    a = ans.strip()
    if not a:
        return False
    if _looks_like_code_output(a):
        return False
    if _is_prose(a):
        return False
    return True


def solve(task, env):
    """Answer one task by asking the small model to write a program, then running and verifying it."""
    calls = 0
    candidates = []
    last_code = ""
    last_out = ""

    # Step 1: ask for a short Python program that prints the answer.
    reply = env.small(_prog_prompt(task), temperature=0.0, max_tokens=400)
    calls += 1
    code = _clean(reply)

    out, err = "", ""
    if code and not _looks_like_code(code) and len(code) < 200 and not _is_prose(code):
        cand = _clean_answer(code)
        if _is_valid_answer(cand):
            candidates.append(cand)
            out = cand
    elif code and _looks_like_code(code):
        last_code = code
        out, err = _run_and_capture(env, code)
        last_out = out
        if out and _is_valid_answer(out):
            candidates.append(out)
        else:
            out = ""

    # Step 2: if the program failed, produced nothing, or produced code-looking output, ask to fix.
    if (not out) and calls < 3:
        if last_code:
            fix_prompt = (
                "This Python program failed, printed nothing, or printed something that is not a valid answer. "
                "Fix it so it prints the correct final answer as a single line with no extra text.\n"
                "Reply with only a ```python code block.\n\n"
                "TASK:\n" + task + "\n\nPROGRAM:\n" + last_code + "\n\nERROR:\n" + (err or "no valid output")
            )
        else:
            fix_prompt = _prog_prompt(task)
        reply2 = env.small(fix_prompt, temperature=0.0, max_tokens=400)
        calls += 1
        code2 = _clean(reply2)
        if code2 and _looks_like_code(code2):
            last_code = code2
            out2, err2 = _run_and_capture(env, code2)
            last_out = out2
            if out2 and _is_valid_answer(out2):
                candidates.append(out2)
                out = out2
            else:
                out = ""

    # Step 3: verification pass on the best candidate.
    if out and calls < 3:
        vreply = env.small(_verify_prompt(task, last_code, out), temperature=0.0, max_tokens=400)
        calls += 1
        vcode = _clean(vreply)
        if vcode and "OK" not in vreply.strip()[:10] and _looks_like_code(vcode):
            vout, verr = _run_and_capture(env, vcode)
            if vout and _is_valid_answer(vout):
                candidates.append(vout)
                out = vout

    # Step 4: if we still have nothing valid, try a direct answer.
    if not out and calls < 3:
        direct_prompt = (
            "Answer the task below. Compute carefully step by step, then reply with ONLY the final answer "
            "(no explanation, no code fence, no labels).\n\n"
            "TASK:\n" + task
        )
        reply3 = env.small(direct_prompt, temperature=0.0, max_tokens=400)
        calls += 1
        cand = _clean_answer(reply3)
        if _is_valid_answer(cand):
            candidates.append(cand)
            out = cand

    # If the answer looks like prose, try to salvage the last line.
    if out and _is_prose(out):
        salvaged = _clean_answer(out)
        if salvaged and not _is_prose(salvaged) and _is_valid_answer(salvaged):
            out = salvaged

    # Final cleanup.
    if out:
        out = _finalize(out)
    if out and not _is_valid_answer(out):
        # last resort: if we have any candidate, use it
        for c in reversed(candidates):
            if _is_valid_answer(c):
                out = _finalize(c)
                break

    return (out or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Focus on: never leaking source code as the answer, exact arithmetic (Fraction/int), "
        "verification of outputs, and robust code extraction.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
