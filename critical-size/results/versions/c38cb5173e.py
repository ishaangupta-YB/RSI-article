
"""Version 3: solve() writes and runs a Python program via env.small/env.python,
with a self-repair retry, then step-by-step reasoning, then a direct answer.
The program prompt now includes a leg-count table, exact-value/no-rounding
rules, fraction formatting hints and list-formatting hints, fixing the common
failure modes (wrong animal legs, rounded probabilities, unreversed lists,
decimals where reduced fractions were requested)."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
            p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Pull Python source out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    text = reply.strip()
    if text.startswith(("import ", "from ", "def ", "print")):
        return text
    lines = text.splitlines()
    code_lines = [l for l in lines if l.startswith((" ", "\t", "import ", "from ",
                                                    "def ", "print", "x", "n", "r"))]
    return "\n".join(code_lines) if code_lines else text


def _clean_answer(text):
    """Trim a raw answer down to the final value."""
    if text is None:
        return ""
    lines = [l.strip() for l in str(text).strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    low = ans.lower()
    for pref in ("answer:", "final answer:", "the answer is", "answer is",
                 "so the answer is", "result:", "output:"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
            break
    ans = ans.strip().strip("$").strip()
    ans = ans.replace("\\[", " ").replace("\\]", " ").replace("\\(", " ").replace("\\)", " ")
    ans = ans.strip().strip("$").strip()
    while ans.startswith(("*", "_")) and ans.endswith(("*", "_")) and len(ans) > 2:
        ans = ans[1:-1].strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    if ans.endswith(".") and ans.count(".") == 1:
        ans = ans[:-1]
    return ans.strip()


def _usable(out):
    """Is a program's stdout a plausible single-line answer?"""
    if not out:
        return False
    lines = [l for l in out.strip().splitlines() if l.strip()]
    if not lines or len(lines) > 3:
        return False
    last = lines[-1]
    if len(last) > 300:
        return False
    low = last.lower()
    if "traceback" in low or "error" in low:
        return False
    if low in ("none", "nan", "0", "0.0", "0.00") :
        return False
    return True


def _run_program(code, env):
    """Run code and return a cleaned answer, or None."""
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError):
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if err and not out:
        return None
    if _usable(out):
        return _clean_answer(out)
    return None


HINTS = (
    "Helpful facts and rules for the program:\n"
    "- If counting animal legs, use: cat/dog/lion/tiger/bear/horse/cow/sheep/pig/"
    "mouse/rabbit/fox/deer/elephant/goat = 4 legs each; bird/chicken/duck/human/"
    "monkey/ape = 2; fish/snake/worm/sea slug/jellyfish/snail/octopus/starfish = 0; "
    "insect/ant/bee/beetle/butterfly/fly/spider-monkey = 6; spider/scorpion = 8; "
    "lobster/crab/shrimp/crayfish = 10 (8 walking legs plus 2 claws).\n"
    "- Never round or approximate: print the exact value. For probabilities and "
    "other exact rational answers, use fractions.Fraction. If the task asks for a "
    "fraction (e.g. 'reduced fraction', 'a/b'), print str(Fraction(...)) which "
    "gives a reduced fraction like 625/912. If the task asks for a decimal, print "
    "the exact decimal (e.g. via Fraction and formatting, or float only when it is "
    "exact) with no rounding.\n"
    "- For counting/combinatorics, use itertools or math.comb rather than "
    "simulating, unless simulation with many trials is clearly required.\n"
    "- If the answer is a list of items, print the items joined with ', ' (comma "
    "followed by a space) unless the task specifies a different separator; apply "
    "any requested transformation (e.g. reversing) exactly.\n"
    "- Compute everything in the program; do not hard-code a guessed final number."
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    calls = 0
    prog_prompt = (
        "Write a short Python 3 program (standard library only, no input(), no "
        "arguments) that computes the answer to the task below. The program must "
        "print exactly one line: the final answer, formatted exactly as the task "
        "requests (same wording, order, separators, and capitalization). No "
        "explanation, no labels, no quotes around the answer, no code fences.\n\n"
        + HINTS + "\n\nTASK: " + task
    )
    code = None
    try:
        code = _extract_code(env.small(prog_prompt, max_tokens=400))
        calls += 1
    except Exception:
        pass

    if code is not None:
        ans = _run_program(code, env)
        if ans is not None:
            return ans
        # One repair attempt: show the error and ask for a fixed program.
        if calls < 3:
            try:
                result = env.python(code)
                err = ((result.get("stderr") or "the output was wrong or empty")
                       [:300])
            except Exception:
                err = "the program failed to run"
            fix_prompt = (
                "This Python program was meant to solve a task but is broken or "
                "prints the wrong thing.\n\nPROGRAM:\n" + code[:1200] +
                "\n\nPROBLEM: " + err + "\n\n" + HINTS +
                "\n\nRewrite the full corrected program. It must print exactly one "
                "line: the final answer in the exact format the task requests. "
                "Standard library only, no input(), no code fences.\n\n"
                "TASK: " + task
            )
            try:
                code2 = _extract_code(env.small(fix_prompt, max_tokens=400))
                calls += 1
                ans = _run_program(code2, env)
                if ans is not None:
                    return ans
            except Exception:
                pass

    # Reasoning fallback with an ANSWER: line.
    if calls < 3:
        try:
            reply = env.small(
                "Solve this task step by step. On the last line write "
                "\"ANSWER: <final answer>\" where <final answer> is only the final "
                "answer, in the exact format the task requests, with no extra "
                "words.\n\nTASK: " + task,
                max_tokens=400)
            calls += 1
            lines = [l.strip() for l in reply.splitlines() if l.strip()]
            for l in reversed(lines):
                if l.upper().startswith("ANSWER"):
                    cleaned = _clean_answer(l)
                    if cleaned:
                        return cleaned
            cleaned = _clean_answer(reply)
            if cleaned:
                return cleaned
        except Exception:
            pass

    # Last resort: direct answer.
    try:
        return env.small(
            "Reply with only the final answer to the task, in the exact format it "
            "requests, nothing else.\n\nTASK: " + task).strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) +
        "\nGOT: " + str(r["got"]) + ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Its whole program is one Python "
        "file with two functions: solve(task, env) and improve(source, report, env). "
        "Rewrite the file so that solve() gets more tasks right.\n\n"
        "Hard limits solve() must respect: at most 3 env.small calls per task "
        "(each under 400 tokens), at most 6 env.python runs per task, standard "
        "library only.\n\n"
        "What the small model is good/bad at: it is WEAK at mental arithmetic and "
        "spelling, and DECENT at writing short Python programs. So solve() should "
        "prefer making it write a program that computes the answer and running it "
        "with env.python, with a repair retry if the program fails, then fall back "
        "to step-by-step reasoning with an ANSWER: line, then a direct answer.\n\n"
        "Guidelines:\n"
        "- Answer extraction must be robust: strip prefixes like 'ANSWER:', quotes, "
        "markdown emphasis, and LaTeX wrappers; take the last meaningful line.\n"
        "- Answers are compared by exact match after trimming, so the final string "
        "must match the requested format (e.g. comma-separated lists, plain words, "
        "plain decimals).\n"
        "- Keep both functions and their signatures. Only the standard library.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code "
        "block, and nothing else."
    )
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
