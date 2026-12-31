
"""Version 1 - improved solve() with code-execution fallback and better prompting."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _clean(ans):
    """Trim and strip common wrappers from an answer."""
    if ans is None: return ""
    ans = ans.strip()
    for ch in ("`", '"', "'"):
        if len(ans) > 1 and ans.startswith(ch) and ans.endswith(ch):
            ans = ans[1:-1].strip()
    # Take last non-empty line if multi-line
    lines = [l.strip() for l in ans.splitlines() if l.strip()]
    if lines: ans = lines[-1]
    return ans.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask the model to think, and if it needs computation, emit python.
    prompt = (
        task.strip()
        + "\n\nThink step by step. If the task requires arithmetic, counting, probability, "
        + "or any computation, write a short Python program to compute the answer "
        + "(put it in a ```python block). Otherwise, reason it out. "
        + "End your reply with a line of the form:\nANSWER: <final answer>\n"
        + "The final answer should be as short and exact as possible."
    )
    reply = env.small(prompt, max_tokens=400)

    # If the model produced a python block, run it.
    if FENCE + "python" in reply or FENCE in reply:
        parts = reply.split(FENCE)
        # parts alternate: text, lang, code, text, lang, code, ...
        for i in range(1, len(parts), 2):
            if i + 1 >= len(parts): break
            code = parts[i + 1]
            # strip a trailing fence if present
            if code.endswith(FENCE): code = code[:-len(FENCE)]
            # remove a language tag line
            first_nl = code.find("\n")
            if first_nl != -1:
                tag = code[:first_nl].strip().lower()
                if tag in ("python", "py", ""):
                    code = code[first_nl + 1:]
            code = code.strip()
            if not code: continue
            try:
                res = env.python(code, stdin="")
                out = (res.get("stdout") or "").strip()
                if out:
                    # If the code printed an ANSWER: line, prefer it
                    for line in out.splitlines():
                        if line.strip().upper().startswith("ANSWER:"):
                            return _clean(line.split(":", 1)[1])
                    return _clean(out.splitlines()[-1])
            except Exception:
                continue

    # Otherwise, pull ANSWER: from the reply.
    ans = None
    for line in reversed(reply.splitlines()):
        s = line.strip()
        if s.upper().startswith("ANSWER:"):
            ans = s.split(":", 1)[1]
            break
    if ans is None:
        # Fallback: last non-empty line
        ans = reply
    return _clean(ans)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    history = report.get("history") or []
    hist_txt = "\n".join(
        "attempt " + str(i) + ": accepted=" + str(h.get("accepted")) + ", score=" + str(h.get("score"))
        for i, h in enumerate(history)
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nHISTORY:\n" + hist_txt
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze why each was wrong and design a better general strategy. "
        + "Consider: prompting the weak model to show its reasoning, using env.python to verify computations, "
        + "parsing answers more robustly, trying multiple strategies per task (within the 3-call / 6-run budget), "
        + "and handling special answer formats (fractions, single words, counts).\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
