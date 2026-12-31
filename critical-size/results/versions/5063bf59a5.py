
"""Version 2: program-writing solve() with stronger prompting, retries, and self-improving improve()."""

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


PROGRAM_PROMPT = (
    "Write a complete Python 3 program (standard library only, no file/network access, "
    "no user input) that computes the answer to the task below and prints it.\n\n"
    "REQUIREMENTS:\n"
    "- The program must print EXACTLY the final answer on stdout: no labels, no words, "
    "no explanation, nothing but the answer itself.\n"
    "- Read the task very carefully: it states the required output format. Match it exactly.\n"
    "  * If it asks for a probability as a decimal, print a decimal (e.g. 0.375).\n"
    "  * If it asks for a probability as a reduced fraction, print it as p/q in lowest terms "
    "(use fractions.Fraction and print the fraction, e.g. 201/800; print just the integer if q==1).\n"
    "  * If it asks for a number in another base, use lowercase letters for digits above 9.\n"
    "  * If it asks for a count/number, print just that integer.\n"
    "- Compute the answer in code (enumerate, count, math.comb, brute force over all cases, etc.). "
    "Do not guess. Brute force is fine and safest: if the space is small, enumerate it exhaustively.\n"
    "- Double-check edge cases (impossible cases, off-by-one, empty inputs).\n\n"
    "TASK:\n"
)


def pull_code(reply):
    """Extract a python code block from a reply; fall back to the whole reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    return reply


def run_program(code, env):
    """Run the program; return the last non-empty stdout line, or None on failure."""
    try:
        out = env.python(code)
    except Exception:
        return None
    err = (out.get("stderr") or "").strip()
    text = (out.get("stdout") or "").strip()
    if err and not text:
        return None
    if not text:
        return None
    return text.splitlines()[-1].strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        PROGRAM_PROMPT + task
        + "\n\nReply with the program in one " + FENCE + "python code block and nothing else."
    )

    code = None
    for attempt, temp in enumerate((0.0, 0.3)):
        reply = env.small(prompt, temperature=temp, max_tokens=400)
        cand = pull_code(reply)
        try:
            compile(cand, "task.py", "exec")
            code = cand
            break
        except (SyntaxError, ValueError):
            continue

    if code is not None:
        ans = run_program(code, env)
        if ans is not None:
            return ans
        # One repair attempt: show the error/empty output to the small model.
        try:
            out = env.python(code)
            err = (out.get("stderr") or "no output was printed; make the program print the answer")[-300:]
        except Exception as e:
            err = str(e)[-300:]
        fix = env.small(
            "This Python program was meant to solve a task but failed.\n\nPROGRAM:\n"
            + code + "\n\nERROR/PROBLEM:\n" + err
            + "\n\nReply with the corrected complete program in one " + FENCE
            + "python code block and nothing else.",
            temperature=0.0, max_tokens=400,
        )
        code2 = pull_code(fix)
        try:
            compile(code2, "task.py", "exec")
            ans = run_program(code2, env)
            if ans is not None:
                return ans
        except (SyntaxError, ValueError):
            pass

    # Fallback: ask the small model directly for the final answer.
    direct = env.small(
        task + "\n\nReply with only the final answer, exactly in the format the task requests. "
        "No explanation, no extra words.",
        temperature=0.0, max_tokens=400,
    )
    text = direct.strip()
    if not text:
        return "0"
    # If the direct answer contains code fences or prose, take the last line.
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[-1] if lines else text


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    base_prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Current approach: solve() asks a small model to write a Python program per task, runs it with env.python, "
        "repairs it once on failure, and falls back to asking the small model directly. "
        "Stay within the tool limits: at most 3 env.small calls and 6 env.python calls per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
    )
    variant_b = (
        "\n\nFocus your rewrite on these ideas:\n"
        "- Make the program-writing prompt demand exhaustive brute-force computation and exact output formats.\n"
        "- Add a verification step: for tasks that look like math/probability, cross-check the program's answer "
        "against a direct small-model answer and pick the more plausible one if they disagree (you have 3 small calls).\n"
        "- Improve code-block extraction and error repair.\n"
    )
    prompt_a = base_prompt + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    best = None
    try:
        cand = extract(env.big(prompt_a))
        rep = env.trial(cand)
        best = (rep["score"], cand)
    except Exception:
        best = (report["score"], source)
    try:
        cand2 = extract(env.big(base_prompt + variant_b + "\n\nReply with the complete new file in one " + FENCE + "python code block."))
        rep2 = env.trial(cand2)
        if rep2["score"] > best[0]:
            best = (rep2["score"], cand2)
    except Exception:
        pass
    return best[1]
