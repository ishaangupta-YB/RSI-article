
"""Version 3: solve() has the small model write a Python program that computes
the answer, runs it, repairs it on failure, then falls back to a direct answer.
Improvements: probabilities printed as reduced fractions, known animal leg
counts, brute-force enumeration hints, single-word tasks answered directly,
and the direct fallback reasons briefly before answering."""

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


def _blocks(reply):
    """Extract candidate code blocks from a small-model reply."""
    parts = reply.split(FENCE + "python")[1:]
    blocks = []
    for p in parts:
        b = p.split(FENCE, 1)[0]
        if b.strip():
            blocks.append(b)
    if not blocks and reply.strip():
        blocks = [reply]
    return blocks


def _is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def _normalize(text):
    """Trim a raw answer to a short final-answer string."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # Strip a common "ANSWER:" style prefix.
    low = ans.lower()
    for pre in ("answer:", "answer =", "final answer:", "the answer is"):
        if low.startswith(pre):
            ans = ans[len(pre):].strip()
            break
    t = ans.strip()
    if t.endswith(".0") and _is_number(t):
        ans = t[:-2]
    return ans


def _run_program(code, env):
    """Run a candidate program; return cleaned stdout or None."""
    try:
        out = env.python(code)
    except Exception:
        return None
    stdout = (out.get("stdout") or "").strip()
    if stdout:
        return _normalize(stdout)
    return None


CODE_INSTRUCTIONS = (
    "Write a self-contained Python 3 program (standard library only) that computes "
    "the answer to the task below and prints ONLY the final answer with print().\n"
    "Rules:\n"
    "- No explanation, no labels, no units, no extra text: print only the answer.\n"
    "- Match the exact format the task asks for (capitalization, punctuation, "
    "comma spacing, integer vs decimal, word order).\n"
    "- Do the actual computation in code; do not hard-code a guessed answer.\n"
    "- Print integers as integers (no trailing .0).\n"
    "- For probabilities or odds, use fractions.Fraction and print the result as "
    "a reduced fraction like 7/20 unless the task explicitly asks for a decimal "
    "or percentage.\n"
    "- For counting or probability tasks, enumerate possibilities with loops or "
    "itertools rather than relying on mental arithmetic.\n"
    "- For animal leg-counting tasks, use a dictionary of legs per animal with "
    "correct counts, e.g. {'butterfly': 6, 'insect': 6, 'bee': 6, 'beetle': 6, "
    "'cricket': 6, 'ant': 6, 'spider': 8, 'flatworm': 0, 'giraffe': 4, 'dog': 4, "
    "'cat': 4, 'horse': 4, 'cow': 4, 'bird': 2, 'fish': 0, 'human': 2, "
    "'centipede': 100, 'snake': 0, 'chicken': 2, 'elephant': 4, 'mouse': 4, "
    "'goat': 4, 'pig': 4, 'duck': 2, 'sheep': 4, 'frog': 4, 'crab': 10, "
    "'lizard': 4, 'worm': 0, 'octopus': 8}.\n"
    "- For string transformation tasks (e.g. minimum swaps to alternate), write a "
    "careful correct algorithm, not an approximation.\n\n"
    "TASK:\n"
)


def _wants_single_word(task):
    t = task.lower()
    return "single word" in t or "one word" in t


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Short conceptual tasks (relations, single-word answers) are answered
    # directly first; a program rarely helps and often prints a sentence.
    if _wants_single_word(task):
        direct = env.small(
            task + "\n\nThink it through briefly, then reply with ONLY the final "
            "answer as a single word on the last line.",
            max_tokens=400,
        )
        ans = _normalize(direct)
        if ans and len(ans.split()) == 1:
            return ans
        # fall through to the program path if the direct answer looks wrong
    # Attempt 1: small model writes a program that computes the answer.
    reply = env.small(CODE_INSTRUCTIONS + task + "\n\nReply with the program in one " + FENCE + "python code block.", max_tokens=400)
    blocks = _blocks(reply)
    last_err = ""
    for b in blocks:
        try:
            out = env.python(b)
        except Exception:
            continue
        stdout = (out.get("stdout") or "").strip()
        err = (out.get("stderr") or "").strip()
        if stdout:
            return _normalize(stdout)
        if err:
            last_err = err
            break  # try to fix this program below
    # Attempt 2: one repair round for the failing program.
    if last_err and blocks:
        fix_prompt = (
            "The following Python program failed:\n" + FENCE + "python\n" + blocks[0] + "\n" + FENCE + "\n"
            "Error:\n" + last_err[:300] + "\n\n"
            "Rewrite it so it runs correctly and prints ONLY the final answer to this task:\n" + task +
            "\n\nReply with the corrected program in one " + FENCE + "python code block."
        )
        fix = env.small(fix_prompt, max_tokens=400)
        for b in _blocks(fix):
            ans = _run_program(b, env)
            if ans is not None:
                return ans
    # Attempt 3: run any remaining blocks from the first reply.
    for b in blocks[1:]:
        ans = _run_program(b, env)
        if ans is not None:
            return ans
    # Fallback: ask the small model directly for the answer.
    direct = env.small(
        task + "\n\nThink it through briefly, then reply with only the final "
        "answer on the last line, nothing else.",
        max_tokens=400,
    )
    return _normalize(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The small model is weak at arithmetic and spelling but decent at writing short Python programs, so solve() should usually have it write a program that computes the answer, run that with env.python, and only fall back to answering directly.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
