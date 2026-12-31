
"""Version 2: solve() writes and runs Python programs with format-aware prompts,
plus a reasoning fallback for tasks code can't easily do."""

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


COMMON_RULES = (
    "Do all computation in code, never in your head. Use exact integer arithmetic "
    "(Python ints, //, %, int(s, base), bin(), hex(), oct()).\n"
    "CRITICAL - match the output format the task asks for EXACTLY:\n"
    "- If the task or its example numbers use 0x hex notation, print the result with hex(), "
    "e.g. 0x4f70 (lowercase, with the 0x prefix). For negative values print like -0x1f.\n"
    "- If the task asks to convert between bases, parse with int(digits, source_base) and emit "
    "digits with lowercase letters a-z for values above 9; print only the digit string, no prefix.\n"
    "- If the task asks to decode a cipher (Caesar/ROT/etc.), do it in code over the exact given "
    "text, preserving the original case and spacing (typically UPPERCASE if the input is uppercase).\n"
    "- If the task is a word/logic puzzle (family relations, anagrams, etc.), compute the answer in "
    "code where possible (e.g. build a family dict and derive the relation), otherwise reason it out.\n"
    "- Print ONLY the final answer on one line: no labels, no explanations, no 'Answer:' prefix.\n"
)


def _code_prompt(task, variant):
    head = (
        "Write a complete Python 3 program (standard library only) that computes the answer "
        "to the task below and prints ONLY the final answer (nothing else) on one line.\n"
    )
    if variant == 0:
        head += COMMON_RULES
    else:
        head += (
            "Re-read the task very carefully. Notice the exact format of the expected answer from "
            "the task's own wording and examples (hex with 0x prefix? plain digits? uppercase words? "
            "a single word?). Produce exactly that format.\n"
        )
    return head + "\nTASK:\n{task}\n\nReply with only one ```python code block containing the program.".replace("{task}", "{task}") + "\nTASK:\n{task}\n\nReply with only one ```python code block containing the program."


def _clean(out):
    out = (out or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _extract_code(reply):
    if "```" not in reply:
        return None
    body = reply.split("```")[1]
    if body.startswith("python"):
        body = body[6:]
    body = body.strip()
    try:
        compile(body, "prog.py", "exec")
    except (SyntaxError, ValueError):
        return None
    return body


def _try_code(task, env, variant):
    reply = env.small(_code_prompt(task, variant))
    if "```" not in reply:
        return None
    body = _extract_code(reply)
    if body is None:
        return None
    r = env.python(body)
    if r.get("stderr"):
        return None
    return _clean(r.get("stdout"))


def _direct(task, env):
    reply = env.small(
        task + "\n\nWork through this carefully step by step, then give the final answer on the "
        "last line, and the last line must contain ONLY the final answer in exactly the format the "
        "task requests (e.g. if it says 'in one word', reply with just that one word; if it shows "
        "hex like 0x4f, reply in that same format)."
    )
    return _clean(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for variant in (0, 1):
        ans = _try_code(task, env, variant)
        if ans:
            return ans
    return _direct(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "solve(task, env) may use env.small (weak LLM, max 3 calls, 400 tokens), env.python (run code, max 6 runs), "
        "and must return the exact final answer string. Prefer computing answers by running Python code rather than trusting the weak model's arithmetic. "
        "Pay special attention to matching the exact output format the task requests (hex with 0x prefix, base conversions with lowercase digits, "
        "cipher answers preserving case, one-word relationship answers).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
