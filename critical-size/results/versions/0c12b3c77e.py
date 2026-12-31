
"""Version 3: self-improving agent. solve() writes and runs code via the small model, with careful extraction and fallbacks."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]]
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a python program out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


def clean_code(code):
    """Remove lines that are clearly prose, keep code-like lines."""
    lines = code.splitlines()
    out = []
    started = False
    for ln in lines:
        s = ln.strip()
        if not started:
            if s == "" or s.startswith(("#", "def ", "import ", "from ", "print", "class ", "@")):
                started = True
                out.append(ln)
            elif s.startswith(("Here", "This", "The ", "We ", "```", "Sure", "Note")):
                continue
            else:
                started = True
                out.append(ln)
        else:
            out.append(ln)
    return "\n".join(out)


def _run(env, code, stdin=""):
    """Run code with env.python, return stdout or None."""
    try:
        r = env.python(code, stdin)
    except Exception:
        return None
    if not isinstance(r, dict):
        return None
    out = r.get("stdout", "")
    if out is None:
        return None
    return out


def _last_line(out):
    if out is None:
        return ""
    lines = [l for l in out.strip().splitlines() if l.strip()]
    return lines[-1].strip() if lines else ""


def _looks_bad(ans):
    """Heuristic: detect answers that look like prompts, questions, or empty."""
    if not ans:
        return True
    low = ans.lower()
    bad_starts = ("enter ", "input", "please ", "here is", "the answer is", "task:", "question:")
    if low.startswith(bad_starts):
        return True
    if ans.endswith("?"):
        return True
    return False


def solve(task, env):
    """Answer one task: ask the small model for a program, run it, fall back to direct answer."""
    program_prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must read no input and print exactly the final answer (a single line, no extra text). "
        "Use only the standard library. Do not use input(). "
        "Be careful with arithmetic, string manipulation, and formatting — compute the answer programmatically rather than hardcoding. "
        "Output ONLY the code, no explanation, no markdown fences.\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:"
    )
    reply = env.small(program_prompt, temperature=0.0, max_tokens=350)
    code = clean_code(extract_code(reply))
    out = _run(env, code)
    ans = _last_line(out)
    if ans and not _looks_bad(ans):
        return ans

    # Second attempt: ask again with explicit instruction about the format
    program_prompt2 = (
        "Write a Python 3 program that prints the exact final answer for this task. "
        "Print only the answer, no labels. Use print(...). No input().\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:"
    )
    reply2 = env.small(program_prompt2, temperature=0.0, max_tokens=350)
    code2 = clean_code(extract_code(reply2))
    out2 = _run(env, code2)
    ans2 = _last_line(out2)
    if ans2 and not _looks_bad(ans2):
        return ans2

    # Fallback: direct answer
    direct = env.small(
        task + "\n\nReply with ONLY the final answer, nothing else.",
        temperature=0.0,
        max_tokens=200,
    )
    ans3 = _last_line(direct)
    if ans3 and not _looks_bad(ans3):
        return ans3
    # Last resort: return whatever we have
    return ans3 or ans2 or ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey ideas: have solve() ask the small model to write a Python program that computes the answer "
        "(not hardcodes it), run it with env.python, and use the printed output as the answer. "
        "Clean stray prose from the model's code. Fall back to direct answering if execution fails. "
        "Keep within limits (<=3 small calls, <=6 python runs).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
