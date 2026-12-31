
"""Version 3. General method: ask the small model to write a Python program that
computes the answer, run it, and return the printed output. Verify the output
looks like a real answer (not a fragment). Fall back to asking the model for
the answer directly, and finally to simple heuristics based on the task text.
"""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        return None
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Extract the first python code block from a reply (not necessarily the whole file)."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body
    return reply


def clean_answer(ans):
    """Strip common prefixes and trailing punctuation from a model answer."""
    ans = (ans or "").strip()
    if not ans:
        return ""
    for pref in ("Answer:", "Final answer:", "The answer is", "The answer is:", "Answer is:",
                 "Output:", "Result:", "Solution:"):
        if ans.lower().startswith(pref.lower()):
            ans = ans[len(pref):].strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'`":
        ans = ans[1:-1].strip()
    return ans


def looks_like_answer(s):
    """Heuristic: reject fragments that are clearly not a final answer."""
    if not s:
        return False
    s = s.strip()
    if len(s) < 1:
        return False
    if s.endswith(("(", "\\", "=", "+", "-", "*", "/", ",")):
        return False
    if "\\(" in s and "\\)" not in s:
        return False
    if s.count("(") != s.count(")"):
        return False
    return True


def run_program(code, env):
    """Run generated code and return the last non-empty stdout line, or None."""
    if not code or "print" not in code:
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    if (res.get("stderr") or "").strip():
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def heuristic_answer(task):
    """Very small set of structural heuristics for common task shapes."""
    t = task.strip()
    low = t.lower()

    # Caesar cipher: try all 26 shifts and pick the one with most English words.
    if "caesar" in low and "decrypt" in low:
        import re
        candidates = re.findall(r"[A-Z][A-Z ,.'\-]{20,}", t)
        if candidates:
            ct = max(candidates, key=len).strip()
            common = {"the", "and", "of", "to", "in", "a", "is", "that", "it", "for",
                      "as", "with", "on", "by", "this", "be", "are", "or", "from"}
            best, best_score = None, -1
            for k in range(26):
                dec = []
                for ch in ct:
                    if "A" <= ch <= "Z":
                        dec.append(chr((ord(ch) - 65 - k) % 26 + 65))
                    else:
                        dec.append(ch)
                text = "".join(dec)
                words = re.findall(r"[A-Za-z]+", text.lower())
                score = sum(1 for w in words if w in common)
                if score > best_score:
                    best_score, best = score, text
            if best:
                return best
    return None


def normalize_numeric(ans):
    """If the answer is numeric, normalize it (strip trailing .0 for integers)."""
    if ans is None:
        return None
    s = ans.strip()
    try:
        f = float(s)
    except (ValueError, TypeError):
        return ans
    if f == int(f):
        return str(int(f))
    return s


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Step 0: cheap structural heuristics (no model call).
    h = heuristic_answer(task)
    if h:
        return h

    # Step 1: ask the small model to write a Python program that solves the task.
    prog_prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to the task below "
        "and prints ONLY the final answer (no extra text, no explanation).\n"
        "Be careful with edge cases and with the exact output format requested by the task.\n"
        "If the task asks for a relationship word (e.g. 'son', 'mother'), print just that word.\n"
        "If the task asks for a number, print just the number (no units, no trailing .0 for integers).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    code = ""
    try:
        reply = env.small(prog_prompt, temperature=0.0, max_tokens=400)
        code = extract_code(reply)
    except Exception:
        pass
    ans = run_program(code, env)
    if ans and looks_like_answer(ans):
        return normalize_numeric(ans)

    # Step 2: fall back to asking the model directly for the answer.
    direct_prompt = (
        "TASK:\n" + task + "\n\n"
        "Think step by step, then reply with ONLY the final answer, nothing else. "
        "Do not include explanations or LaTeX. If the answer is a single word or number, output just that.\n"
        "Final answer:"
    )
    try:
        ans2 = clean_answer(env.small(direct_prompt, temperature=0.0, max_tokens=200))
        if ans2 and looks_like_answer(ans2):
            last = ans2.splitlines()[-1].strip()
            if looks_like_answer(last):
                return normalize_numeric(last)
            return normalize_numeric(ans2)
    except Exception:
        pass

    # Step 3: if the program produced something (even if it looked odd), use it.
    if ans:
        return normalize_numeric(ans)
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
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
    reply = env.big(prompt)
    new_source = extract(reply)
    if new_source:
        return new_source
    return source
