
"""Version 3: robust local strategies + Python execution; small model only as fallback."""

import re
import math
import json
import itertools
from collections import defaultdict

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def _extract_answer(text):
    """Try to extract a clean answer from model output."""
    if not text:
        return ""
    text = text.strip()
    for prefix in ["The answer is", "Answer:", "Answer is", "I think", "I believe",
                   "It is", "It's", "The relationship is", "Relationship:",
                   "The word is", "The decrypted text is", "The decoded text is",
                   "The result is", "Result:", "Decrypted:"]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    if text.endswith('.'):
        text = text[:-1].strip()
    text = text.strip('"').strip("'")
    return text


def _run_code(env, code):
    """Run code, return stripped stdout or None."""
    try:
        result = env.python(code)
        stdout = (result.get("stdout") or "").strip()
        if stdout:
            return stdout
    except Exception:
        pass
    return None


def _code_from_reply(reply):
    """Pull python code out of a model reply."""
    if not reply:
        return ""
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0]
    if "```" in reply:
        return reply.split("```")[1].split("```")[0]
    # heuristic: lines that look like code
    lines = []
    for line in reply.split("\n"):
        s = line.strip()
        if s.startswith("import ") or s.startswith("from ") or s.startswith("def ") or \
           s.startswith("print") or re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*\s*=", s) or \
           s.startswith("for ") or s.startswith("while ") or s.startswith("return") or \
           s.startswith("if ") or s.startswith("else") or s.startswith("elif") or \
           s.startswith("try") or s.startswith("except") or s.startswith("{") or s.startswith("}"):
            lines.append(line)
    return "\n".join(lines)


# ---------------- deterministic strategies ----------------

