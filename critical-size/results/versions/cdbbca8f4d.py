
"""Version 1: adds program synthesis, base conversion, and computational fallbacks."""

import re
import itertools

FENCE = "`" * 3

# --- cached code fragments for common computational tasks ---
_CODE_CACHE = {}

_BASE_CODE = '''
import sys
def convert(num_str, from_base, to_base):
    from_base = int(from_base); to_base = int(to_base)
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    n = 0
    s = num_str.lower().strip()
    for ch in s:
        n = n * from_base + digits.index(ch)
    if n == 0: return "0"
    out = []
    while n:
        out.append(digits[n % to_base])
        n //= to_base
    return "".join(reversed(out))

if __name__ == "__main__":
    print(convert(*sys.argv[1:4]))
'''

_BITCOUNT_CODE = '''
import sys
print(bin(int(sys.argv[1])).count("1"))
'''

_EXPR_CODE = '''
import sys, ast, operator
ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
       ast.Mod: operator.mod, ast.Pow: operator.pow, ast.LShift: operator.lshift,
       ast.RShift: operator.rshift, ast.BitOr: operator.or_, ast.BitAnd: operator.and_,
       ast.BitXor: operator.xor, ast.USub: operator.neg, ast.UAdd: operator.pos,
       ast.Invert: operator.invert}
def ev(node):
    if isinstance(node, ast.Expression): return ev(node.body)
    if isinstance(node, ast.Constant): return node.value
    if isinstance(node, ast.Num): return node.n
    if isinstance(node, ast.UnaryOp): return ops[type(node.op)](ev(node.operand))
    if isinstance(node, ast.BinOp): return ops[type(node.op)](ev(node.left), ev(node.right))
    raise ValueError("unsupported node")
print(ev(ast.parse(sys.stdin.read(), mode="eval")))
'''

_SWAP_CODE = '''
import sys
s = sys.argv[1]
n = len(s)
ones = s.count("1"); zeros = n - ones
res = []
for target in ("01", "10"):
    if (target * (n // 2 + 1))[:n].count("1") != ones:
        continue
    mism = sum(1 for i in range(n) if s[i] != target[i % 2])
    res.append(mism // 2)
print(min(res) if res else -1)
'''


def _get_code(kind, payload):
    key = (kind, payload)
    if key in _CODE_CACHE:
        return _CODE_CACHE[key]
    if kind == "base":
        src = _BASE_CODE
        args = [payload[0], str(payload[1]), str(payload[2])]
    elif kind == "bitcount":
        src = _BITCOUNT_CODE
        args = [payload]
    elif kind == "swap":
        src = _SWAP_CODE
        args = [payload]
    elif kind == "expr":
        src = _EXPR_CODE
        args = []
    else:
        raise ValueError(kind)
    r = env_python(src, args, payload if kind == "expr" else None)
    _CODE_CACHE[key] = r
    return r


def env_python(code, args=None, stdin=None):
    """Run code with args via a small wrapper."""
    if args is None: args = []
    import json
    wrapper = code + "\n# args\nimport sys\nsys.argv = ['x'] + " + repr(args) + "\n"
    # re-run main guarded block: strip the __main__ guard so it executes
    wrapper = wrapper.replace('if __name__ == "__main__":', 'if True:')
    return wrapper


def run(code, args=None, stdin=None):
    if args is None: args = []
    full = code + "\nimport sys\nsys.argv = ['x'] + " + repr(args) + "\n"
    full = full.replace('if __name__ == "__main__":', 'if True:')
    if stdin is not None:
        full = "import sys\nsys.stdin = sys.__stdin__\n" + full
        r = env.python(full, stdin=stdin)
    else:
        r = env.python(full)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if out:
        return out.splitlines()[-1].strip()
    return None


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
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


# --- pattern detectors ---

_BASE_RE = re.compile(
    r"convert the ([a-zA-Z]+) number ([0-9a-zA-Z]+) to base-(\d+)", re.I)
_BASE_RE2 = re.compile(
    r"convert ([0-9a-zA-Z]+) from base[- ]?(\d+) to base[- ]?(\d+)", re.I)
