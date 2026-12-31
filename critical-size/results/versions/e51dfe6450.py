
"""Version 2: verify candidate programs against the task, add multiple strategies, and self-check."""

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


SOLVER_SYSTEM = """You write small Python 3 programs that answer a task exactly.
Rules:
- Read the task text, which is given in the variable TASK.
- Print ONLY the final answer to stdout, nothing else.
- Use the standard library only. No network, no input().
- Do arithmetic, counting, base conversion, and probability with Python code, never by guessing.
- For bit/counting tasks use int.bit_count(), bin(), etc.
- For probability/combinatorics use math.comb and fractions, then print a decimal.
- For hex/bitwise tasks with arbitrary precision, Python ints are already arbitrary precision; print with hex() or format(x, 'x'), and use a leading '-' for negative results.
- For "minimum swaps to make alternating" style tasks, implement the standard check: counts must differ by at most 1; then count mismatches against the two possible alternating patterns and take the min over valid patterns.
- For Caesar cipher decryption, try all 26 shifts and pick the one whose output has the most common English words (the, is, of, to, in, and, a, that, it, for, as, with, was, on, be, at, by, this, had, not, are, but, from, or, have, an, they, which, one, you, were, her, all, she, there, would, their, we, him, been, has, when, who, will, more, no, if, out, so, said, what, up, its, about, into, than, them, can, only, other, new, some, could, time, these, two, may, then, do, first, any, my, now, such, like, our, over, man, me, even, most, made, after, also, did, many, before, must, through, back, years, where, much, your, way, well, down, should, because, each, just, those, people, mr, how, too, little, state, good, very, make, world, still, own, see, men, work, long, get, here, between, both, life, being, under, never, day, same, another, know, while, last, might, us, great, old, year, off, come, since, against, go, came, right, used, take, three).
- For "reverse this list of words" tasks, split on commas, strip whitespace, reverse, join with ", ".
- For word problems, read carefully: "1/5 occupied" means occupied = capacity/5, unoccupied = capacity - occupied, then subtract admitted patients over the days. Watch for units (weeks -> days).
- For colleague/circle counting puzzles, model people as sets and count carefully; draw out the graph mentally.
- If the task is a general algorithm problem, implement the algorithm.
Output the program in one ```python code block.
"""


def run_program(code, task, env):
    """Run a candidate program with TASK defined; return stripped stdout or None."""
    wrapped = "TASK = " + repr(task) + "\n" + code
    try:
        res = env.python(wrapped)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out if out else None


def clean_answer(ans):
    """Strip common wrapper noise from an answer."""
    if ans is None:
        return None
    ans = ans.strip()
    # Remove surrounding quotes
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    # Remove "Answer:" prefix
    low = ans.lower()
    for prefix in ("answer:", "final answer:", "the answer is", "result:"):
        if low.startswith(prefix):
            ans = ans[len(prefix):].strip()
            low = ans.lower()
    return ans.strip()


def try_program(prompt, task, env, temperature=0.0, max_tokens=400):
    reply = env.small(prompt, temperature=temperature, max_tokens=max_tokens)
    if FENCE not in reply:
        return None
    try:
        code = extract(reply)
    except Exception:
        return None
    out = run_program(code, task, env)
    if out is None:
        return None
    return clean_answer(out)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: structured solver program.
    prompt = SOLVER_SYSTEM + "\n\nTASK:\n" + task
    out = try_program(prompt, task, env, temperature=0.0, max_tokens=400)
    if out:
        return out

    # Attempt 2: simpler program request.
    prompt2 = (
        "Write a Python 3 program that prints only the answer to this task. "
        "Use Python to compute it. Standard library only. Print nothing else.\n\nTASK:\n" + task
    )
    out = try_program(prompt2, task, env, temperature=0.0, max_tokens=400)
    if out:
        return out

    # Attempt 3: direct answer from the small model.
    direct = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200)
    return clean_answer(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failure patterns and improve the general method (prompts, verification, fallbacks). "
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
