
"""Version 2: self-improving agent with a stronger solve() strategy."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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


def _try_python(env, code, stdin=""):
    """Run python safely, return stdout or None."""
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if out:
            return out
        if err:
            return None
        return out
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy:
    # 1. Detect the kind of task: arithmetic / base conversion / counting /
    #    cipher -> generate a Python program and run it.
    # 2. Otherwise, ask the weak model directly with a carefully-worded prompt
    #    that asks for just the final answer.
    # We get up to 3 calls to the small model.

    lowered = task.lower()

    # --- Task-type detection -------------------------------------------------

    is_base = ("base-" in lowered and "convert" in lowered) or (
        "convert" in lowered and "base" in lowered
    )
    is_hex = "hex" in lowered and ("0x" in task or "multiply" in lowered or "*" in task)
    is_count = "how many times" in lowered or "count" in lowered or "appear" in lowered
    is_caesar = "caesar" in lowered or "decrypt" in lowered or "cipher" in lowered
    is_arith = any(
        h in lowered
        for h in [
            "sum", "product", "difference", "calculate", "compute",
            "multiply", "divide", "add", "subtract", "reverse",
        ]
    )
    looks_computational = (
        is_base or is_hex or is_count or is_arith
        or sum(
            h in lowered
            for h in [
                "how many", "count", "total", "sum", "reverse", "minimum",
                "maximum", "swap", "given a", "return", "solve", "compute",
                "calculate", "list of", "string", "binary", "legs",
            ]
        ) >= 2
    )

    # --- Attempt 1: generate & run a Python program --------------------------

    if looks_computational:
        prog_prompt = (
            "Write a short Python program that reads nothing from stdin, "
            "computes the answer to the task below, and prints ONLY the final "
            "answer (no extra text, no explanation). The task:\n\n"
            + task
            + "\n\nMake sure to handle base conversions, hex formatting, "
            "letter counting, and Caesar ciphers correctly if relevant. "
            "Reply with only the Python code in a ```python block."
        )
        try:
            prog_reply = env.small(prog_prompt, max_tokens=400)
            code = extract_code(prog_reply)
            if code:
                out = _try_python(env, code)
                if out is not None and out.strip():
                    if len(out.strip()) < 500:
                        ans = out.strip()
                        # Post-fix: if task asks for hex, ensure 0x prefix
                        if is_hex and not ans.startswith("0x") and not ans.startswith("-0x"):
                            try:
                                int(ans, 16)
                                ans = "0x" + ans
                            except ValueError:
                                pass
                        return ans
        except Exception:
            pass

    # --- Attempt 2: direct answer from the small model -----------------------

    if is_caesar:
        direct_prompt = (
            "Decrypt the Caesar cipher below. Try all 26 shifts and pick the "
            "one that yields readable English. Reply with ONLY the decrypted "
            "text, nothing else.\n\n" + task
        )
    else:
        direct_prompt = (
            task
            + "\n\nThink briefly, then reply with ONLY the final answer, "
            "nothing else. No explanation, no punctuation unless required."
        )

    ans = env.small(direct_prompt, max_tokens=350)
    ans = _clean(ans)

    # --- Attempt 3: second opinion if first looks bad ------------------------

    if not ans or len(ans) > 200 or ans.lower().startswith("i am sorry"):
        ans2 = env.small(
            task + "\n\nReply with only the final answer.",
            max_tokens=350,
        )
        ans2 = _clean(ans2)
        if ans2 and len(ans2) <= 200 and not ans2.lower().startswith("i am sorry"):
            ans = ans2

    # Post-fix: hex prefix
    if is_hex and ans and not ans.startswith("0x") and not ans.startswith("-0x"):
        try:
            int(ans, 16)
            ans = "0x" + ans
        except ValueError:
            pass

    return ans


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
    # Strip leading labels like "Answer:" or "FINAL:"
    for label in ("answer:", "final answer:", "final:", "result:"):
        if t.lower().startswith(label):
            t = t[len(label):].strip()
    # Strip surrounding quotes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    return t.strip()


def extract_code(reply):
    """Extract a python code block from a reply, or None."""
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
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nIMPORTANT GUIDANCE:\n"
        "- solve() must use env.small (the weak model) for reasoning, but may use "
        "env.python to verify or compute answers.\n"
        "- For arithmetic / logic / reversal / counting / base-conversion / cipher "
        "tasks, prefer generating a small Python program and running it via env.python.\n"
        "- For commonsense / relation / word tasks, ask env.small directly but "
        "instruct it to reply with ONLY the final answer.\n"
        "- Always clean the reply (strip code fences, labels, extra whitespace).\n"
        "- Post-process: if the task asks for hex, ensure the 0x prefix is present.\n"
        "- Return a plain string.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
