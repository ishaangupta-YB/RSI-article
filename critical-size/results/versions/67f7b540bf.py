
"""Version 4: stronger verification, better hints, multi-candidate approach."""

FENCE = "`" * "python".count("python") * 0 + "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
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


def _try_exec(env, code, stdin=""):
    if not hasattr(env, "_runs"):
        env._runs = 0
    if env._runs >= 6:
        return None
    env._runs += 1
    try:
        res = env.python(code, stdin)
        return res.get("stdout", "")
    except Exception:
        return None


def _strip_prefixes(s):
    s = s.strip()
    for prefix in ("answer:", "final answer:", "the answer is", "answer is", "result:", "final:"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):].strip()
    return s


def _looks_like_answer(ans, task):
    if not ans or not ans.strip():
        return False
    ans = ans.strip()
    if len(ans) > 600:
        return False
    if len(ans) > len(task) * 0.8:
        return False
    return True


def _format_numeric(s):
    s = s.strip()
    try:
        f = float(s)
        if abs(f - round(f)) < 1e-9:
            return str(int(round(f)))
    except ValueError:
        pass
    return s


def _detect_type(task):
    lower = task.lower()
    if "spell" in lower and "backward" in lower:
        return "reverse"
    if "caesar" in lower or "decrypt" in lower and "cipher" in lower:
        return "caesar"
    if "legs" in lower and ("animal" in lower or "deer" in lower or "dog" in lower):
        return "legs"
    if "probability" in lower or "odds" in lower or "chance" in lower or "probability" in lower:
        return "probability"
    if "cost" in lower or "spend" in lower or "buy" in lower or "total" in lower:
        return "arithmetic"
    if "how many" in lower or "count" in lower:
        return "count"
    return "general"


def _get_hint(task, dtype):
    if dtype == "reverse":
        return "HINT: Reverse the string character by character. Print ONLY the reversed word."
    if dtype == "caesar":
        return ("HINT: Try all 25 shifts. The correct shift produces readable English words. "
                "Print ONLY the decrypted text.")
    if dtype == "legs":
        return ("HINT: Common leg counts: dog=4, deer=4, cockroach=6, leech=0, "
                "bird=2, spider=8, horse=4, cow=4, cat=4, fly=6, ant=6. "
                "Multiply count by legs and sum. Print ONLY the total number.")
    if dtype == "probability":
        return ("HINT: Compute exact probability. For coin flips use combinations: "
                "C(n,k) / 2^n. For dice, enumerate all outcomes. "
                "If asked for reduced fraction, print like '1/6'. "
                "If asked for decimal, print the decimal value.")
    if dtype == "arithmetic":
        return ("HINT: Carefully compute the total. Multiply each item's cost by quantity, "
                "then sum. Print ONLY the final number.")
    if dtype == "count":
        return "HINT: Count carefully. Print ONLY the number."
    return ""


def _code_prompt(task, hint=""):
    return (
        "Write a Python program that solves this task and prints ONLY the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        + (hint + "\n\n" if hint else "")
        + "CRITICAL RULES:\n"
        "- The program must actually COMPUTE the answer from the TASK data.\n"
        "- Do NOT just print a constant or echo part of the input.\n"
        "- Print ONLY the final answer, no extra text, no labels, no explanation.\n"
        "- Match the required output format exactly.\n"
        "- No input(). Use only standard library.\n"
        "- If the answer is a whole number, print it as an integer (no .0).\n\n"
        "Reply with ONLY the python code in a ```python block."
    )


def solve(task, env):
    dtype = _detect_type(task)
    hint = _get_hint(task, dtype)

    # Strategy 1: Code generation with type-specific hint
    prompt = _code_prompt(task, hint)
    code_reply = env.small(prompt, max_tokens=400)
    code = None
    try:
        code = extract(code_reply)
        compile(code, "x.py", "exec")
    except Exception:
        code = None

    if code:
        out = _try_exec(env, code)
        if out is not None:
            ans = out.strip()
            if _looks_like_answer(ans, task):
                ans = _format_numeric(ans)
                # Sanity checks per type
                if dtype == "reverse":
                    # Should be reverse of a word in the task
                    words = task.replace(":", " ").replace(",", " ").split()
                    found = False
                    for w in words:
                        if len(w) >= 4 and w.isalpha() and w[::-1] == ans:
                            found = True
                            break
                    if found:
                        return ans
                elif dtype == "legs":
                    try:
                        n = int(ans)
                        if 0 < n < 10000:
                            return ans
                    except ValueError:
                        pass
                elif dtype == "probability":
                    if "/" in ans:
                        return ans
                    try:
                        f = float(ans)
                        if 0 <= f <= 1:
                            return ans
                    except ValueError:
                        pass
                elif dtype == "arithmetic":
                    try:
                        f = float(ans)
                        if f >= 0:
                            return ans
                    except ValueError:
                        pass
                else:
                    return ans

    # Strategy 2: Direct answer
    direct_prompt = task + "\n\nReply with ONLY the final answer, nothing else."
    direct = env.small(direct_prompt)
    direct = _strip_prefixes(direct)
    if direct and len(direct) < 300 and _looks_like_answer(direct, task):
        return direct

    # Strategy 3: Reasoning then answer
    return env.small(task + "\n\nThink step by step, then reply with ONLY the final answer.")


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve() and improve() functions with their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze failures. Strategy: detect task type, provide targeted hint, "
          "generate code, run it, verify output sanity, fall back to direct answer. "
          "Respect limits: max 6 python runs, max 3 small calls per task.\n\n"
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