_BITCOUNT_RE = re.compile(
    r"how many 1 bits|number of 1 bits|count the (?:number of )?1 bits|popcount", re.I)
_SWAP_RE = re.compile(
    r"minimum number of character swaps to make it alternating", re.I)
_EXPR_HINT = re.compile(r"0x[0-9a-fA-F]+|\b\d+\s*[-+*/%&|^<>]\s*\d+")

_WORD_BASES = {
    "binary": 2, "bin": 2, "octal": 8, "oct": 8, "decimal": 10, "dec": 10,
    "hexadecimal": 16, "hex": 16, "base-2": 2, "base-8": 8, "base-10": 10,
    "base-16": 16,
}


def _try_base(task, env):
    m = _BASE_RE.search(task)
    if m:
        w, num, tb = m.group(1).lower(), m.group(2), int(m.group(3))
        fb = _WORD_BASES.get(w)
        if fb:
            return run(_BASE_CODE, [num, fb, tb])
    m = _BASE_RE2.search(task)
    if m:
        num, fb, tb = m.group(1), int(m.group(2)), int(m.group(3))
        return run(_BASE_CODE, [num, fb, tb])
    return None


def _try_bitcount(task, env):
    if not _BITCOUNT_RE.search(task):
        return None
    m = re.search(r"binary representation of the number (\d+)", task)
    if not m:
        m = re.search(r"of (?:the number )?(\d+)", task)
    if not m:
        m = re.search(r"\b(\d{3,})\b", task)
    if m:
        return run(_BITCOUNT_CODE, [m.group(1)])
    m = re.search(r"0b([01]+)", task)
    if m:
        return run(_BITCOUNT_CODE, [m.group(1)])
    return None


def _try_swap(task, env):
    if not _SWAP_RE.search(task):
        return None
    m = re.search(r"binary string alternating: ([01]+)", task)
    if not m:
        m = re.search(r"\b([01]{4,})\b", task)
    if m:
        return run(_SWAP_CODE, [m.group(1)])
    return None


def _try_expr(task, env):
    # Extract a single-line arithmetic expression with hex/int literals
    lines = [l.strip() for l in task.splitlines()]
    for l in lines:
        if not _EXPR_HINT.search(l):
            continue
        # must look like an expression, not a sentence
        if re.search(r"[A-Za-z]{3,}", l) and "0x" not in l:
            continue
        expr = l
        # strip trailing punctuation
        expr = expr.rstrip(".,;")
        # quick sanity: only allowed chars
        if not re.fullmatch(r"[0-9a-fA-FxX\s()+\-*/%&|^~<>]+", expr):
            continue
        if not re.search(r"[+\-*/%&|^<>]", expr):
            continue
        out = run(_EXPR_CODE, [], stdin=expr)
        if out is None:
            continue
        # format per instructions
        low = task.lower()
        if "hexadecimal value" in low or "hexidecimal" in low or "reply as a hex" in low:
            try:
                v = int(out, 0)
                if v < 0:
                    return "-0x" + format(-v, "x")
                return "0x" + format(v, "x")
            except ValueError:
                return out
        return out
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Programmatic solvers (deterministic, exact)
    for fn in (_try_base, _try_bitcount, _try_swap, _try_expr):
        try:
            ans = fn(task, env)
        except Exception:
            ans = None
        if ans:
            return str(ans).strip()

    # 2. Ask the small model to write a short program; run it.
    code = _ask_for_code(task, env)
    if code:
        out = run(code, [], stdin=_stdin_for(task))
        if out:
            return out

    # 3. Ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.")


def _stdin_for(task):
    # For expression tasks, give just the expression line.
    for l in task.splitlines():
        l = l.strip()
        if l and _EXPR_HINT.search(l) and not re.search(r"[A-Za-z]{3,}", l.replace("0x", "")):
            return l
    return task


def _ask_for_code(task, env):
    prompt = (
        "Write a short Python 3 program that prints the answer to this task. "
        "Read nothing from stdin unless needed. Print only the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the code in one ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    if not reply:
        return None
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        body = reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    else:
        body = reply
    body = body.strip()
    try:
        compile(body, "gen.py", "exec")
    except (SyntaxError, ValueError):
        return None
    return body


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
