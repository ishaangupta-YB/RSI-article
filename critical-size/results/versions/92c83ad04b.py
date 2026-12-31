
"""Version 2: solve() writes Python programs via the small model with better
prompts, retries with error feedback, robust answer extraction, and a
direct-answer fallback. improve() gives the big model richer context."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [FENCE.join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _last_line(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _clean(text):
    """Trim a model reply down to a bare final answer string."""
    text = text.strip()
    # Drop a code fence block if the model wrapped the answer in one.
    if FENCE in text:
        parts = text.split(FENCE)
        inner = [p for p in parts if p.strip() and not p.strip().startswith("python")]
        if inner:
            text = inner[0]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    bad_prefixes = ("the answer", "answer:", "final answer", "answer is", "so the", "therefore")
    for l in reversed(lines):
        low = l.lower()
        if len(l) <= 100 and not l.endswith(":") and not low.startswith(bad_prefixes):
            # Strip common lead-ins like "Answer: X"
            for p in ("answer:", "final answer:"):
                if low.startswith(p):
                    l = l[len(p):].strip()
            return l.strip(" .\"'")
    return lines[-1].strip(" .\"'")


_PROG_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints ONLY the final answer with print(). No input(), "
    "no arguments, no comments explaining, no example runs. The printed output must "
    "be exactly the answer in the exact format the task requests (watch for requested "
    "formats like hex with 0x prefix, fractions, comma-separated lists, single words).\n\n"
    "TASK: {task}\n\n"
    "Reply with only the program in one {f}python code block."
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    low = task.lower()
    # Very short plain-language tasks: answer directly, skip the program.
    direct_first = any(k in low for k in ("how is", "related to", "spell this word backward",
                                          "spell backwards", "reverse this list"))
    prompt = _PROG_PROMPT.format(task=task, f=FENCE)
    prev_err = ""
    for attempt in range(3):
        p = prompt
        if prev_err:
            p = prompt + "\n\nA previous attempt failed with stderr:\n" + prev_err[:300] + \
                "\nFix the program. Reply with only the corrected program in one " + FENCE + "python code block."
        reply = env.small(p, temperature=0.0 if attempt == 0 else 0.3, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        code = parts[0].split(FENCE, 1)[0] if parts else None
        if not code or not code.strip():
            continue
        try:
            result = env.python(code)
        except Exception as e:
            prev_err = str(e)[:300]
            continue
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            return _last_line(out).strip()
        prev_err = err[:300] or "program printed nothing"
    # Fallback: ask the small model directly.
    reply = env.small(
        task + "\n\nReply with ONLY the final answer in the exact format requested, nothing else.",
        max_tokens=400)
    return _clean(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:10]
    right = [r for r in report["results"] if r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + (r["got"] or ("ERROR: " + str(r.get("error")))) for r in wrong)
    okcases = "\n".join("TASK: " + r["task"][:120] for r in right)
    history = "\n".join("score " + str(h.get("score", "?")) + " accepted=" + str(h.get("accepted"))
                        for h in report.get("history", [])[-5:])
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just these cases.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (each max 400 "
        "tokens), at most 6 env.python runs per task.\n"
        "Ideas to consider: when to answer directly vs write a program; how to phrase the "
        "program-writing prompt so output format matches exactly (hex with 0x, fractions, "
        "comma-separated lists, one-word relations, Caesar shifts, base conversions, bit "
        "counting, probability as reduced fraction); how to retry on failure using stderr; "
        "how to extract the answer reliably from stdout or from a direct reply.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nSCORE HISTORY:\n" + history
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS THAT PASSED:\n" + okcases
        + "\n\nTASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
