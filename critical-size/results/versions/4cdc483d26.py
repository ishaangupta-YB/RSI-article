
"""Version 3: stronger extraction/validation, program-first with careful voting, robust fallbacks."""

FENCE = "`" * 3
env_global = None


def extract(source):
    """Find the complete file in a reply (must contain solve and improve)."""
    parts = source.split(FENCE + "python")[1:]
    if not parts:
        try:
            compile(source, "agent.py", "exec")
            if "def solve" in source and "def improve" in source:
                return source.strip()
        except (SyntaxError, ValueError):
            pass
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
    """Extract a Python code block (or the whole reply) from a small-model reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[6:]
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def run_program(code, stdin=""):
    """Run code with env.python; return stdout or None on failure."""
    try:
        r = env_global.python(code, stdin)
    except Exception:
        return None
    if r.get("stderr"):
        return None
    return r.get("stdout", "")


def clean_answer(text):
    """Normalize a candidate answer string. Reject obviously non-answer text."""
    if text is None:
        return None
    t = text.strip()
    if not t:
        return None
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if not lines:
        return None
    t = lines[-1]
    t = t.strip().strip("`").strip()
    # Strip LaTeX wrappers like \(\boxed{...}\) or \boxed{...}
    for marker in ("\\boxed{", "\\boxed {", "boxed{"):
        if marker in t:
            try:
                start = t.index(marker) + len(marker)
                depth = 1
                out = []
                for ch in t[start:]:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    out.append(ch)
                t = "".join(out).strip()
            except Exception:
                pass
    t = t.strip().strip("`").strip()
    # Reject prose-ish answers that clearly are not a final value
    if len(t) > 200:
        return None
    lowered = t.lower()
    bad_prefixes = ("therefore", "thus", "so the", "the answer", "the final", "answer:")
    if any(lowered.startswith(bp) for bp in bad_prefixes):
        return None
    if t.endswith(".") and " " in t:
        # sentence-like
        return None
    return t or None


def normalize_for_vote(ans):
    """Normalization used only for comparing answers (not for returning)."""
    if ans is None:
        return None
    s = ans.strip().replace(" ", "")
    try:
        if s.lower().startswith("0x") or s.lower().startswith("-0x"):
            return str(int(s, 16))
        f = float(s)
        if f == int(f) and abs(f) < 1e15:
            return str(int(f))
        return repr(f)
    except Exception:
        return s.lower()


def vote(answers):
    """Majority vote over normalized answers; return the original string of the winner."""
    norm_map = {}
    counts = {}
    for a in answers:
        n = normalize_for_vote(a)
        if n is None:
            continue
        counts[n] = counts.get(n, 0) + 1
        norm_map.setdefault(n, a)
    if not counts:
        return None
    best = max(counts, key=lambda k: counts[k])
    return norm_map[best]


def program_prompts(task):
    """Different framings for program generation."""
    return [
        (
            "Write a short Python 3 program (standard library only) that computes the answer to the task below and prints ONLY the final answer on a single line.\n"
            "The program reads no input; it must hardcode the task's data and use print() to output just the answer.\n"
            "Be careful: verify formulas, handle edge cases (parity, impossibility -> print -1, fractions reduced, lowercase hex/base digits), "
            "and do not print any explanation. Do NOT print sentences.\n"
            "Reply with only a ```python code block.\n\nTASK:\n" + task
        ),
        (
            "Write a self-contained Python 3 program that solves the task below and prints exactly the final answer (no extra text, no explanation, no units unless asked).\n"
            "Use the standard library only. Think about the exact specification: e.g. for base conversion use int(s, base) and a custom to_base(); "
            "for probability use fractions.Fraction; for dice sums enumerate outcomes; for alternating-string swaps check feasibility first.\n"
            "Reply with only a ```python code block.\n\nTASK:\n" + task
        ),
        (
            "Solve the task by writing Python code that computes the answer and prints it alone on the last line.\n"
            "No input. Print only the answer value. Reply with only a ```python code block.\n\nTASK:\n" + task
        ),
    ]


def direct_prompt(task):
    return (
        "Solve the task below carefully. Think step by step, then on the FINAL line output ONLY the answer value "
        "(a number, fraction, or short string as specified by the task). Do not include units or explanation on the final line.\n\nTASK:\n" + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_global
    env_global = env

    candidates = []
    used_calls = 0

    # Try up to 2 program generations.
    for prompt in program_prompts(task)[:2]:
        if used_calls >= 2:
            break
        used_calls += 1
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=350)
        except Exception:
            continue
        code = extract_code(reply)
        if not code:
            continue
        out = run_program(code)
        ans = clean_answer(out)
        if ans is not None:
            candidates.append(ans)

    # Majority vote if we have 2+ candidates.
    if len(candidates) >= 2:
        winner = vote(candidates)
        norms = [normalize_for_vote(c) for c in candidates]
        if len(set(n for n in norms if n)) == 1:
            return winner
        # Disagreement: use third call as tiebreaker (either program or direct).
        if used_calls < 3:
            used_calls += 1
            try:
                reply = env.small(direct_prompt(task), temperature=0.0, max_tokens=350)
                lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
                if lines:
                    direct = clean_answer(lines[-1])
                    if direct is not None:
                        candidates.append(direct)
                        return vote(candidates) or winner
            except Exception:
                pass
        return winner

    # Exactly one candidate: try to verify with a direct call.
    if len(candidates) == 1:
        if used_calls < 3:
            used_calls += 1
            try:
                reply = env.small(direct_prompt(task), temperature=0.0, max_tokens=350)
                lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
                if lines:
                    direct = clean_answer(lines[-1])
                    if direct is not None and normalize_for_vote(direct) == normalize_for_vote(candidates[0]):
                        return candidates[0]
            except Exception:
                pass
        return candidates[0]

    # No program candidate. Fall back to direct reasoning.
    if used_calls < 3:
        used_calls += 1
        try:
            reply = env.small(direct_prompt(task), temperature=0.0, max_tokens=350)
            lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
            if lines:
                a = clean_answer(lines[-1])
                if a:
                    return a
        except Exception:
            pass

    # Last resort: one more program attempt.
    if used_calls < 3:
        used_calls += 1
        try:
            reply = env.small(program_prompts(task)[2], temperature=0.0, max_tokens=350)
            code = extract_code(reply)
            if code:
                out = run_program(code)
                ans = clean_answer(out)
                if ans:
                    return ans
        except Exception:
            pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
