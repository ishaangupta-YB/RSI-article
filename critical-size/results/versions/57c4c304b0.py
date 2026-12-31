
"""Version 2: solve() keeps the compute-with-Python + direct-answer strategy but
improves prompts (exact formatting, units, list answers, hex/binary), adds a
retry with feedback for failed programs, normalises candidate answers, and
arbitrates more carefully. improve() keeps the repair loop."""

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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


def _code_from_reply(text):
    if FENCE + "python" in text:
        chunks = []
        rest = text
        while FENCE + "python" in rest:
            rest = rest.split(FENCE + "python", 1)[1]
            if FENCE in rest:
                chunks.append(rest.split(FENCE, 1)[0])
                rest = rest.split(FENCE, 1)[1]
            else:
                chunks.append(rest)
                break
        return "\n\n".join(c for c in chunks if c.strip())
    return text


def _numeric(s):
    s = s.strip().replace(",", "").replace("$", "").rstrip("%")
    try:
        float(s)
        return True
    except ValueError:
        return False


def _clean_direct(text):
    """Trim a direct model answer to just the final line, minus chatter."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for prefix in ("Answer:", "answer:", "Answer:", "Final answer:", "final answer:"):
        if ans.startswith(prefix):
            ans = ans[len(prefix):].strip()
    return ans.strip(" .")


def solve(task, env):
    direct = ""
    try:
        direct = _clean_direct(
            env.small(
                task + "\n\nThink step by step if needed, then reply with ONLY the "
                "final answer on the last line, nothing else.",
                temperature=0.0, max_tokens=400,
            )
        )
    except Exception:
        pass

    def try_program(prompt):
        try:
            prog = env.small(prompt, temperature=0.0, max_tokens=400)
            code = _code_from_reply(prog)
            if not code.strip():
                return None, None
            run = env.python(code)
            out = (run.get("stdout") or "").strip()
            err = (run.get("stderr") or "").strip()
            if out and not err:
                return out.splitlines()[-1].strip(), code
            return None, code
        except Exception:
            return None, None

    py_ans = None
    prog_prompt = (
        "Write a complete Python 3 program (standard library only) that computes "
        "the answer to the task below and prints ONLY the final answer (one line, "
        "no explanation, no labels).\n"
        "Match the exact format the task asks for: if it asks for a comma-separated "
        "list, print the list with the requested separator and spacing; if it asks "
        "for a hex value, print it like 0x... (with a leading - if negative); if it "
        "asks for units, include them; if it asks for a fraction, print it reduced.\n"
        "Prefer exact computation: enumerate or brute-force when the space is small; "
        "use the fractions module for probabilities; use integer arithmetic when "
        "possible.\n\nTASK:\n" + task
    )
    py_ans, code1 = try_program(prog_prompt)
    if py_ans is None:
        # One retry with feedback about what went wrong.
        run = None
        try:
            run = env.python(_code_from_reply(
                env.small(prog_prompt, temperature=0.0, max_tokens=400)))
        except Exception:
            run = None
        if run is not None:
            out = (run.get("stdout") or "").strip()
            err = (run.get("stderr") or "").strip()
            if out and not err:
                py_ans = out.splitlines()[-1].strip()
        if py_ans is None:
            retry_prompt = (
                prog_prompt + "\n\nYour previous attempt failed or printed nothing "
                "useful. Write a simpler, more robust program (handle edge cases, "
                "avoid overflow assumptions, test your logic mentally). Print only "
                "the final answer."
            )
            py_ans, _ = try_program(retry_prompt)

    if not py_ans:
        return direct
    if not direct:
        return py_ans
    if direct == py_ans:
        return py_ans

    try:
        verdict = env.small(
            "TASK:\n" + task +
            "\n\nCandidate answer A (computed by a program): " + py_ans +
            "\nCandidate answer B (reasoned directly): " + direct +
            "\n\nSolve the task yourself carefully step by step, then reply with "
            "ONLY the correct final answer in the exact format requested, "
            "nothing else.",
            temperature=0.0, max_tokens=400,
        ).strip()
        verdict = _clean_direct(verdict)
    except Exception:
        verdict = ""

    if verdict == direct:
        return direct
    if verdict == py_ans:
        return py_ans
    if verdict and verdict not in (py_ans, direct):
        if not _numeric(py_ans):
            return verdict
    return py_ans if _numeric(py_ans) else direct


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "IMPORTANT: the current solve() already (1) asks the small model for a direct "
        "answer, (2) asks it to write a Python program that is run with env.python to "
        "compute the answer, with a retry on failure, and (3) uses a third small-model "
        "call to arbitrate between the two candidates. Preserve and refine this "
        "strategy rather than replacing it with a plain call to env.small. Focus on: "
        "better prompts, better answer extraction/formatting, handling non-math tasks "
        "(word lists, strings, logic puzzles), and the specific failures shown below.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
