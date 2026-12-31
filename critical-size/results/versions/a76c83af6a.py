
"""Version 2: a generalizing agent. Writes Python programs to solve tasks, checks them, and falls back to the small model."""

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


def extract_code(reply):
    """Pull a Python program out of a model reply. Prefer fenced blocks, else the whole reply."""
    if not reply:
        return None
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            block = parts[i]
            if block.startswith("python"):
                block = block[len("python"):]
            block = block.strip("\n")
            try:
                compile(block, "<prog>", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "<prog>", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


SOLVE_PROMPT = """Write a short Python program that solves the task below.
The program must read the task text from stdin and print ONLY the final answer to stdout.
Use only the standard library. Read all of sys.stdin.read().

CRITICAL RULES:
- Do the computation in code, never in your head. Never hardcode the answer.
- Parse the task text programmatically (regex / split) so the program works for any similar task.
- If the task asks to reverse a list of words, split on commas, strip, reverse, join with ", ".
- If the task asks for a probability, use fractions.Fraction and enumerate all outcomes with itertools.product.
- If the task asks for a relationship, reason step by step about the family tree in code.
- If the task asks for a number, compute it exactly in code (use Fraction for division).
- Print ONLY the final answer, no extra text, no units unless asked.

TASK:
{task}

Reply with the complete program in one ```python code block."""


def _clean_answer(out):
    """Take the last non-empty line, strip common junk."""
    lines = [l.strip() for l in (out or "").splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # strip common prefixes the model might add
    for prefix in ("Answer:", "Final answer:", "Output:", "Result:"):
        if ans.lower().startswith(prefix.lower()):
            ans = ans[len(prefix):].strip()
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = None
    code_reply = None
    try:
        code_reply = env.small(SOLVE_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(code_reply)
    except Exception:
        code = None

    if code:
        for attempt in range(2):
            try:
                res = env.python(code, stdin=task)
            except Exception as e:
                res = {"stdout": "", "stderr": str(e)}
            out = (res.get("stdout") or "").strip()
            err = (res.get("stderr") or "").strip()
            if out and not err:
                return _clean_answer(out)
            if out and err:
                # printed something but errored: prefer printed answer if plausible
                cleaned = _clean_answer(out)
                if cleaned:
                    return cleaned
            if attempt == 0:
                fix_prompt = (
                    "Your Python program failed. Fix it so it prints only the final answer.\n"
                    "Remember: compute in code, never hardcode, parse the task text.\n\n"
                    "TASK:\n" + task + "\n\nPROGRAM:\n" + code +
                    "\n\nERROR:\n" + (err or "no output") +
                    "\n\nReply with the complete fixed program in one ```python code block."
                )
                try:
                    reply = env.small(fix_prompt, temperature=0.0, max_tokens=400)
                    new_code = extract_code(reply)
                    if new_code:
                        code = new_code
                        continue
                except Exception:
                    pass
            break

    # Fallback: ask the small model directly for the answer, with a careful prompt.
    try:
        ans = env.small(
            "Solve the task carefully. Think step by step, then give ONLY the final answer.\n\n"
            "TASK:\n" + task + "\n\nFinal answer:",
            temperature=0.0, max_tokens=200,
        )
        return _clean_answer(ans)
    except Exception:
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
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
