
"""Version 2. Improved solve() with task-type detection, code execution, retries, and brute-force fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Extract python code from a small-model reply, tolerating markdown."""
    if not reply:
        return None
    r = reply.strip()
    if FENCE + "python" in r:
        try:
            return r.split(FENCE + "python", 1)[1].split(FENCE, 1)[0].strip()
        except Exception:
            pass
    if FENCE in r:
        try:
            return r.split(FENCE, 1)[1].split(FENCE, 1)[0].strip()
        except Exception:
            pass
    # Strip leading "python" label if present
    if r.lower().startswith("python"):
        r = r[6:].lstrip(":\n ")
    return r


def _run_code(code, env, stdin=""):
    """Run code, return stripped stdout or None on failure."""
    if not code or not code.strip():
        return None
    try:
        res = env.python(code, stdin=stdin)
    except Exception:
        return None
    if res.get("stderr"):
        return None
    out = (res.get("stdout") or "").strip()
    return out if out else None


def _looks_like_cipher(task):
    t = task.lower()
    return ("caesar" in t or "cipher" in t or "decrypt" in t or "encrypt" in t) and "shift" in t or "caesar" in t


def _solve_cipher(task, env):
    """Brute-force Caesar shifts in code and pick a sensible plaintext."""
    # Extract the ciphertext: quoted string or the token sequence after a colon
    prompt = (
        "Extract the ciphertext string from this task and write Python code that "
        "tries all 26 Caesar shifts and prints, for each shift, the decoded text "
        "on its own line, prefixed with the shift number. Then print nothing else.\n\n"
        "Task: " + task + "\n\n"
        "Output ONLY Python code. The code must define the ciphertext literally and loop shifts 0..25, "
        "printing f'{s}: {decoded}' for each. Use only standard library."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    out = _run_code(code, env)
    if not out:
        return None
    # The small model can't pick the right shift reliably; we pick the most English-like line.
    lines = [ln for ln in out.splitlines() if ":" in ln]
    if not lines:
        return None
    # Score by common English letter frequency / common words
    common = {"the", "and", "is", "to", "of", "in", "a", "that", "it", "for", "as", "with", "was", "on", "are"}
    best, best_score = None, -1e9
    for ln in lines:
        try:
            _, text = ln.split(":", 1)
        except ValueError:
            continue
        text = text.strip()
        if not text:
            continue
        low = text.lower()
        words = low.replace(",", " ").replace(".", " ").split()
        score = sum(1 for w in words if w in common) * 3
        # letter frequency bonus
        freq = "etaoinshrdlu"
        score += sum(freq.index(c) < 6 for c in low if c in freq)
        # penalize non-letters
        score -= sum(1 for c in text if not (c.isalpha() or c == " ")) * 2
        if score > best_score:
            best_score = score
            best = text
    return best


def _solve_via_code(task, env, extra_hint=""):
    """Ask small model for a Python script that prints the answer; run it."""
    prompt = (
        "Write a Python program that solves the task below and prints ONLY the final answer "
        "(no extra text, no explanation, no units unless the task asks for them). "
        "Use only the standard library. The program must compute the answer, not hardcode it. "
        "End with print(answer).\n\n"
        + extra_hint + "\n\n"
        "Task: " + task + "\n\n"
        "Output ONLY the Python code in a single code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    out = _run_code(code, env)
    if out is not None:
        return out
    return None


def _solve_direct(task, env):
    """Ask small model directly for the answer."""
    prompt = (
        "Solve the task carefully. Think step by step, then reply with ONLY the final answer "
        "on the last line, with no extra text.\n\nTask: " + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    if not reply:
        return None
    lines = [ln.strip() for ln in reply.strip().splitlines() if ln.strip()]
    if not lines:
        return None
    # Prefer a line that looks like a final answer
    for ln in reversed(lines):
        low = ln.lower()
        if low.startswith("answer:") or low.startswith("final answer:"):
            return ln.split(":", 1)[1].strip()
    return lines[-1].strip()


def solve(task, env):
    """
    Multi-strategy solver:
    1. Detect task type (cipher, word problem, algorithm) and use tailored code-generation.
    2. Run generated code; retry on failure with a fix prompt.
    3. Fall back to direct small-model answer.
    """
    task = task.strip()

    # Strategy A: cipher detection
    if _looks_like_cipher(task):
        ans = _solve_cipher(task, env)
        if ans:
            return ans

    # Strategy B: code generation (general)
    ans = _solve_via_code(task, env)
    if ans:
        return ans

    # Strategy C: retry code generation with a "fix" hint
    ans = _solve_via_code(
        task, env,
        extra_hint="Be careful with arithmetic and edge cases. Verify your logic before printing."
    )
    if ans:
        return ans

    # Strategy D: direct answer from small model
    ans = _solve_direct(task, env)
    if ans:
        return ans

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nGuidance: The small model is unreliable at arithmetic, spelling, and multi-step reasoning, "
          "but decent at writing short Python programs. So the general strategy should be: "
          "(1) detect task type (cipher/decrypt, word problem, algorithm, logic puzzle); "
          "(2) for ciphers, generate code that brute-forces all shifts and pick the most English-like plaintext; "
          "(3) otherwise, ask the small model to WRITE PYTHON CODE that computes the answer and prints it, "
          "extract the code, run it with env.python, and use its stdout; "
          "(4) retry with a fix hint if the code errors; "
          "(5) fall back to a direct small-model answer only if code approaches fail. "
          "Keep within the 3 small-model calls and 6 python runs per task budgets.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
