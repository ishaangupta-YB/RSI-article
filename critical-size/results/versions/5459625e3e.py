
"""Version 2: improved solve() with better task routing and answer cleaning."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract a python code block from a reply, or None."""
    if not reply:
        return None
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            return None
        code = parts[0]
        if code.startswith("python\n"):
            code = code[len("python\n"):]
        candidates = [code]
    else:
        candidates = [p.split(FENCE, 1)[0] for p in parts]
    for c in candidates:
        try:
            compile(c, "snippet.py", "exec")
            return c
        except (SyntaxError, ValueError):
            continue
    return candidates[0] if candidates else None


def _try_python(env, code, stdin=""):
    """Run python safely, return stripped stdout or None."""
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if out:
            return out
        return None
    except Exception:
        return None


def _clean(text):
    """Strip common wrappers from a model reply."""
    if text is None:
        return ""
    t = text.strip()
    # Strip code fences
    if t.startswith("```"):
        parts = t.split("```")
        if len(parts) >= 3:
            t = parts[1]
            if "\n" in t:
                first, rest = t.split("\n", 1)
                if first.strip() in ("python", "py", "text", ""):
                    t = rest
    t = t.strip()
    # Strip leading labels
    for label in ("answer:", "final answer:", "final:", "result:", "the answer is"):
        if t.lower().startswith(label):
            t = t[len(label):].strip()
    # Strip surrounding quotes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    # If multi-line, take last non-empty line
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    if len(lines) > 1:
        # Heuristic: if last line is short and looks like an answer, use it
        if len(lines[-1]) < 100:
            t = lines[-1]
        else:
            t = lines[0]
    return t.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    lowered = task.lower()

    # Detect task type
    wants_comma_list = "comma-separated" in lowered or "comma separated" in lowered
    wants_fraction = "fraction" in lowered or "reduced fraction" in lowered
    is_relationship = ("what is" in lowered and "to" in lowered and 
                       ("married" in lowered or "child" in lowered or 
                        "relationship" in lowered))
    is_reverse = "reverse" in lowered and ("list" in lowered or "words" in lowered)

    # Strong computational signals
    comp_signals = [
        "how many", "count", "total", "sum", "minimum", "maximum",
        "calculate", "compute", "odds", "probability", "chance",
        "tickets", "seats", "each", "divide", "split",
    ]
    comp_score = sum(1 for s in comp_signals if s in lowered)

    # --- Attempt 1: generate and run a Python program ---
    if comp_score >= 2 or wants_fraction or is_reverse:
        prog_prompt = (
            "Write a short Python program that reads nothing from stdin, "
            "computes the answer to the task below, and prints ONLY the final "
            "answer (no extra text, no explanation). The task:\n\n"
            + task
            + "\n\nReply with only the Python code in a ```python block."
        )
        try:
            prog_reply = env.small(prog_prompt, max_tokens=400)
            code = extract_code(prog_reply)
            if code:
                out = _try_python(env, code)
                if out and len(out.strip()) < 500:
                    ans = _clean(out)
                    if ans:
                        return ans
        except Exception:
            pass

    # --- Attempt 2: direct answer from small model ---
    prompt2 = (
        task
        + "\n\nReply with ONLY the final answer. No explanation, no extra text, "
        "no code fences. Just the answer itself."
    )
    try:
        ans = env.small(prompt2, max_tokens=350)
        ans = _clean(ans)
        if ans and len(ans) <= 300:
            return ans
    except Exception:
        pass

    # --- Attempt 3: retry with clearer instruction ---
    try:
        ans2 = env.small(
            task + "\n\nFinal answer only:",
            max_tokens=350,
        )
        ans2 = _clean(ans2)
        if ans2 and len(ans2) <= 300:
            return ans2
        return ans if ans else ans2
    except Exception:
        return ans if ans else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    lines = []
    for r in wrong:
        lines.append(
            "TASK: " + str(r["task"])
            + "\nEXPECTED: " + str(r["expected"])
            + "\nGOT: " + str(r.get("got", ""))
            + "\nERROR: " + str(r.get("error", ""))
        )
    cases = "\n\n".join(lines)

    # Also include correct examples for pattern learning
    right = [r for r in report["results"] if r["correct"]][:3]
    rlines = []
    for r in right:
        rlines.append(
            "TASK: " + str(r["task"])
            + "\nEXPECTED: " + str(r["expected"])
        )
    good_cases = "\n\n".join(rlines)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nTASKS YOU GOT WRONG:\n" + cases
        + "\n\nTASKS YOU GOT RIGHT (for reference):\n" + good_cases
        + "\n\nIMPORTANT GUIDANCE:\n"
        "- solve() must use env.small for reasoning, may use env.python to compute.\n"
        "- For arithmetic/word problems: generate a Python program and run it.\n"
        "- For list reversal: generate a Python program.\n"
        "- For probability/fractions: generate a Python program.\n"
        "- For relationship/commonsense: ask env.small directly.\n"
        "- Clean answers thoroughly: strip fences, labels, quotes, extra whitespace.\n"
        "- If the answer format is specified (comma-separated, fraction), ensure "
        "the output matches that format.\n"
        "- Return a plain string.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code_reply(env.big(prompt))


def extract_code_reply(reply):
    """Extract the full file from a reply."""
    if not reply:
        return ""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            return reply
        return parts[0].rsplit(FENCE, 1)[0] if FENCE in parts[0] else parts[0]
    # Join all parts (the file itself may contain fences)
    full = (FENCE + "python").join(parts)
    # Remove trailing fence
    if full.rstrip().endswith(FENCE):
        full = full.rstrip()[:-len(FENCE)]
    return full
