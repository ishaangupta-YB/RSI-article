
"""Version 2: a generalizing agent. Writes Python programs to solve tasks, checks them, and falls back to the small model with careful output cleaning."""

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
Use only the standard library. Read all of sys.stdin.read() and parse the task from it.
IMPORTANT:
- Do the actual computation in code, never in your head.
- If the task asks for a fraction, print it as a reduced fraction like "a/b".
- If the task asks to spell a word backward, reverse the word in code.
- If the task asks to count bits, use bin(n).count('1').
- If the task asks to decrypt a Caesar cipher, try all 26 shifts in code and pick the one that looks like English.
- If the task asks for dice probabilities, use itertools.product to enumerate all outcomes in code.
- Print ONLY the final answer, no explanation, no extra text, no trailing commentary.

TASK:
{task}

Reply with the complete program in one ```python code block."""


def clean_answer(text):
    """Strip common model chatter from an answer."""
    if not text:
        return ""
    t = text.strip()
    # take first non-empty line
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if not lines:
        return ""
    t = lines[0]
    # strip common prefixes
    for pref in ("Answer:", "answer:", "Final answer:", "The answer is", "The answer is:", "Result:"):
        if t.startswith(pref):
            t = t[len(pref):].strip()
    # strip surrounding quotes/backticks
    t = t.strip().strip("`").strip('"').strip("'").strip()
    return t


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
                return out.splitlines()[-1].strip() if "\n" in out else out
            if out and err:
                return out.splitlines()[-1].strip()
            if attempt == 0:
                fix_prompt = (
                    "Your Python program failed. Fix it so it prints only the final answer.\n\n"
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

    # Fallback: ask the small model directly, with a short clean instruction.
    try:
        ans = env.small(
            "TASK:\n" + task + "\n\nReply with ONLY the final answer. No explanation, no quotes, no extra text.",
            temperature=0.0, max_tokens=200,
        )
        return clean_answer(ans)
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
