
"""Version 2: self-improving agent with stronger solve() strategy."""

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


def _clean(text):
    """Strip common wrappers from a model reply."""
    if text is None:
        return ""
    t = text.strip()
    if t.startswith("```"):
        parts = t.split("```")
        if len(parts) >= 3:
            t = parts[1]
            if "\n" in t:
                first, rest = t.split("\n", 1)
                if first.strip() in ("python", "py", "text", ""):
                    t = rest
    t = t.strip()
    for label in ("answer:", "final answer:", "final:", "result:"):
        if t.lower().startswith(label):
            t = t[len(label):].strip()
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


def _classify(task):
    """Return one of: 'reverse', 'hexarith', 'baseconv', 'count', 'compute', 'qa'."""
    t = task.lower()
    if "backward" in t or "backwards" in t or "reverse" in t:
        return "reverse"
    if "hexidecimal" in t or "hexadecimal" in t or "0x" in t:
        return "hexarith"
    if "convert the base" in t or "base-" in t or "base " in t and "to base" in t:
        return "baseconv"
    if "how many times" in t or "appear" in t or "count" in t:
        return "count"
    hints = ["how many", "total", "sum", "minimum", "maximum",
             "calculate", "compute", "solve"]
    if sum(h in t for h in hints) >= 1:
        return "compute"
    return "qa"


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    kind = _classify(task)

    # --- Reverse a word ---
    if kind == "reverse":
        # Find the word to reverse (last word typically, or after ':')
        import re
        m = re.search(r":\s*(\S+)\s*$", task)
        if not m:
            m = re.search(r"\b(\w+)\s*$", task)
        if m:
            word = m.group(1).strip(".,!?;:'\"")
            return word[::-1]

    # --- Hex arithmetic ---
    if kind == "hexarith":
        import re
        expr_match = re.search(r"(\(?\s*0x[0-9a-fA-F]+.*?\)?)\s*$", task)
        if expr_match:
            expr = expr_match.group(1)
            # Extract just the math expression (may be multiline)
            # Look for a line with 0x
            for line in task.splitlines():
                if "0x" in line and ("+" in line or "-" in line or "*" in line or ">>" in line or "<<" in line):
                    expr = line.strip()
                    break
            code = (
                "expr = " + repr(expr) + "\n"
                "val = eval(expr)\n"
                "if val < 0:\n"
                "    print('-' + hex(-val))\n"
                "else:\n"
                "    print(hex(val))\n"
            )
            out = _try_python(env, code)
            if out:
                return out.strip()

    # --- Base conversion ---
    if kind == "baseconv":
        import re
        m = re.search(r"base-(\d+)\s+(\S+)\s+to\s+base-(\d+)", task, re.IGNORECASE)
        if not m:
            m = re.search(r"base\s+(\d+)\s+(\S+)\s+to\s+base\s+(\d+)", task, re.IGNORECASE)
        if m:
            b1, num, b2 = int(m.group(1)), m.group(2), int(m.group(3))
            code = (
                "b1, num, b2 = %d, %r, %d\n" % (b1, num, b2)
                "digits = '0123456789abcdefghijklmnopqrstuvwxyz'\n"
                "n = 0\n"
                "for ch in num.lower():\n"
                "    n = n * b1 + digits.index(ch)\n"
                "if n == 0:\n"
                "    print('0')\n"
                "else:\n"
                "    out = ''\n"
                "    while n:\n"
                "        out = digits[n %% b2] + out\n"
                "        n //= b2\n"
                "    print(out)\n"
            )
            out = _try_python(env, code)
            if out:
                return out.strip()

    # --- Count occurrences in a string ---
    if kind == "count":
        import re
        # Pattern: letter "X" appear in the text: "...":
        m = re.search(r'letter\s+"(\w)"\s+appear.*?text:\s*"(.*?)"', task, re.IGNORECASE | re.DOTALL)
        if m:
            ch, text = m.group(1), m.group(2)
            return str(text.count(ch))
        # Generic: count X in Y
        m = re.search(r'how many times does .*?"(\w)".*?(?:in|appear)(.*?)"(.*?)"', task, re.IGNORECASE | re.DOTALL)
        if m:
            ch, text = m.group(1), m.group(3)
            return str(text.count(ch))

    # --- Generic compute via Python ---
    if kind == "compute":
        prog_prompt = (
            "Write a short Python program that reads nothing from stdin, "
            "computes the answer to the task below, and prints ONLY the final "
            "answer (no extra text). The task:\n\n"
            + task
            + "\n\nReply with only the Python code in a ```python block."
        )
        try:
            prog_reply = env.small(prog_prompt, max_tokens=400)
            code = extract_code(prog_reply)
            if code:
                out = _try_python(env, code)
                if out and out.strip() and len(out.strip()) < 500:
                    return out.strip()
        except Exception:
            pass

    # --- Direct answer from small model ---
    ans = env.small(
        task
        + "\n\nThink briefly, then reply with ONLY the final answer, "
        "nothing else. No explanation, no punctuation unless required.",
        max_tokens=350,
    )
    ans = _clean(ans)

    if not ans or len(ans) > 200:
        ans2 = env.small(
            task + "\n\nReply with only the final answer.",
            max_tokens=350,
        )
        ans2 = _clean(ans2)
        if ans2 and len(ans2) <= 200:
            ans = ans2

    return ans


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
        "- For arithmetic / logic / reversal / counting / base-conversion tasks, "
        "prefer writing deterministic Python code and running it via env.python.\n"
        "- For commonsense / relation / word tasks, ask env.small directly but "
        "instruct it to reply with ONLY the final answer.\n"
        "- Always clean the reply (strip code fences, labels, extra whitespace).\n"
        "- Return a plain string.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