def _base_convert(task, env):
    """Convert a number between bases. e.g. convert base-8 66 to base-5 -> 204."""
    m = re.search(r'base[-\s]?(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'base[-\s]?(\d+)\s+(\S+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'convert\s+(?:the\s+)?base[-\s]?(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+(?:base|base[-\s]?)(\d+)', task, re.IGNORECASE)
    if not m:
        return None
    src_base = int(m.group(1))
    num_str = m.group(2).strip().rstrip('.').rstrip(',')
    dst_base = int(m.group(3))
    code = (
        "def to_base(n,b):\n"
        "    if n==0: return '0'\n"
        "    digs='0123456789abcdefghijklmnopqrstuvwxyz'\n"
        "    s=''; neg=n<0\n"
        "    n=abs(n)\n"
        "    while n:\n"
        "        s=digs[n%b]+s; n//=b\n"
        "    return ('-' if neg else '')+s\n"
        "print(to_base(int('%s',%d),%d))\n" % (num_str, src_base, dst_base)
    )
    out = _run_code(env, code)
    return out


def _letter_count(task, env):
    """Count occurrences of a letter in a quoted text."""
    # find the letter: letter "n" or letter 'n'
    m = re.search(r'letter\s+[\"\']([a-zA-Z])["\']', task)
    if not m:
        m = re.search(r'letter\s+([a-zA-Z])\s+(?:appear|occur)', task)
    if not m:
        return None
    letter = m.group(1)
    # find the quoted text (longest quoted segment)
    quotes = re.findall(r'["\']([^"\']+)["\']', task)
    if not quotes:
        return None
    # pick the longest quoted string (the text, not the single letter)
    text = max(quotes, key=len)
    code = "print('%s'.count('%s'))" % (text.replace("\\", "\\\\").replace("'", "\\'"), letter)
    out = _run_code(env, code)
    if out is None:
        out = str(text.count(letter))
    return out


def _hex_arith(task, env):
    """Evaluate a hex arithmetic expression, output 0x... with sign if negative."""
    # Find an expression containing 0x
    if "0x" not in task.lower():
        return None
    # grab the expression: from first '(' or first 0x to end, strip prose
    m = re.search(r'[\(]?\s*(?:\(?[\s0-9a-fxX\*\+\-\(\)\s/\.\,]+?0x[0-9a-fA-F]+[\s0-9a-fxX\*\+\-\(\)\s/\.\,]+?)[\)]?\s*$', task, re.MULTILINE)
    if not m:
        # fallback: take substring from first 0x to last hex digit
        idx = task.lower().find("0x")
        if idx < 0:
            return None
        tail = task[idx:]
        # cut at first non-hex-arith char that is not part of expression
        expr = ""
        for ch in tail:
            if ch in "0123456789abcdefABCDEFxX()*/+-,.\s":
                expr += ch
            else:
                break
        m = re.match(r'.*', expr)
        expr = expr.strip()
    else:
        expr = m.group(1)
    expr = expr.strip().rstrip(',').strip()
    # remove any trailing words
    expr = re.sub(r'[^0-9a-fA-FxX()*/+\-.\s]', '', expr).strip()
    if not expr:
        return None
    code = (
        "v=eval('''%s''')\n"
        "if v<0: print('-0x%x'%(-v))\n"
        "else: print('0x%x'%v)\n" % expr
    )
    out = _run_code(env, code)
    if out is None:
        # try eval directly
        try:
            v = eval(expr)
            return ('-0x%x' % (-v)) if v < 0 else ('0x%x' % v)
        except Exception:
            return None
    return out


def _caesar(task, env):
    """Decrypt a Caesar cipher. Try all 25 shifts and pick the most English-like."""
    # find the cipher text: uppercase words with spaces
    m = re.search(r'([A-Z][A-Z ]{5,})', task)
    if not m:
        # maybe it's mixed; take the quoted part
        q = re.findall(r'["\']([^"\']{8,})["\']', task)
        if q:
            text = q[0].upper()
        else:
            return None
    else:
        text = m.group(1)
    common = ["THE","AND","THAT","WITH","FOR","THIS","HIS","FROM","ARE","BUT","NOT","HAVE","HER","ALL","WAS","ONE","YOU","THEY","HIM","SHE","BEEN","HER","WAS","HAD","WILL","EACH","WHICH","THEIR","SOME","THOSE","NOW","HOW","WHAT","SAY","WHO","CAN","OTHER","INTO","TIME","VERY","THEN","FIRST","WELL","MANY","ONLY","OVER","THINK","ABOUT","GREAT","THINK","SMALL"]
    best = None
    best_score = -1
    for shift in range(26):
        dec = ""
        for ch in text:
            if ch.isalpha():
                dec += chr((ord(ch) - ord('A') - shift) % 26 + ord('A'))
            else:
                dec += ch
        words = dec.split()
        score = sum(1 for w in words if w in common)
        # bonus for common bigrams
        if score > best_score:
            best_score = score
            best = dec
    return best


def _count_legs(task, env):
    """Solve leg-counting problems by generating Python."""
    animal_legs = {
        'flatworm': 0, 'jellyfish': 0, 'butterfly': 6, 'dog': 4, 'duck': 2,
        'cricket': 6, 'tiger': 4, 'cat': 4, 'sheep': 4, 'cockroach': 6,
        'ant': 6, 'spider': 8, 'snake': 0, 'eagle': 2, 'horse': 4,
        'cow': 4, 'pig': 4, 'rabbit': 4, 'chicken': 2, 'fish': 0,
        'shark': 0, 'whale': 0, 'dolphin': 0, 'bat': 4, 'mouse': 4,
        'rat': 4, 'goat': 4, 'lamb': 4, 'ox': 4, 'bull': 4,
        'bear': 4, 'lion': 4, 'elephant': 4, 'giraffe': 4,
        'zebra': 4, 'monkey': 4, 'gorilla': 4, 'chimpanzee': 4,
        'penguin': 2, 'parrot': 2, 'canary': 2, 'robin': 2,
        'sparrow': 2, 'falcon': 2, 'hawk': 2, 'owl': 2, 'dove': 2,
        'pigeon': 2, 'swan': 2, 'goose': 2, 'turkey': 2, 'peacock': 2,
        'flamingo': 2, 'insect': 6, 'centipede': 100, 'millipede': 100,
        'worm': 0, 'snail': 0, 'slug': 0, 'octopus': 8, 'squid': 8,
        'starfish': 5, 'crab': 8, 'lobster': 8, 'shrimp': 6, 'prawn': 6,
        'scorpion': 8, 'grasshopper': 6, 'praying mantis': 6,
    }
    total = 0
    found = False
    # find "N animal" patterns
    for m in re.finditer(r'(\d+)\s+([a-zA-Z][a-zA-Z ]*?)(?=[,\.]|$|\s+if|\s+now|\s+total|\s+legs)', task):
        count = int(m.group(1))
        animal = m.group(2).lower().strip()
        # strip trailing non-letter
        animal = re.sub(r'[^a-z ]', '', animal).strip()
        legs = animal_legs.get(animal)
        if legs is None:
            if animal.endswith('s'):
                legs = animal_legs.get(animal[:-1])
            if legs is None:
                # try to find a known animal as substring
                for name, l in animal_legs.items():
                    if name in animal:
                        legs = l
                        break
        if legs is not None:
            total += count * legs
            found = True
    if found:
        return str(total)
    return None


def _reverse_words(task, env):
    """Solve word-reversal problems."""
    # single word in quotes or after colon
    m = re.search(r'["\']([a-zA-Z]+)["\']', task)
    if m:
        return m.group(1)[::-1]
    m = re.search(r'(?:spell|reverse|backward|reversed)\s+(?:this\s+)?(?:word|list)?\s*(?:\(|:)?\s*([a-zA-Z]+)', task, re.IGNORECASE)
    if m:
        return m.group(1)[::-1]
    m = re.search(r'words?\s*:\s*([a-zA-Z ,]+)', task, re.IGNORECASE)
    if m:
        s = m.group(1).strip()
        if ',' in s:
            words = [w.strip() for w in s.split(',')]
            words.reverse()
            return ', '.join(words)
        return s[::-1]
    return None


def _binary_swaps(task, env):
    """Solve binary string alternating swaps problem."""
    m = re.search(r'([01]{4,})', task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros = s.count('0')
    ones = s.count('1')
    if abs(zeros - ones) > 1:
        return "-1"

    def min_swaps(pattern):
        a = b = 0
        for i in range(n):
            if s[i] != pattern[i % 2]:
                if s[i] == '0':
                    a += 1
                else:
                    b += 1
        return max(a, b)

    p0 = '01' * (n // 2) + ('0' if n % 2 else '')
    p1 = '10' * (n // 2) + ('1' if n % 2 else '')
    return str(min(min_swaps(p0), min_swaps(p1)))


def _probability_coin_flips(task, env):
    m = re.search(r'at\s+least\s+(\d+)\s+heads\s+in\s+(\d+)\s+fair\s+coin\s+flips', task, re.IGNORECASE)
    if m:
        min_h, n = int(m.group(1)), int(m.group(2))
        fav = sum(math.comb(n, h) for h in range(min_h, n + 1))
        return str(fav / (2 ** n))
    m = re.search(r'exactly\s+(\d+)\s+heads\s+in\s+(\d+)\s+fair\s+coin\s+flips', task, re.IGNORECASE)
    if m:
        h, n = int(m.group(1)), int(m.group(2))
        return str(math.comb(n, h) / (2 ** n))
    return None


def _solve_with_python(task, env):
    """Ask small model to write python, run it."""
    prompt = task + """

Write a short Python program that computes the answer. Print only the final answer with print(), no explanation. Use basic math only. Do not import anything except math if needed."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = _code_from_reply(reply)
    if not code:
        return None
    out = _run_code(env, code)
    if out:
        return _extract_answer(out)
    return None


def _family_relations(task, env):
    prompt = task + """

Analyze the family relationships step by step, then give the single-word relationship (e.g. wife, husband, mother, father, son, daughter, brother, sister, grandmother, grandfather, uncle, aunt, nephew, niece). Respond with ONLY that single word."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    return _extract_answer(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()

    # Base conversion
    if 'base' in task_lower and ('convert' in task_lower or 'to base' in task_lower):
        r = _base_convert(task, env)
        if r is not None:
            return r

    # Letter counting
    if 'how many times' in task_lower and 'letter' in task_lower:
        r = _letter_count(task, env)
        if r is not None:
            return r

    # Hex arithmetic
    if '0x' in task_lower and ('hexidecimal' in task_lower or 'hexadecimal' in task_lower or
                               'hex' in task_lower or '*' in task or '+' in task):
        r = _hex_arith(task, env)
        if r is not None:
            return r

    # Caesar cipher
    if 'caesar' in task_lower or 'cipher' in task_lower or 'decrypt' in task_lower:
        r = _caesar(task, env)
        if r is not None:
            return r

    # Leg counting
    if 'legs' in task_lower and ('how many' in task_lower or 'total' in task_lower):
        r = _count_legs(task, env)
        if r is not None:
            return r

    # Word reversal
    if ('reverse' in task_lower or 'backward' in task_lower or 'spell' in task_lower) and \
       ('word' in task_lower or 'list' in task_lower):
        r = _reverse_words(task, env)
        if r is not None:
            return r

    # Binary swaps
    if 'binary' in task_lower and 'alternating' in task_lower:
        r = _binary_swaps(task, env)
        if r is not None:
            return r

    # Family relations
    if any(w in task_lower for w in ['father', 'mother', 'son', 'daughter', 'brother', 'sister',
                                     'married', 'child', 'relation', 'family', 'uncle', 'aunt']):
        r = _family_relations(task, env)
        if r:
            return r

    # Probability of coin flips
    if 'probability' in task_lower and 'coin' in task_lower and 'flip' in task_lower:
        r = _probability_coin_flips(task, env)
        if r is not None:
            return r

    # General Python-based for math
    if any(w in task_lower for w in ['calculate', 'compute', 'what is', 'how many', 'find',
                                     'determine', 'solve', 'probability', 'percent', 'sum',
                                     'product', 'value']):
        r = _solve_with_python(task, env)
        if r:
            return r

    # Fallback
    reply = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=350)
    return _extract_answer(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Focus on making solve() more robust: prefer deterministic local strategies (regex + Python execution via env.python) over the weak small model; use the small model only as a fallback. Handle edge cases.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
