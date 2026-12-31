
"""Version 3. Improved handlers, better base conversion, better list handling, stronger general fallback."""

import re
import math
import json

FENCE = "`" * 3


def extract(reply):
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


def _try_python(env, code, stdin=""):
    try:
        res = env.python(code, stdin)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        if out == "" and err:
            return None
        return out
    except Exception:
        return None


def _last_line(out):
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


# ---------------------- targeted handlers ----------------------

def _caesar(text, shift):
    res = []
    for ch in text:
        if ch.isalpha():
            base = ord('A') if ch.isupper() else ord('a')
            res.append(chr((ord(ch) - base - shift) % 26 + base))
        else:
            res.append(ch)
    return ''.join(res)


def _handle_caesar(task):
    if not re.search(r"caesar|cipher|decode|encrypt", task, re.I):
        return None
    q = re.search(r"[:\"]\s*([A-Za-z][A-Za-z\s]+?)[\".]?\s*(?:Provide|Answer|$)", task, re.I)
    if not q:
        q = re.search(r"([A-Z][A-Z\s]{5,})", task)
    if not q:
        return None
    cipher = q.group(1).strip()
    words = set("the a an and of to in is are was were he she they".split())
    best, best_score = "", -1
    for s in range(26):
        dec = _caesar(cipher, s)
        score = sum(1 for w in re.findall(r"[A-Za-z']+", dec.lower()) if w in words)
        if score > best_score:
            best_score, best = score, dec
    return best


def _handle_reverse_word(task):
    # Single word reversal
    if re.search(r"backward|reverse|spel.*back", task, re.I):
        m3 = re.search(r"word[:\s]+([a-zA-Z]+)", task, re.I)
        if m3:
            return m3.group(1)[::-1]
        m2 = re.search(r"[:\s]([a-zA-Z]+)\s*$", task.strip())
        if m2:
            return m2.group(1)[::-1]
    return None


def _handle_reverse_list(task):
    # List reversal: "Reverse this list of words: a, b, c"
    m = re.search(r"[Rr]everse\s+this\s+list.*?:\s*(.+?)(?:\n|$)", task)
    if not m:
        m = re.search(r"[Rr]everse\s+(?:the\s+)?(?:following\s+)?list.*?:\s*(.+?)(?:\n|$)", task)
    if m:
        items = [x.strip() for x in m.group(1).split(",")]
        items = [x for x in items if x]
        return ", ".join(reversed(items))
    return None


def _handle_bitcount(task):
    m = re.search(r"how many 1 bits.*?(\d+)", task, re.I)
    if m:
        n = int(m.group(1))
        return str(bin(n).count('1'))
    return None


def _handle_hex_shift(task):
    if "<<" in task or ">>" in task:
        expr = re.search(r"\(\s*(0x[0-9a-fA-F]+\s*(?:<<|>>)\s*\d+(?:\s*(?:<<|>>)\s*\d+)*)\s*\)", task)
        if expr:
            try:
                val = eval(expr.group(1))
                return hex(val)
            except Exception:
                pass
    return None


def _handle_base_conversion(task):
    m = re.search(r"convert\s+the\s+base-(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base-(\d+)", task, re.I)
    if not m:
        return None
    src_base = int(m.group(1))
    num_str = m.group(2)
    dst_base = int(m.group(3))
    # Convert num_str from src_base to decimal
    def digit_val(c):
        c = c.lower()
        if c.isdigit():
            return int(c)
        return ord(c) - ord('a') + 10
    decimal = 0
    for c in num_str:
        decimal = decimal * src_base + digit_val(c)
    # Convert decimal to dst_base
    if decimal == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    result = []
    n = decimal
    while n > 0:
        result.append(digits[n % dst_base])
        n //= dst_base
    return ''.join(reversed(result))


