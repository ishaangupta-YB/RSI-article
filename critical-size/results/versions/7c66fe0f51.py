
"""Version 2: a generalizing agent. Writes Python programs to solve tasks, checks them, and falls back to the small model."""

import re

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


def extract_code(reply):
    """Pull a Python program out of a model reply. Prefer fenced blocks, else the whole reply."""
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
Use only the standard library. Do not use input() without a fallback; read all of sys.stdin.read().
Be careful with arithmetic: do the computation in code, never in your head.
Think carefully about the exact wording of the task: what is being asked, what format the answer should be in
(e.g. fraction, decimal, integer, text, base-N digits), and any special instructions like "provide only the X".
If the task asks to decrypt/encrypt text, implement the cipher in code (e.g. Caesar shifts, Vigenere, etc.).
If the task involves bases, implement base conversion in code.
If the task involves probability or combinatorics, use math.comb / fractions.Fraction in code.
Do NOT hardcode the answer; compute it from the task text.

TASK:
{task}

Reply with the complete program in one ```python code block."""


def _clean_answer(out, task):
    """Extract the final answer from program stdout."""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    # Prefer the last line, since programs often print reasoning then the answer.
    ans = lines[-1]
    # Strip common prefixes the model might add
    for prefix in ("Answer:", "Final answer:", "Result:", "Output:"):
        if ans.lower().startswith(prefix.lower()):
            ans = ans[len(prefix):].strip()
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = None
    try:
        reply = env.small(SOLVE_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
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
                return _clean_answer(out, task)
            if out and err:
                # printed something but also errored: still prefer the printed answer
                return _clean_answer(out, task)
            if attempt == 0:
                fix_prompt = (
                    "Your Python program failed. Fix it so it prints only the final answer.\n"
                    "Read the task carefully and make sure the program computes the answer from the task text.\n\n"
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

    # Fallback: ask the small model directly for the answer.
    try:
        ans = env.small(
            task + "\n\nThink step by step, then reply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=200,
        )
        # Take the last non-empty line as the answer
        lines = [l.strip() for l in ans.strip().splitlines() if l.strip()]
        return lines[-1] if lines else ans.strip()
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
