
"""Version 2: solve() by writing and running a Python program, plus direct
expression evaluation for arithmetic tasks, and better fallbacks."""

import ast
import re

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


CODE_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the answer "
    "to the task below and prints ONLY the final answer (nothing else) on one line.\n"
    "Do all computation in code, never in your head. Be careful with exact arithmetic.\n"
    "Useful tools:\n"
    "- Base conversion: int(s, base) parses; format(n, 'b'), format(n, 'x'), format(n, 'o'); "
    "for bases > 10 build digits with '0123456789abcdefghijklmnopqrstuvwxyz' and n % base, n //= base.\n"
    "- Exact probabilities: fractions.Fraction; enumerate dice with itertools.product; "
    "print a reduced fraction as f'{f.numerator}/{f.denominator}'.\n"
    "- If the task gives an arithmetic expression (possibly with hex numbers like 0x136f or "
    "shifts like << 3), just evaluate it with Python (it has the same semantics) and print the result.\n"
    "- Format the output EXACTLY as the task requests (hex with 0x prefix, plain decimal, "
    "fraction a/b, etc.). If the task says negative answers should be shown like -0x3, use hex(n) "
    "which prints -0x3f for negative n. If a request is impossible (e.g. counts don't allow it), "
    "print exactly what the task says (often -1).\n"
    "- Read the task twice: note the input format and the required output format.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)


RETRY_PROMPT = (
    "A previous attempt to answer the task below failed or produced nothing useful.\n"
    "Write a complete Python 3 program (standard library only) that computes the answer "
    "and prints ONLY the final answer on one line. Compute everything in code.\n"
    "Pay very close attention to the exact required output format and to edge cases "
    "(impossible cases, empty inputs, negative numbers, ties).\n"
    "Use fractions.Fraction for probabilities, itertools for enumeration, and int(s, base) / "
    "format(n, 'b' or 'x') for base conversions.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)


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


def _try_code(task, env, prompt):
    reply = env.small(prompt.format(task=task))
    body = _extract_code(reply)
    if body is None:
        return None
    r = env.python(body)
    if r.get("stderr"):
        return None
    out = _clean(r.get("stdout"))
    return out or None


# ---------------- direct expression evaluation ----------------

_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
                   ast.Mod, ast.Pow, ast.LShift, ast.RShift, ast.BitOr,
                   ast.BitAnd, ast.BitXor)


def _safe_eval(node):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, _ALLOWED_BINOPS):
        return _safe_eval(node.left), _safe_eval(node.right)  # placeholder
    return None


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval_node(node.operand)
        if v is None:
            return None
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and isinstance(node.op, _ALLOWED_BINOPS):
        l, r = _eval_node(node.left), _eval_node(node.right)
        if l is None or r is None:
            return None
        try:
            if isinstance(node.op, ast.Add):
                return l + r
            if isinstance(node.op, ast.Sub):
                return l - r
            if isinstance(node.op, ast.Mult):
                return l * r
            if isinstance(node.op, ast.Div):
                return l / r
            if isinstance(node.op, ast.FloorDiv):
                return l // r
            if isinstance(node.op, ast.Mod):
                return l % r
            if isinstance(node.op, ast.Pow):
                if abs(r) > 64:
                    return None
                return l ** r
            if isinstance(node.op, ast.LShift):
                if r > 256:
                    return None
                return l << r
            if isinstance(node.op, ast.RShift):
                return l >> r
            if isinstance(node.op, ast.BitOr):
                return l | r
            if isinstance(node.op, ast.BitAnd):
                return l & r
            if isinstance(node.op, ast.BitXor):
                return l ^ r
        except Exception:
            return None
    return None


_EXPR_RE = re.compile(r"[-+*/%()<>0-9a-fxA-FX^&|~ ]*[0-9a-fxA-FX][-+*/%()<>0-9a-fxA-FX^&|~ ]*")


def _try_eval_expr(task, env):
    """If the task contains a self-contained arithmetic expression, evaluate it."""
    low = task.lower()
    wants_hex = "hex" in low
    wants_bin = "binary" in low or "base-2" in low or "base 2" in low
    expr_chars = re.compile(r"[0-9a-fx+\-*/%()<>&|^~ ]+")
    best = None
    for m in expr_chars.finditer(task):
        cand = m.group().strip()
        if not re.search(r"[-+*/%<>]|<<|>>", cand.replace("<<", "<")):
            continue
        if len(cand) < 3:
            continue
        try:
            tree = ast.parse(cand, mode="eval")
        except SyntaxError:
            continue
        v = _eval_node(tree)
        if v is not None and isinstance(v, (int, float)):
            best = v
            break
    if best is None:
        return None
    if isinstance(best, float) and best.is_integer():
        best = int(best)
    if wants_hex:
        return hex(int(best))
    if wants_bin:
        return bin(int(best))
    return str(best)


def _direct(task, env):
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else. "
        "Compute carefully; if it needs arithmetic, reason step by step then give the final answer on the last line."
    )
    return _clean(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Fast path: pure arithmetic expression in the task.
    try:
        ans = _try_eval_expr(task, env)
        if ans:
            return ans
    except Exception:
        pass
    for prompt in (CODE_PROMPT, RETRY_PROMPT):
        for _ in range(2):
            ans = _try_code(task, env, prompt)
            if ans:
                return ans
    return _direct(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "solve(task, env) may use env.small (weak LLM, max 3 calls, 400 tokens), env.python "
        "(run code, max 6 runs), and must return the exact final answer string. Prefer computing "
        "answers by running Python code rather than trusting the weak model's arithmetic. Consider "
        "adding fast paths for common task types (base conversion, dice/probabilities as reduced "
        "fractions, hex/bit expressions) and better prompts/fallbacks.\n"
        "You may also change improve(), which writes the version after that. Keep both functions "
        "and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
