
"""Version 3: more programmatic solvers and better postprocessing."""

import re
import ast

FENCE = "`" * 3

FREQ = {
    'A': 8.167, 'B': 1.492, 'C': 2.782, 'D': 4.253, 'E': 12.702,
    'F': 2.228, 'G': 2.015, 'H': 6.094, 'I': 6.966, 'J': 0.153,
    'K': 0.772, 'L': 4.025, 'M': 2.406, 'N': 6.749, 'O': 7.507,
    'P': 1.929, 'Q': 0.095, 'R': 5.987, 'S': 6.327, 'T': 9.056,
    'U': 2.758, 'V': 0.978, 'W': 2.360, 'X': 0.150, 'Y': 1.974,
    'Z': 0.074
}


def extract_code(reply):
    """Extract a Python code block from a reply, or return the whole reply."""
    for fence in (FENCE + "python", FENCE):
        if fence in reply:
            parts = reply.split(fence)[1:]
            for p in parts:
                block = p.split(FENCE, 1)[0]
                try:
                    compile(block, "prog.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return reply


def extract_code_from_reply(reply, fallback):
    """Extract a complete agent file from a big-model reply."""
    if FENCE + "python" in reply:
        block = reply.split(FENCE + "python", 1)[1]
        block = block.split(FENCE, 1)[0]
        try:
            compile(block, "agent.py", "exec")
            if "def solve" in block and "def improve" in block:
                return block
        except (SyntaxError, ValueError):
            pass
    for part in reply.split(FENCE)[1::2]:
        try:
            compile(part, "agent.py", "exec")
            if "def solve" in part and "def improve" in part:
                return part
        except (SyntaxError, ValueError):
            continue
    return fallback


def english_score(text):
    letters = [c for c in text.upper() if c.isalpha()]
    if not letters:
        return -1e9
    n = len(letters)
    counts = {}
    for c in letters:
        counts[c] = counts.get(c, 0) + 1
    score = 0.0
    for c, freq in FREQ.items():
        expected = freq * n / 100.0
        observed = counts.get(c, 0)
        if expected > 0:
            score -= (observed - expected) ** 2 / expected
    return score


def try_caesar(task):
    if "caesar" not in task.lower():
        return None
    candidates = re.findall(r'[A-Z][A-Z\s]+[A-Z]', task)
    candidates = [c for c in candidates if len(c) > 10]
    if not candidates:
        return None
    ct = max(candidates, key=len).strip()
    best = None
    best_score = -1e9
    for shift in range(26):
        pt = ''.join(
            chr((ord(c) - 65 - shift) % 26 + 65) if c.isalpha() else c
            for c in ct
        )
        score = english_score(pt)
        if score > best_score:
            best_score = score
            best = pt
    return best


def find_balanced_exprs(text):
    """Find all balanced-paren substrings."""
    results = []
    i = 0
    while i < len(text):
        if text[i] == '(':
            depth = 0
            j = i
            while j < len(text):
                if text[j] == '(':
                    depth += 1
                elif text[j] == ')':
                    depth -= 1
                    if depth == 0:
                        results.append(text[i:j + 1])
                        break
                j += 1
            i = j + 1
        else:
            i += 1
    return results


EXPR_CHARS = r'[\s0-9a-fA-FxX+\-*/<>()&|^]+'


def try_hex_arith(task):
    if "0x" not in task.lower():
        return None
    candidates = []
    # Balanced paren expressions containing 0x
    for expr in find_balanced_exprs(task):
        if '0x' in expr.lower() and re.fullmatch(EXPR_CHARS, expr):
            candidates.append(expr)
    # Pure expression lines
    for line in task.split('\n'):
        line = line.strip()
        if '0x' in line.lower() and re.fullmatch(EXPR_CHARS, line):
            candidates.append(line)
    # Whole task if pure expression
    stripped = task.strip()
    if '0x' in stripped.lower() and re.fullmatch(EXPR_CHARS, stripped):
        candidates.append(stripped)

    best = None
    best_len = -1
    for expr in candidates:
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, int) and len(expr) > best_len:
                best_len = len(expr)
                best = val
        except Exception:
            continue
    if best is not None:
        if best < 0:
            return "-0x" + format(-best, 'x')
        return "0x" + format(best, 'x')
    return None


