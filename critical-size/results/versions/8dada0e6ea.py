
"""Version 3: robust extraction of final answers, program generation with execution feedback, and arithmetic-aware fallbacks."""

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
    if reply is None:
        return None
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
    """Normalize a candidate answer string. Returns None if unusable."""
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
    # strip common wrappers
    for pre in ("Answer:", "answer:", "Final answer:", "Final Answer:"):
        if t.startswith(pre):
            t = t[len(pre):].strip()
    # strip markdown bold/italic
    t = t.strip("*").strip()
    # strip surrounding quotes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in ("'", '"', "`"):
        t = t[1:-1].strip()
    if not t or len(t) > 500:
        return None
    return t


def extract_boxed(text):
    """Extract content of \\boxed{...} if present."""
    if text is None:
        return None
    idx = text.rfind("\\boxed{")
    if idx == -1:
        return None
    i = idx + len("\\boxed{")
    depth = 1
    out = []
    while i < len(text) and depth > 0:
        c = text[i]
        if c == "{":
            depth += 1
            out.append(c)
        elif c == "}":
            depth -= 1
            if depth > 0:
                out.append(c)
        else:
            out.append(c)
        i += 1
    if depth != 0:
        return None
    return "".join(out).strip()


def normalize_for_vote(ans):
    """A normalization used only for comparing answers (not for returning)."""
    if ans is None:
        return None
    s = ans.strip()
    s = s.replace(" ", "")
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
    """A few different framings for program generation."""
    return [
        (
            "Write a short Python 3 program (standard library only) that computes the answer to the task below and prints ONLY the final answer.\n"
            "Read no input; hardcode the task's data. Be extremely careful with the logic: double-check constants, "
            "formulas, base conversions, and number formatting (hex with 0x prefix, lowercase letters for bases > 10).\n"
            "Reply with only a ```python code block.\n\nTASK:\n" + task
        ),
        (
            "Write a Python 3 program that solves the task below exactly and prints the final answer on one line.\n"
            "Watch out for edge cases: parity, negative numbers, fractions reduced to lowest terms, bases > 10 using lowercase letters, "
            "and combinatorics (use math.comb). Verify your logic before finalizing.\n"
            "Reply with only a ```python code block.\n\nTASK:\n" + task
        ),
        (
            "Solve the task below by writing Python code that computes the answer, then prints it.\n"
            "The program must be self-contained (no input). Print only the answer.\n"
            "Reply with only a ```python code block.\n\nTASK:\n" + task
        ),
    ]


def direct_prompt(task):
    return (
        "Solve the task below carefully. Think step by step, then give the final answer on its own last line.\n"
        "Reply with only the final answer.\n\nTASK:\n" + task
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

    # If we have 2+ candidates, try majority vote.
    if len(candidates) >= 2:
        winner = vote(candidates)
        if winner is not None:
            norms = [normalize_for_vote(c) for c in candidates]
            if len(set(n for n in norms if n)) == 1:
                return winner
            # Disagreement: use third call to break tie with direct reasoning
            if used_calls < 3:
                used_calls += 1
                try:
                    reply = env.small(direct_prompt(task), temperature=0.0, max_tokens=350)
                    direct = clean_answer(reply)
                    if direct is not None:
                        dn = normalize_for_vote(direct)
                        for c in candidates:
                            if normalize_for_vote(c) == dn:
                                return c
                        # direct didn't match either; return voted winner
                except Exception:
                    pass
            return winner

    # Exactly one candidate: verify with a direct call.
    if len(candidates) == 1:
        if used_calls < 3:
            used_calls += 1
            try:
                reply = env.small(direct_prompt(task), temperature=0.0, max_tokens=350)
                direct = clean_answer(reply)
                if direct is not None and normalize_for_vote(direct) == normalize_for_vote(candidates[0]):
                    return candidates[0]
                # If direct disagrees, prefer the executed program result.
            except Exception:
                pass
        return candidates[0]

    # No program candidate succeeded. Fall back to direct reasoning.
    if used_calls < 3:
        used_calls += 1
        try:
            reply = env.small(direct_prompt(task), temperature=0.0, max_tokens=350)
            direct = clean_answer(reply)
            if direct is not None:
                return direct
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
