
"""Version 5: better verification, multiple strategies, improved hints."""

FENCE = "`" * 3


def extract(reply):
    """Find Python code in a reply."""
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
    for prefix in ("answer:", "final answer:", "the answer is", "answer is", 
                   "result:", "final:", "the result is", "result is"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):].strip()
    return s


def _looks_like_answer(ans, task):
    if not ans or not ans.strip():
        return False
    ans = ans.strip()
    if len(ans) > 600:
        return False
    # Don't return if it's just echoing the task
    if ans in task:
        return False
    return True


def _format_numeric(s):
    s = s.strip()
    try:
        f = float(s)
        if abs(f - round(f)) < 1e-9:
            return str(int(round(f)))
        # Format decimal nicely
        if f == int(f):
            return str(int(f))
    except ValueError:
        pass
    return s


def _detect_type(task):
    lower = task.lower()
    if "spell" in lower and "backward" in lower:
        return "reverse"
    if "caesar" in lower or ("decrypt" in lower and "cipher" in lower):
        return "caesar"
    if "legs" in lower and ("animal" in lower or "deer" in lower or "dog" in lower):
        return "legs"
    if "probability" in lower or "odds" in lower or "chance" in lower:
        return "probability"
    if "base" in lower and ("convert" in lower or "conversion" in lower):
        return "base"
    if "swap" in lower and "alternating" in lower:
        return "alternating"
    if "what is" in lower and ("to" in lower) and ("married" in lower or "child" in lower):
        return "relationship"
    if "cost" in lower or "spend" in lower or "buy" in lower or "total" in lower:
        return "arithmetic"
    if "how many" in lower or "count" in lower:
        return "count"
    return "general"


def _get_hint(task, dtype):
    if dtype == "reverse":
        return "HINT: Reverse the string character by character. Print ONLY the reversed word."
    if dtype == "caesar":
        return ("HINT: Try all 25 shifts (1-25). The correct shift produces readable English. "
                "Print ONLY the decrypted text in uppercase.")
    if dtype == "legs":
        return ("HINT: Common leg counts: dog=4, deer=4, cockroach=6, leech=0, "
                "bird=2, spider=8, horse=4, cow=4, cat=4, fly=6, ant=6. "
                "Multiply count by legs and sum. Print ONLY the total number.")
    if dtype == "probability":
        return ("HINT: Use math.comb for combinations. For n coin flips with k heads: "
                "math.comb(n,k) / 2**n. Print as decimal (e.g., 0.375) unless fraction requested.")
    if dtype == "base":
        return ("HINT: Convert from source base to decimal, then decimal to target base. "
                "For digits > 9 in target, use letters a-z. Print ONLY the converted number.")
    if dtype == "alternating":
        return ("HINT: Count 0s and 1s. If counts differ by more than 1, return -1. "
                "Otherwise try both patterns (starting with 0 or 1) and count mismatches. "
                "Print ONLY the minimum swaps or -1.")
    if dtype == "relationship":
        return ("HINT: Determine the family relationship. Print ONLY the single word "
                "describing the relationship (e.g., daughter, son, mother, father).")
    if dtype == "arithmetic":
        return ("HINT: Carefully compute. Multiply each item's cost by quantity, then sum. "
                "Print ONLY the final number.")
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


def _verify_code_sanity(code, dtype):
    """Check if code looks reasonable for the task type."""
    code_lower = code.lower()
    if "print(" not in code:
        return False
    # Should have some computation
    if dtype == "probability" and "comb" not in code_lower and "/" not in code:
        return False
    if dtype == "caesar" and "ord(" not in code_lower and "shift" not in code_lower:
        return False
    if dtype == "base" and ("//" not in code and "%" not in code):
        return False
    return True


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
    
    if code and _verify_code_sanity(code, dtype):
        out = _try_exec(env, code)
        if out is not None:
            ans = out.strip()
            if _looks_like_answer(ans, task):
                ans = _format_numeric(ans)
                # Type-specific verification
                if dtype == "reverse":
                    words = task.replace(":", " ").replace(",", " ").split()
                    for w in words:
                        if len(w) >= 4 and w.isalpha() and w[::-1] == ans:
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
                elif dtype == "base":
                    if ans and all(c.isalnum() for c in ans.lower()):
                        return ans
                elif dtype == "alternating":
                    if ans == "-1" or (ans.isdigit() and int(ans) >= 0):
                        return ans
                elif dtype == "relationship":
                    # Should be a single relationship word
                    words = ans.split()
                    if len(words) <= 3 and ans.isalpha():
                        return ans.lower()
                elif dtype == "arithmetic":
                    try:
                        f = float(ans)
                        if f >= 0:
                            return ans
                    except ValueError:
                        pass
                else:
                    return ans
    
    # Strategy 2: Direct answer with format hint
    format_hint = ""
    if dtype == "probability":
        format_hint = " (as decimal like 0.375 or fraction like 3/8)"
    elif dtype == "relationship":
        format_hint = " (single word only)"
    
    direct_prompt = task + "\n\nReply with ONLY the final answer" + format_hint + ", nothing else."
    direct = env.small(direct_prompt)
    direct = _strip_prefixes(direct)
    if direct and len(direct) < 300 and _looks_like_answer(direct, task):
        # For relationship, take just first word if multiple
        if dtype == "relationship":
            direct = direct.split()[0] if direct.split() else direct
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