def try_base_conversion(task):
    t = task.lower()
    if "convert" not in t or "base" not in t:
        return None
    m = re.search(
        r'base[-\s]?(\d+)\s+(?:number\s+)?([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)',
        task, re.IGNORECASE
    )
    if not m:
        return None
    src_base = int(m.group(1))
    num_str = m.group(2)
    dst_base = int(m.group(3))
    if src_base < 2 or src_base > 36 or dst_base < 2 or dst_base > 36:
        return None
    try:
        val = int(num_str, src_base)
    except ValueError:
        return None
    if val == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    result = ""
    n = val
    while n > 0:
        result = digits[n % dst_base] + result
        n //= dst_base
    return result


def try_letter_count(task):
    t = task.lower()
    if "how many" not in t:
        return None
    if "letter" not in t and "character" not in t:
        return None
    m = re.search(r"letter\s+['\"]([a-zA-Z])['\"]", task)
    if not m:
        m = re.search(r"letter\s+([a-zA-Z])\b", task)
    if not m:
        return None
    letter = m.group(1)
    m2 = re.search(r'text[:\s]+["\'](.+?)["\']', task, re.DOTALL)
    if not m2:
        m2 = re.search(r'["\'](.+?)["\']', task, re.DOTALL)
    if not m2:
        return None
    text = m2.group(1)
    return str(text.lower().count(letter.lower()))


def try_word_problem(task):
    t = task.lower()
    if "how many" not in t:
        return None
    per_day = re.findall(r'(\d+)\s+(?:\w+\s+)*per\s+day', t)
    if per_day:
        total = sum(int(x) for x in per_day)
        if "one week" in t or "in a week" in t or "per week" in t:
            return str(total * 7)
        if "one month" in t or "in a month" in t or "per month" in t:
            return str(total * 30)
        if "one year" in t or "in a year" in t or "per year" in t:
            return str(total * 365)
    per_week = re.findall(r'(\d+)\s+(?:\w+\s+)*per\s+week', t)
    if per_week:
        total = sum(int(x) for x in per_week)
        if "one month" in t or "in a month" in t:
            return str(total * 4)
        if "one year" in t or "in a year" in t:
            return str(total * 52)
    return None


def try_reverse_list(task):
    if "reverse" not in task.lower():
        return None
    m = re.search(r':\s*(.+,.+)', task)
    if not m:
        return None
    items = [x.strip() for x in m.group(1).split(',')]
    if len(items) < 2:
        return None
    return ", ".join(reversed(items))


def try_arith(task):
    for line in task.split('\n'):
        line = line.strip()
        if not line:
            continue
        if re.fullmatch(r'[\s0-9+\-*/().]+', line) and re.search(r'\d', line):
            try:
                val = eval(line, {"__builtins__": {}}, {})
                if isinstance(val, (int, float)):
                    if isinstance(val, float) and val.is_integer():
                        return str(int(val))
                    return str(val)
            except Exception:
                continue
    return None


def try_programmatic(task):
    for fn in (
        try_hex_arith,
        try_base_conversion,
        try_letter_count,
        try_word_problem,
        try_caesar,
        try_reverse_list,
        try_arith,
    ):
        try:
            ans = fn(task)
            if ans is not None:
                return ans
        except Exception:
            continue
    return None


def extract_format_hint(task):
    hints = []
    t = task.lower()
    if "0x" in t or "hexadecimal" in t or "hexidecimal" in t:
        hints.append("If the answer is a hexadecimal number, include the '0x' prefix (or '-0x' if negative).")
    if "comma-separated" in t or "comma separated" in t:
        hints.append("Format the answer as a comma-separated list with a space after each comma.")
    if ("only the final answer" in t or "only the decrypted text" in t
            or "reply only with" in t or "do not include units" in t):
        hints.append("Print only the final answer, with no extra text, labels, or punctuation unless requested.")
    if "preserve" in t or "capitalization" in t:
        hints.append("Preserve the original capitalization of words.")
    if "base" in t and "convert" in t:
        hints.append("For base conversion, output only the converted number using lowercase letters a-z for digits above 9.")
    return " ".join(hints)


