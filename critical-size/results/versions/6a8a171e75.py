
"""Version 2: adds deterministic self-computed handlers (Caesar brute-force, hex
arithmetic eval, list reversal), plus format-aware hints for the small model's
generated programs. Keeps program-writing as the main path and a direct fallback."""

FENCE = "`" * 3

import re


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


PROGRAM_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) with print().\n"
    "Rules:\n"
    "- Do the actual computation in code; never hardcode the answer without computing it.\n"
    "- Print the answer in EXACTLY the format the task requests (hex with 0x prefix if asked, "
    "comma-separated lists exactly as specified, uppercase/lowercase as shown, etc.).\n"
    "- If the task says 'hexidecimal' or 'hex value', print hex(result) like 0x1a2b; if the task says "
    "negative answers should be given as negative hex (e.g. -0x3), print '-0x%x' % abs(result) when negative.\n"
    "- For Caesar ciphers, try all 26 shifts and print the plaintext that looks most like English.\n"
    "- Print only the final answer string, with no extra text, no labels, no quotes.\n\n"
    "TASK:\n{task}\n\n"
    "{hint}\n"
    "Reply with only one {fence}python code block containing the program."
)

_CAESAR_WORDS = ["THE", "AND", "THAT", "WITH", "HAVE", "THIS", "FROM", "WHEN", "WERE",
                 "ING", "TION", "MENT", "ION", "ENT", "EST", "OF", "TO", "IN", "IS",
                 "IT", "ON", "AT", "AS", "BE", "WE", "OR", "ONE", "ALL", "ERA", "DATE"]


def _caesar(task, env):
    """Brute-force a Caesar cipher ourselves; return answer or None."""
    if "caesar" not in task.lower(): return None
    low = task.lower()
    idx = low.find("text:")
    if idx == -1: idx = low.find("cipher:")
    if idx == -1: idx = low.find("decrypt")
    chunk = task[idx:] if idx != -1 else task
    toks = re.findall(r"[A-Z]{2,}", chunk)
    stop = {"CAESAR", "CIPHER", "DECRYPT", "THE", "AND", "PROVIDE", "ONLY", "YOUR",
            "FINAL", "ANSWER", "TEXT", "THIS"}
    toks = [t for t in toks if t not in stop]
    if not toks: return None
    cipher = "".join(toks)
    best, best_score = None, -1
    for k in range(26):
        plain = "".join(chr((ord(c) - 65 - k) % 26 + 65) for c in cipher)
        score = sum(plain.count(w) for w in _CAESAR_WORDS)
        if score > best_score:
            best, best_score = plain, score
    return best


def _hex_math(task, env):
    """Evaluate a hex arithmetic expression found in the task; return formatted or None."""
    if not re.search(r"0x[0-9a-fA-F]+", task): return None
    low = task.lower()
    if not ("hex" in low or "0x" in low): return None
    # Extract a contiguous expression made of hex literals, operators, parens, spaces.
    matches = list(re.finditer(r"0x[0-9a-fA-F]+", task))
    if not matches: return None
    start, end = matches[0].start(), matches[-1].end()
    chars = []
    for c in task[start:end]:
        if c in "0123456789abcdefABCDEFxX+-*/() ":
            chars.append(c)
        else:
            chars.append(" ")  # neutralize stray characters
    expr = "".join(chars).strip()
    if not re.fullmatch(r"[0-9a-fA-FxX\+\-\*/\(\) ]+", expr): return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, int): return None
    if "hex" in low or "0x" in low:
        if val < 0:
            return "-0x%x" % (-val)
        return hex(val)
    return str(val)


def _reverse_list(task, env):
    """Reverse a listed list of words ourselves; return answer or None."""
    m = re.search(r"[Rr]everse this list of words:\s*(.+)", task)
    if not m: return None
    rest = m.group(1)
    words = [w.strip() for w in rest.split(",")]
    words = [w for w in words if w]
    if not words: return None
    return ", ".join(reversed(words))


def _hints(task):
    """Extra instructions for the program-writing prompt, based on the task."""
    low = task.lower()
    hints = []
    if "hex" in low or "0x" in low:
        hints.append("The final answer MUST be printed as a hexadecimal value with a 0x prefix "
                     "(e.g. 0x1ed90fb). If the value is negative and the task says to reply as a "
                     "negative value, print it like -0x3 (i.e. '-0x%x' % abs(v)).")
    if "caesar" in low:
        hints.append("This is a Caesar cipher: loop over all 26 possible shifts, score each "
                     "decryption by how English-like it is (common words/letters), and print the best plaintext.")
    if "reverse" in low and ("list of words" in low or "comma" in low):
        hints.append("Split the given list into words, reverse the order, and print them joined "
                     "in exactly the requested format (e.g. comma+space separated).")
    if "binary" in low:
        hints.append("Print the answer in binary using bin(v) if the task asks for a binary value.")
    if hints:
        return "FORMAT HINTS:\n- " + "\n- ".join(hints) + "\n"
    return ""


def _run_program(task, env):
    """Have the small model write a program, run it, return cleaned stdout or None."""
    reply = env.small(PROGRAM_PROMPT.format(task=task, hint=_hints(task), fence=FENCE))
    parts = reply.split(FENCE + "python")[1:]
    if not parts: return None
    code = parts[0].split(FENCE, 1)[0]
    try: compile(code, "task.py", "exec")
    except (SyntaxError, ValueError): return None
    out = env.python(code)
    text = (out.get("stdout") or "").strip()
    if not text and out.get("stderr"): return None
    return text or None


def _direct(task, env):
    """Ask the small model directly; return its last line or None."""
    try:
        reply = env.small(task + "\n\nReply with only the final answer, nothing else.").strip()
    except Exception:
        return None
    if not reply: return None
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    return lines[-1] if lines else reply


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Deterministic handlers for task types we can compute ourselves.
    for handler in (_hex_math, _caesar, _reverse_list):
        try:
            ans = handler(task, env)
        except Exception:
            ans = None
        if ans:
            return str(ans)
    # 2. Small model writes a program that computes the answer.
    for _ in range(2):
        try:
            text = _run_program(task, env)
        except Exception:
            text = None
        if text:
            return text
    # 3. Fallback: ask the small model directly.
    try:
        ans = _direct(task, env)
    except Exception:
        ans = None
    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Hints: the small model is weak at arithmetic/spelling but decent at writing short Python programs, "
        "so solve() should usually make it write a program and run it with env.python, returning the program's stdout. "
        "Keep a direct-answer fallback. Respect the limits: at most 3 small calls and 6 python runs per task. "
        "The current version also has deterministic handlers (Caesar brute force, hex arithmetic eval, list reversal) "
        "computed directly with env.python — keep and extend that idea for other detectable patterns, and make sure "
        "the answer format exactly matches what the task requests (prefixes, separators, case).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
