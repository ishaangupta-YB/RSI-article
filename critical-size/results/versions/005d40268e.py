 block."
        )
        reply = env.small(prog_prompt, max_tokens=400)
        code = _extract_code(reply)
        if code:
            res = env.python(code, stdin="")
            out = (res.get("stdout") or "").strip()
            err = res.get("stderr") or ""
            if out and "Traceback" not in err:
                ans = _clean_output(out)
                if ans:
                    return ans
    except Exception:
        pass

    # Strategy 2: Directly ask the small model for the final answer.
    try:
        direct = env.small(
            "TASK: " + task + "\n\n"
            "Reply with ONLY the final answer - a number or a short phrase. "
            "No explanation, no labels, no extra words.",
            max_tokens=350,
        )
        ans = _salvage_answer(direct)
        if ans:
            return ans
    except Exception:
        pass

    # Strategy 3: One more try with a programmatic approach for common task types.
    try:
        ans = _heuristic(task, env)
        if ans:
            return ans
    except Exception:
        pass

    return ""


def _clean_output(out):
    """Extract a clean answer from program stdout."""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    # Prefer the last non-empty line (often the final print)
    for line in reversed(lines):
        # Strip common prefixes
        low = line.lower()
        for p in ("answer:", "result:", "output:", "final answer:", "the answer is"):
            if low.startswith(p):
                line = line[len(p):].strip()
                low = line.lower()
        if line:
            return line
    return None


def _extract_code(text):
    """Pull a python code block out of text."""
    for fence in (FENCE + "python", FENCE):
        if fence in text:
            try:
                after = text.split(fence, 1)[1]
                code = after.split(FENCE, 1)[0]
                compile(code, "<x>", "exec")
                return code
            except Exception:
                continue
    try:
        compile(text, "<x>", "exec")
        if "print" in text:
            return text
    except Exception:
        pass
    return None


def _salvage_answer(text):
    """Try to pull a clean final answer out of a noisy reply."""
    t = text.strip()
    if not t:
        return None
    for p in ("answer:", "final answer:", "the answer is", "result:", "output:"):
        if t.lower().startswith(p):
            t = t[len(p):].strip()
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        first = lines[0]
        if first.endswith(".") and not first[-2:-1].isdigit():
            first = first[:-1].strip()
        # Remove trailing explanation after a colon or dash if the first part looks complete
        if first:
            return first
    return None


def _heuristic(task, env):
    """Handle some common task patterns directly in Python."""
    import re
    t = task.strip()

    # Reversing a word
    m = re.search(r"Spell this word backward.*?:\s*(\S+)", t, re.I)
    if m:
        return m.group(1)[::-1]

    # Count 1 bits
    m = re.search(r"(\d+)\s*(?:are there in the binary|in binary)", t, re.I)
    if not m:
        m = re.search(r"binary representation of the number (\d+)", t, re.I)
    if m and "1 bits" in t.lower():
        n = int(m.group(1))
        return str(bin(n).count("1"))

    # Probability of exactly k heads in n flips
    m = re.search(
        r"probability of getting exactly (\d+) heads? in (\d+) fair coin flips",
        t, re.I,
    )
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        from math import comb
        return repr(comb(n, k) / 2 ** n)

    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))