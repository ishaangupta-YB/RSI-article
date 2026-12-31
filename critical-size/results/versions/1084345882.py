
"""Version 1: self-improving agent with a general solve() strategy."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


# ---------------------------------------------------------------- solve() ---

def _try_python(env, code, stdin=""):
    """Run code safely; return stdout stripped or None on failure."""
    try:
        res = env.python(code, stdin)
        if res.get("stderr"):
            return None
        out = (res.get("stdout") or "").strip()
        return out if out else None
    except Exception:
        return None


def _looks_numeric(s):
    if not s:
        return False
    t = s.strip().lstrip("-").lstrip("+")
    if t.startswith(("0x", "0X")):
        t = t[2:]
        return bool(t) and all(c in "0123456789abcdefABCDEF" for c in t)
    return t.isdigit()


def _classify(task):
    """Return a hint string about the task kind."""
    low = task.lower()
    if "binary representation" in low or "1 bits" in low or "bits are there" in low:
        return "popcount"
    if "base-" in low and ("convert" in low or "to base" in low):
        return "baseconv"
    if "odds" in low or "probability" in low or "chance" in low:
        return "dice"
    if "hex" in low or "0x" in task:
        return "hexmath"
    if any(w in low for w in ("gcd", "lcm", "prime", "factor", "fibonacci")):
        return "number"
    if any(w in low for w in ("sum", "product", "difference", "quotient")):
        return "arith"
    return "generic"


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    hint = _classify(task)

    # --- strategy 1: write a small Python program to compute the answer ----
    if hint != "generic":
        prog = _program_for(task, hint)
        if prog:
            out = _try_python(env, prog)
            if out is not None:
                return out

    # --- strategy 2: ask the small model, but validate numeric answers -----
    reply = env.small(task + "\n\nReply with only the final answer.")
    cand = _clean(reply)

    if _looks_numeric(cand):
        # Cross-check with a quick computation if the task seems computational.
        prog = _program_for(task, hint)
        if prog:
            out = _try_python(env, prog)
            if out is not None and _looks_numeric(out):
                # Trust the program over the weak model.
                return out
        return cand

    # Non-numeric: do one more targeted attempt.
    prog = _program_for(task, hint)
    if prog:
        out = _try_python(env, prog)
        if out is not None:
            return out
    return cand


def _clean(s):
    s = s.strip()
    for ch in ("`", '"', "'"):
        s = s.strip(ch)
    # take first line/word if the model rambled
    first = s.splitlines()[0].strip() if s else s
    return first or s


def _program_for(task, hint):
    """Best-effort generator of a Python program that solves the task."""
    low = task.lower()

    if hint == "popcount":
        import re
        m = re.search(r"(-?\d+)", task)
        if m:
            n = int(m.group(1))
            return "print(bin(%d).count('1'))" % n

    if hint == "baseconv":
        import re
        ms = re.findall(r"base-(\d+)", task)
        nums = re.findall(r"\b([0-9a-z]+)\b", task.lower())
        if len(ms) >= 2 and len(nums) >= 2:
            b1, b2 = int(ms[0]), int(ms[1])
            # find the source number: a token valid in base b1
            src = None
            for tok in nums:
                try:
                    int(tok, b1)
                    if any(c.isalpha() for c in tok) or len(tok) >= 1:
                        src = tok
                        # prefer the longest plausible token
                except ValueError:
                    continue
            if src is None:
                return None
            try:
                val = int(src, b1)
            except ValueError:
                return None
            if b2 == 10:
                return "print(%d)" % val
            digs = "0123456789abcdefghijklmnopqrstuvwxyz"
            return (
                "v=%d;b=%d\n"
                "r=''\n"
                "while True:\n"
                " r=digs[v%%b]+r; v//=b\n"
                " if v==0: break\n"
                "print(r)" % (val, b2)
            ).replace("digs", repr(digs))

    if hint == "hexmath":
        import re
        expr = re.search(r"\(\s*(0x[0-9a-fA-F]+\s*[\*\+\-/]\s*[^)]*)\)", task)
        if expr:
            e = expr.group(1)
            return "print(hex(%s))" % e
        # fall back: all hex literals multiplied
        hexes = re.findall(r"0x[0-9a-fA-F]+", task)
        if len(hexes) >= 2:
            return "print(hex(" + "*".join(hexes) + "))"

    if hint == "dice":
        return _dice_program(task)

    return None


def _dice_program(task):
    """Parse 'NdM' dice specs and compute P(sum >= target) as a reduced fraction."""
    import re
    specs = re.findall(r"(\d+)d(\d+)", task)
    if not specs:
        return None
    m = re.search(r"(\d+)\s*or\s*(higher|greater|above|more)", task.lower())
    if not m:
        m = re.search(r"rolling\s+(\d+)", task.lower())
    if not m:
        return None
    target = int(m.group(1))
    lines = [
        "from fractions import Fraction",
        "from itertools import product",
        "dice=[(%s,%s) for _ in range(1)]" % (
            "[" + ",".join(s[0] for s in specs) + "]",
            "[" + ",".join(s[1] for s in specs) + "]",
        ),
    ]
    # build explicit ranges
    ranges = "[" + ",".join("range(1,%s+1)" % s[1] for s in specs) + "]"
    counts = "[" + ",".join(s[0] for s in specs) + "]"
    prog = [
        "from fractions import Fraction",
        "import itertools",
        "counts=%s" % counts,
        "sides=%s" % ("[" + ",".join(s[1] for s in specs) + "]"),
        "total=0;good=0",
        "ranges=[range(1,s+1) for s in sides]",
        "for combo in itertools.product(*ranges):",
        " total+=1",
        " if sum(combo)>=%d: good+=1" % target,
        "f=Fraction(good,total)",
        "print('%d/%d'%(f.numerator,f.denominator) if f.denominator!=1 else str(f.numerator))",
    ]
    return "\n".join(prog)


# ---------------------------------------------------------------- improve ---

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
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
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
