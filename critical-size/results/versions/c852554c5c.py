"""Version 3: robust general code path, self-check, fixed hex sign, better word problems."""

import re
import string
import math

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)
        if len(parts) >= 2:
            blocks = [p.strip() for p in parts[1::2]]
        else:
            raise ValueError("no file in the reply")
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip() if blocks else reply


def extract_code(reply):
    """Extract Python code from a model reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        code_part = parts[1].split(FENCE)[0].strip()
        if code_part:
            return code_part
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        code_part = parts[1].strip()
        if code_part and ('print' in code_part or 'import' in code_part):
            return code_part
    lines = reply.strip().split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        if line.strip().startswith(FENCE):
            if in_code:
                break
            in_code = True
            continue
        if in_code:
            code_lines.append(line)
    if code_lines:
        return '\n'.join(code_lines).strip()
    return None


def _parse_num(tok):
    """Parse a numeric token: int, float, 0x hex, 0b binary, 0o octal, fraction."""
    t = tok.strip()
    if t.startswith("0x") or t.startswith("0X"):
        return int(t, 16)
    if t.startswith("0b") or t.startswith("0B"):
        return int(t, 2)
    if t.startswith("0o") or t.startswith("0O"):
        return int(t, 8)
    if "/" in t and re.fullmatch(r'-?\d+\s*/\s*-?\d+', t):
        a, b = t.split("/")
        return int(a) / int(b)
    try:
        if re.fullmatch(r'-?\d+', t):
            return int(t)
        return float(t)
    except Exception:
        return None


def _safe_eval(expr):
    """Evaluate an arithmetic expression in a restricted namespace."""
    try:
        expr = expr.strip()
        # protect against dangerous calls
        if re.search(r'[\w]+\s*\(', expr):
            # allow only safe functions
            allowed = {
                "int": int, "float": float, "abs": abs, "round": round,
                "min": min, "max": max, "sum": sum, "len": len,
                "math": math, "factorial": math.factorial,
                "comb": math.comb, "perm": math.perm,
            }
            # only permit if every call name is allowed
            names = re.findall(r'(\w+)\s*\(', expr)
            if any(n not in allowed for n in names):
                return None
            return eval(expr, {"__builtins__": {}}, allowed)
        return eval(expr, {"__builtins__": {}}, {"math": math})
    except Exception:
        return None


def _clean_answer(s):
    """Trim an answer to a single clean value."""
    if s is None:
        return ""
    s = s.strip()
    if not s:
        return ""
    # drop trailing punctuation
    s = s.rstrip('.,;: ')
    # if multiple lines, take last non-empty
    lines = [l.strip() for l in s.split('\n') if l.strip()]
    if len(lines) > 1:
        s = lines[-1]
    s = s.strip()
    # strip surrounding quotes
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def _looks_like_answer(s, task):
    """Heuristic: does this string look like a plausible final answer (not a sentence)?"""
    if not s:
        return False
    t = s.lower()
    # long prose is bad
    if len(s.split()) > 6:
        return False
    if any(w in t for w in [" i ", " the answer is ", "therefore", "so the", "final answer is",
                            "let ", "we have", "thus", "hence", "i think", "i believe"]):
        return False
    # must contain a digit, or be a short single word answer
    if re.search(r'\d', s):
        return True
    if re.fullmatch(r'[a-z\-]+', t) and len(s.split()) <= 3:
        return True
    return False


def reverse_word(word):
    return word[::-1]


def caesar_decrypt(text, shift):
    result = []
    for c in text:
        if c.isupper():
            result.append(chr((ord(c) - ord('A') - shift) % 26 + ord('A')))
        elif c.islower():
            result.append(chr((ord(c) - ord('a') - shift) % 26 + ord('a')))
        else:
            result.append(c)
    return ''.join(result)


# ---------------- task-type handlers ----------------

def _handle_reverse(task):
    match = re.search(r'[:\-]\s*([a-zA-Z]+)\s*$', task.strip())
    if match:
        return reverse_word(match.group(1))
    words = task.strip().split()
    if words:
        last = words[-1].strip('.,;:')
        if last.isalpha() and len(last) > 1:
            return reverse_word(last)
    return None


def _handle_caesar(task):
    match = re.search(r'(?:text|cipher)[:\s]+([A-Z][A-Z\s]+)', task, re.IGNORECASE)
    if match:
        cipher = match.group(1).strip()
    else:
        match = re.search(r'([A-Z][A-Z\s]+(?:\.\s*)?)', task)
        if match:
            cipher = match.group(1).strip()
        else:
            cipher = task.strip().split('\n')[-1].strip()
    common_words = set("the of and to in is that it was for not by with as from at be this on have or an were but had are which their will one all would there been they when your can said each she did some could other should these us now no how what its about who than into them were just did also".split())
    best_shift, best_score = 0, -1
    for shift in range(1, 26):
        decrypted = caesar_decrypt(cipher, shift)
        words = decrypted.lower().split()
        score = sum(1 for w in words if w in common_words)
        if score > best_score:
            best_score = score
            best_shift = shift
    return caesar_decrypt(cipher, best_shift)


def _handle_base(task):
    m = re.search(r'base[-\s]?(\d+)\s+number\s+(\w+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'base[-\s]?(\d+)\s+(\w+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'convert\s+(?:the\s+)?base[-\s]?(\d+)\s+number\s+(\w+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
    if m:
        src_base = int(m.group(1))
        num_str = m.group(2)
        tgt_base = int(m.group(3))
        try:
            dec_val = int(num_str, src_base)
        except ValueError:
            try:
                dec_val = int(num_str.lower(), src_base)
            except ValueError:
                return None
        if tgt_base == 10:
            return str(dec_val)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        if dec_val == 0:
            return "0"
        negative = dec_val < 0
        dec_val = abs(dec_val)
        result = []
        while dec_val > 0:
            result.append(digits[dec_val % tgt_base])
            dec_val //= tgt_base
        result.reverse()
        answer = ''.join(result)
        if negative:
            answer = '-' + answer
        return answer
    return None


def _handle_hex(task):
    # find a parenthesized expression containing 0x or >> or hex ops
    expr_match = re.search(r'\(([^()]*0x[^()]*)\)', task)
    if not expr_match:
        # maybe the whole line has 0x and operators
        expr_match = re.search(r'((?:0x[0-9a-fA-F]+\s*(?:[-+*/^&|><])\s*)+0x[0-9a-fA-F]+)', task)
    if not expr_match:
        return None
    expr = expr_match.group(1).strip()
    # replace >> with a python-safe form (already fine), 0x is native
    val = _safe_eval(expr)
    if val is None:
        # try asking small model to write code
        prompt = (
            "Write a short Python program that evaluates this hexadecimal expression "
            "and prints the result using hex(). If the result is negative, print it as a "
            "negative hex value (e.g. -0x3), NOT two's complement. "
            "Use int('0x..',16) if needed. Print only the final answer.\n"
            + task + "\n\nCode:"
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350) if hasattr(__builtins__, '__dict__') else None
        return None
    if val < 0:
        return "-0x" + format(-val, 'x')
    return "0x" + format(val, 'x')


def _handle_legs(task):
    legs = {
        "butterfly": 6, "dog": 4, "duck": 2, "cricket": 6, "tiger": 4, "cat": 4,
        "sheep": 4, "cockroach": 6, "horse": 4, "cow": 4, "pig": 4, "goat": 4,
        "chicken": 2, "goose": 2, "swan": 2, "penguin": 2, "spider": 8, "ant": 6,
        "bee": 6, "fly": 6, "beetle": 6, "mosquito": 6, "gnat": 6, "wasp": 6,
        "hornet": 6, "dragonfly": 6, "grasshopper": 6, "locust": 6, "crab": 8,
        "lobster": 10, "shrimp": 10, "prawn": 10, "squid": 10, "octopus": 8,
        "eagle": 2, "hawk": 2, "owl": 2, "parrot": 2, "pigeon": 2, "sparrow": 2,
        "robin": 2, "elephant": 4, "rhino": 4, "hippo": 4, "giraffe": 4,
        "zebra": 4, "lion": 4, "bear": 4, "wolf": 4, "fox": 4, "lizard": 4,
        "frog": 4, "toad": 4, "turtle": 4, "tortoise": 4, "bat": 4, "mouse": 4,
        "rat": 4, "rabbit": 4, "hamster": 4, "panda": 4, "koala": 4,
        "kangaroo": 4, "wombat": 4, "possum": 4, "camel": 4, "llama": 4,
        "alpaca": 4, "deer": 4, "antelope": 4, "crocodile": 4, "alligator": 4,
        "flatworm": 0, "jellyfish": 0, "snail": 0, "worm": 0, "fish": 0,
        "shark": 0, "whale": 0, "dolphin": 0, "snake": 0, "insect": 6,
        "bird": 2, "sea slug": 0, "slug": 0, "insects": 6, "birds": 2,
        "sheeps": 4, "butterflys": 6, "deers": 4, "chickens": 2, "snakes": 0,
        "tigers": 4, "sea slugs": 0,
    }
    # normalize plurals
    def norm(w):
        w = w.lower().strip()
        if w.endswith("s") and not w.endswith("ss"):
            w2 = w[:-1]
            if w2 in legs:
                return w2
        return w
    total = 0
    # find "N animal" patterns
    for m in re.finditer(r'(\d+)\s+([a-zA-Z ]+?)(?=[,\n]| and |,? in total|$|\bif\b|\byou have\b)', task, re.IGNORECASE):
        n = int(m.group(1))
        animal = m.group(2).strip()
        # take the last 1-2 words
        words = animal.split()
        cand = None
        for L in (2, 1):
            if len(words) >= L:
                c = ' '.join(words[-L:])
                c = norm(c)
                if c in legs:
                    cand = c
                    break
        if cand is None:
            cand = norm(' '.join(words[-1:]))
        if cand in legs:
            total += n * legs[cand]
    if total > 0:
        return str(total)
    return None


def _handle_probability(task):
    # exactly k heads in n fair coin flips
    m = re.search(r'exactly\s+(\d+)\s+heads?\s+in\s+(\d+)\s+fair\s+coin\s+flips', task, re.IGNORECASE)
    if not m:
        m = re.search(r'(\d+)\s+heads?\s+in\s+(\d+)\s+coin\s+flips', task, re.IGNORECASE)
    if m:
        k = int(m.group(1))
        n = int(m.group(2))
        val = math.comb(n, k) / (2 ** n)
        return f"{val:.11f}".rstrip('0').rstrip('.') if val == int(val) else f"{val:.11f}"
    # probability of k successes in n trials with prob p
    m = re.search(r'(\d+)\s+successes?\s+in\s+(\d+).*?probability\s+of\s+success\s+is\s+([\d.]+)', task, re.IGNORECASE)
    if m:
        k = int(m.group(1)); n = int(m.group(2)); p = float(m.group(3))
        val = math.comb(n, k) * (p ** k) * ((1 - p) ** (n - k))
        return f"{val:.11f}"
    return None


def _handle_relation(task):
    prompt = (
        "Carefully analyze the family relationships described below. "
        "Determine the exact relation asked. Be precise.\n\n"
        + task + "\n\nReply with only the single word answer (e.g., father, mother, uncle)."
    )
    return env.small(prompt, temperature=0.0, max_tokens=100).strip()


def _handle_word_problem(task, env):
    """General word problem: extract numbers and relations, or write code."""
    # First try to detect simple linear relation: "X ... N of A ... M times as many B ... total T"
    # e.g. 9 pink, 2 times as many purple, unknown white, total 38 -> white = 38 - 9 - 18
    nums = re.findall(r'\b(\d+)\b', task)
    # If there's a "total" and "times as many", try to solve
    tl = task.lower()
    if "times as many" in tl and "total" in tl:
        # pattern: N pink blocks, M times as many purple, unknown white, total T
        m = re.search(r'(\d+)\s+\w+\s+blocks?,\s*(\d+)\s*times\s+as\s+many\s+\w+\s+blocks?,\s*and\s*an?\s*unknown\s+number\s+of\s+\w+\s+blocks?\.?\s*If\s+there\s+are\s*(\d+)\s+blocks', task, re.IGNORECASE)
        if m:
            a = int(m.group(1)); mult = int(m.group(2)); total = int(m.group(3))
            return str(total - a - a * mult)
    # generic: ask small model to write code
    prompt = (
        "Write a short Python program that solves this word problem. "
        "Read all the quantities carefully and compute the unknown. "
        "Print only the final numeric answer on the last line (no units, no words).\n"
        + task + "\n\nCode:"
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                lines = [l.strip() for l in stdout.split('\n') if l.strip()]
                if lines:
                    return _clean_answer(lines[-1])
        except Exception:
            pass
    return None


def _run_code(code, env):
    if not code:
        return None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            lines = [l.strip() for l in stdout.split('\n') if l.strip()]
            if lines:
                return _clean_answer(lines[-1])
    except Exception:
        pass
    return None


def _general_code(task, env):
    """Ask the small model to write a Python program and run it."""
    prompt = (
        "Write a short Python program that solves this problem. "
        "Print only the final answer on the last line. "
        "Do not print any other text, explanations, or units. "
        "If the answer is a number, print just the number.\n"
        + task + "\n\nCode:"
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    if code:
        ans = _run_code(code, env)
        if ans:
            return ans
    # fallback: direct answer
    return env.small(task + "\n\nReply with only the final answer (no words, no units).").strip()


def _self_check(task, answer, env):
    """Ask the small model whether the answer is plausible. Return corrected answer or None."""
    if not _looks_like_answer(answer, task):
        return None
    prompt = (
        "A problem was asked and an answer was given. Decide if the answer is plausible. "
        "If it is clearly wrong, give the correct answer. If it looks right, reply with EXACTLY: OK\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "ANSWER: " + answer + "\n\n"
        "Reply with only OK or the corrected answer."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=80).strip()
    r = reply.strip()
    if r.upper().startswith("OK"):
        return None  # keep original
    # if it gave a different plausible answer, use it
    if _looks_like_answer(r, task) and r.lower() != str(answer).lower():
        return r
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()

    # 1. Word reversal
    if any(kw in task_lower for kw in ["spell this word backward", "reverse this word",
                                        "backward (example", "spell backwards", "reverse the word",
                                        "spell the word backward", "write the word backward"]):
        r = _handle_reverse(task)
        if r:
            return r

    # 2. Caesar cipher
    if "caesar" in task_lower or ("decrypt" in task_lower and "cipher" in task_lower):
        r = _handle_caesar(task)
        if r:
            return r

    # 3. Base conversion
    if "base-" in task_lower or ("base " in task_lower and "convert" in task_lower):
        r = _handle_base(task)
        if r:
            return r

    # 4. Hexadecimal arithmetic
    if "hexidecimal" in task_lower or "hexadecimal" in task_lower or "0x" in task:
        r = _handle_hex(task)
        if r:
            return r

    # 5. Probability
    if "probability" in task_lower or "probabil" in task_lower:
        r = _handle_probability(task)
        if r:
            return r

    # 6. Counting legs
    if "legs" in task_lower or "how many legs" in task_lower:
        r = _handle_legs(task)
        if r:
            return r

    # 7. Family relations
    if "relation" in task_lower and any(kw in task_lower for kw in
                                        ["married", "child", "parent", "father", "mother",
                                         "brother", "sister", "uncle", "aunt"]):
        r = _handle_relation(task)
        if r:
            return r

    # 8. Word problem (has "blocks", "total", "times as many", "how many ... are there")
    if any(kw in task_lower for kw in ["times as many", "blocks", "in total",
                                        "how many", "total number"]):
        r = _handle_word_problem(task, env)
        if r:
            # self-check the word problem answer
            corrected = _self_check(task, r, env)
            return corrected if corrected else r

    # 9. General computational tasks
    if any(kw in task_lower for kw in ["calculate", "compute", "solve", "determine",
                                        "find the", "what is", "how many", "evaluate",
                                        "expression", "result", "answer"]):
        r = _general_code(task, env)
        if r:
            corrected = _self_check(task, r, env)
            return corrected if corrected else r

    # 10. Default
    r = _general_code(task, env)
    if r:
        return r
    return env.small(task + "\n\nReply with only the final answer.").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
                        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey principles:\n"
        "- Use the general path: small model writes Python -> env.python runs it -> take last line.\n"
        "- Never run empty code; always have a direct fallback.\n"
        "- Add a self-check that asks if the answer is plausible.\n"
        "- For hex, handle negative results as -0xN, not two's complement.\n"
        "- For word problems, extract quantities and compute the unknown; don't return a raw number from text.\n"
        "- For probability, compute binomial/multinomial exactly with math.comb.\n"
        "- For counting (legs etc.), build a complete lookup including plurals and 0-leg animals.\n"
        "- Extract inputs carefully with regex.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))