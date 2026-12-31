
"""Version 2: a generalizing agent. Writes Python programs to solve tasks, checks them, and falls back to the small model."""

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
Use only the standard library. Read all of sys.stdin.read().

CRITICAL RULES:
- Parse the task text programmatically. Do NOT hardcode the answer.
- The task text will contain the actual numbers/words. Extract them with regex or string ops.
- Do the computation in code, never in your head.
- Print ONLY the final answer, no explanation, no labels like "Answer:".
- Match the requested output format exactly (e.g. "a, b, c" or a fraction "6311/19440" or a single word).

TASK:
{task}

Reply with the complete program in one ```python code block."""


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

    try:
        ans = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=200,
        )
        return ans.strip()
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