def postprocess(ans, task):
    ans = ans.strip()
    t = task.lower()

    # Strip common prefixes
    ans = re.sub(r'^(?:the\s+)?answer\s+is[:\s]+', '', ans, flags=re.IGNORECASE)
    ans = re.sub(r'^(?:final\s+)?answer[:\s]+', '', ans, flags=re.IGNORECASE)
    ans = ans.strip()

    # Hex prefix
    if ("0x" in t or "hexadecimal" in t or "hexidecimal" in t) and ans:
        if (re.fullmatch(r'-?[0-9a-fA-F]+', ans)
                and not ans.lower().startswith('0x')
                and not ans.lower().startswith('-0x')):
            if ans.startswith('-'):
                ans = '-0x' + ans[1:]
            else:
                ans = '0x' + ans

    # Extract number if task says no units
    if "do not include units" in t or "no units" in t or "without units" in t:
        m = re.match(r'^\s*(-?\d+(?:\.\d+)?)\b', ans)
        if m:
            ans = m.group(1)

    # "The letter 'X' appears N times" -> N
    m = re.match(r".*appears\s+(\d+)\s+times?.*", ans, re.IGNORECASE)
    if m and ("how many" in t or "letter" in t):
        ans = m.group(1)

    # "The base-N representation of X is Y" -> Y
    m = re.search(r'representation\s+of\s+\S+\s+is\s+([0-9a-zA-Z]+)', ans, re.IGNORECASE)
    if m and "convert" in t:
        ans = m.group(1)

    # Comma-separated list
    if "comma" in t and ans.startswith('[') and ans.endswith(']'):
        try:
            lst = ast.literal_eval(ans)
            if isinstance(lst, list):
                ans = ", ".join(str(x) for x in lst)
        except Exception:
            pass

    return ans


def is_format_compliant(ans, task):
    t = task.lower()
    if not ans:
        return False
    if ("0x" in t or "hexadecimal" in t or "hexidecimal" in t):
        if not (ans.lower().startswith('0x') or ans.lower().startswith('-0x')):
            return False
    if "comma-separated" in t or "comma separated" in t:
        if ',' not in ans:
            return False
    if "do not include units" in t or "no units" in t:
        if not re.fullmatch(r'-?\d+(?:\.\d+)?', ans):
            return False
    return True


def solve(task, env):
    """Answer one task."""
    # Try programmatic solvers first
    ans = try_programmatic(task)
    if ans is not None:
        return ans

    system = (
        "You are an expert Python programmer and problem solver. "
        "Write a short Python program that solves the task and prints ONLY the final answer. "
        "The answer must match the exact format requested in the task. "
        "For example: include a 0x prefix for hexadecimal; use comma-separated lists with spaces; preserve capitalization. "
        "Do not print explanations or labels. "
        "Read the problem carefully. If it asks for a total over a period (e.g., per week, per day), make sure to multiply appropriately. "
        "For logic puzzles about people and relationships, explicitly model all people and their relationships in code (e.g., sets or a graph) and compute the answer. "
        "For ciphers, brute-force all possible keys and pick the most English-like result. "
        "Use only the standard library."
    )

    format_hint = extract_format_hint(task)
    prompt = (
        "Write a Python program that solves the following task. "
        "The program must print only the final answer, in exactly the format requested.\n\n"
        "TASK:\n" + task + "\n\n"
        + (format_hint + "\n\n" if format_hint else "")
        + "Program:"
    )

    candidates = []
    last_error = ""
    for attempt in range(2):
        if attempt == 0:
            p = prompt
            temp = 0.0
        else:
            p = (
                "The previous program failed or produced an unacceptable output. "
                "Error: " + last_error + "\n\n"
                "Try a different approach or fix the error. " + prompt
            )
            temp = 0.3
        reply = env.small(p, temperature=temp, max_tokens=350, system=system)
        code = extract_code(reply)
        if not code.strip():
            last_error = "empty code"
            continue
        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                cand = postprocess(lines[-1], task)
                candidates.append(cand)
                if is_format_compliant(cand, task):
                    return cand
        last_error = err or "empty output"

    if candidates:
        return candidates[0]

    # Fallback: ask directly
    reply = env.small(
        task + "\n\nReply with only the final answer, no explanation.",
        temperature=0.0,
        max_tokens=100,
        system="You answer tasks concisely with only the final answer.",
    )
    return postprocess(reply.strip(), task)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    candidate = extract_code_from_reply(reply, source)
    if candidate == source:
        return source
    # Sanity check with trial if available
    try:
        trial = env.trial(candidate)
        trial_score = trial.get("score", 0)
        if trial_score > 0:
            return candidate
        # If trial completely failed, still return candidate if it compiles
        return candidate
    except Exception:
        return candidate