def _handle_legs(task):
    if "legs" not in task.lower() or "total" not in task.lower():
        return None
    legs = {
        "wasp":6,"shrimp":10,"shrimps":10,"duck":2,"ducks":2,"elephant":4,"elephants":4,
        "spider":8,"spiders":8,"ant":6,"ants":6,"cat":4,"cats":4,"dog":4,"dogs":4,
        "human":2,"humans":2,"bird":2,"birds":2,"fish":0,"fishes":0,"snake":0,"snakes":0,
        "crab":8,"crabs":8,"octopus":8,"octopuses":8,"chicken":2,"chickens":2,
        "horse":4,"horses":4,"cow":4,"cows":4,"sheep":4,"goat":4,"goats":4,
        "pig":4,"pigs":4,"rabbit":4,"rabbits":4,"mouse":4,"mice":4,"rat":4,"rats":4,
        "fly":6,"flies":6,"bee":6,"bees":6,"mosquito":6,"mosquitoes":6,
        "butterfly":6,"butterflies":6,"beetle":6,"beetles":6,
        "centipede":100,"centipedes":100,"millipede":1000,"millipedes":1000,
        "lobster":10,"lobsters":10,"prawn":10,"prawns":10,"oyster":0,"oysters":0,
        "clam":0,"clams":0,"jellyfish":0,"jellyfishs":0,"jellyfishes":0,
        "giraffe":4,"giraffes":4,"grasshopper":6,"grasshoppers":6,
        "deer":4,"deers":4,"lion":4,"lions":4,
    }
    pairs = re.findall(r"(\d+)\s+([a-z]+)", task, re.I)
    total = 0
    found = False
    for num, animal in pairs:
        a = animal.lower()
        if a in legs:
            total += int(num) * legs[a]
            found = True
        else:
            # try singular
            a2 = a.rstrip('s')
            if a2 in legs:
                total += int(num) * legs[a2]
                found = True
    if found:
        return str(total)
    return None


# ---------------------- computational solve ----------------------

def _solve_computational(task, env):
    prompt = (
        "Write a short Python program that computes the answer to the task below "
        "and prints ONLY the final answer (a single line, no extra text, no explanation).\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- The program must print exactly one line: the final answer.\n"
        "- Do not print any labels, colons, or extra words.\n"
        "- If the answer is a fraction like a/b, print it as a/b.\n"
        "- If it is a hex value, print it in the form 0x... as requested.\n\n"
        "Reply with the program in a ```python code block."
    )
    for _ in range(3):
        try:
            reply = env.small(prompt, max_tokens=400)
        except Exception:
            break
        code = None
        if FENCE + "python" in reply:
            try:
                code = extract(reply)
            except Exception:
                code = None
        if code is None and "print" in reply:
            cand = reply
            if FENCE in cand:
                parts = cand.split(FENCE)
                if len(parts) > 2:
                    cand = parts[1]
            code = cand
        if code is None:
            continue
        out = _try_python(env, code)
        if out:
            last = _last_line(out)
            if last:
                last = re.sub(r"^(answer|result|the answer is|is)\s*[:=]?\s*", "", last, flags=re.I)
                return last.strip()
    return None


def solve(task, env):
    # Targeted handlers first
    for handler in (_handle_caesar, _handle_reverse_list, _handle_reverse_word,
                    _handle_bitcount, _handle_hex_shift, _handle_base_conversion,
                    _handle_legs):
        try:
            ans = handler(task)
            if ans:
                return ans
        except Exception:
            pass

    # If it looks computational, try to compute it
    if _looks_computational(task):
        ans = _solve_computational(task, env)
        if ans:
            return ans

    # Fallback: ask small model directly with strong formatting instructions
    prompt = (
        task.strip()
        + "\n\nReply with ONLY the final answer on the last line, "
        "no explanation, no extra words. Just the answer itself."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        reply = ""
    if not reply:
        return ""
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        last = lines[-1]
        last = re.sub(r"^(answer|result|the answer is|is)\s*[:=]?\s*", "", last, flags=re.I)
        return last.strip()
    return reply.strip()


def _looks_computational(task):
    t = task.lower()
    if re.search(r"0x[0-9a-f]+", task) or re.search(r"\b(bit|binary|hex|hexadecimal|twos|two's|shift|>>|<<)\b", t):
        return True
    if re.search(r"\bhow many\b", t) or re.search(r"\bcount\b", t):
        return True
    if re.search(r"\b(sum|product|difference|average|mean|median|total|factor|prime|gcd|lcm|modulus|remainder|divisible)\b", t):
        return True
    if re.search(r"\bdice\b|\bodds\b|\bprobability\b|\bd[0-9]+\b", t):
        return True
    if re.search(r"\(\s*[-+*/().\s0-9a-fA-Fx]+\s*\)\s*$", task.strip()):
        return True
    if re.search(r"\blegs\b", t) and re.search(r"\d", task):
        return True
    if re.search(r"\bbackward\b|\breverse\b", t):
        return True
    if re.search(r"\bcaesar\b|\bcipher\b|\bdecode\b|\bencrypt", t):
        return True
    if re.search(r"\bconvert\b.*\bbase\b", t):
        return True
    if re.search(r"\bminut|\bhour|\bsecond|\brate\b|\bspeed\b|\bwork\b", t):
        return True
    if re.search(r"\bmarried\b|\brelated\b|\bfamily\b|\bchild\b|\bson\b|\bdaughter\b", t):
        return True
    if re.search(r"\bhow many\b.*\bfriend", t):
        return True
    return False


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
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
