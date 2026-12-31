
"""Version 2. Multi-strategy solve(): script execution for computational tasks,
careful direct answering for word problems, with retries and self-checking."""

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


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0].strip()
    if "```" in reply:
        chunks = reply.split("```")
        for i in range(1, len(chunks), 2):
            c = chunks[i]
            if c.startswith("python"): c = c[len("python"):]
            c = c.strip()
            try:
                compile(c, "x", "exec")
                return c
            except SyntaxError:
                continue
    c = reply.strip()
    if c.startswith("print(") or "import" in c.split("\n")[0]:
        try:
            compile(c, "x", "exec")
            return c
        except SyntaxError:
            pass
    return None


def _try_script(task, env, hint=""):
    """Ask the small model for a script, run it, return stdout or None."""
    prompt = (
        f"Task: {task}\n{hint}\n"
        "Write a short Python program (standard library only) that computes the answer.\n"
        "The program must print exactly one thing: the final answer, formatted exactly as the task requires.\n"
        "Do all reasoning in code, not in your head. Reply with the code only."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    if code is None:
        return None
    result = env.python(code)
    out = (result.get("stdout") or "").strip()
    if out:
        return out.split("\n")[-1].strip()
    return None


def _direct(task, env, instruction):
    reply = env.small(task + "\n\n" + instruction, temperature=0.0, max_tokens=400).strip()
    return reply.split("\n")[-1].strip() if reply else ""


def solve(task, env):
    """
    Answer one task. Strategy:
    1. If the task looks computational (math, hex, bases, counting), generate and
       run a Python script -- this is reliable for arithmetic.
    2. Otherwise ask the small model directly with a strict "answer only" prompt.
    3. If the direct answer looks wrong or empty, fall back to a script.
    """
    low = task.lower()
    computational = any(k in low for k in [
        "hex", "0x", "binary string", "base-", "modulo", "calculate", "compute",
        "how many", "sum", "difference", "product", "swap", "minimum number",
        "maximum number", "probability", "percent", "integer", "decimal",
        "two's complement", "bitwise", "<<", ">>", "+ ", " - ", "*", "/",
        "digits", "prime", "factor", "convert", "evaluate",
    ])
    # Family/relationship and trick questions need reading comprehension, not code.
    relational = any(k in low for k in [
        "related", "relationship", "sister", "brother", "married", "child",
        "daughter", "son", "parent", "cousin", "how is", "who is",
    ])

    answer = None

    if computational and not relational:
        answer = _try_script(task, env)
        if answer:
            return answer

    # Direct answer with reasoning first, then a single final line.
    instruction = (
        "Think through it step by step briefly, then give the final answer on the last line "
        "in exactly the format the task asks for (e.g. one word, a number, a hex value). "
        "Read the question very carefully - note WHO is being asked about, and answer only what is asked."
    )
    answer = _direct(task, env, instruction)

    if not answer or (computational and not relational and len(answer) > 60):
        script_answer = _try_script(task, env)
        if script_answer:
            return script_answer

    return answer if answer else _direct(task, env, "Reply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nGuidance: keep the multi-strategy approach (script execution for computational "
        "tasks, careful direct answering for reading-comprehension and trick questions). "
        "Fix whatever caused the failures above: e.g. misread questions (who is being asked "
        "about), wrong output format, or scripts that compute the wrong thing. Make the "
        "classification between 'computational' and 'relational' tasks more robust, and "
        "consider a verification step where cheap.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
