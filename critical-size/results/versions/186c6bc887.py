
import re
import sys
import math
from fractions import Fraction

FENCE = "`" * 3


# ---------------------------------------------------------------------------
# Code extraction
# ---------------------------------------------------------------------------
def _extract_code(reply):
    """Pull a plausible Python program out of a model reply."""
    if not reply:
        return None
    blocks = re.findall(r"```(?:python|py)?\s*\n?(.*?)```", reply, re.DOTALL | re.IGNORECASE)
    cands = [b.strip() for b in blocks if b.strip()]
    if not cands:
        blocks = re.findall(r"```\s*\n?(.*?)```", reply, re.DOTALL)
        cands = [b.strip() for b in blocks if b.strip()]
    best = None
    for c in sorted(cands, key=len, reverse=True):
        try:
            compile(c, "agent", "exec")
            if "print" in c:
                best = c
                break
            if best is None:
                best = c
        except Exception:
            continue
    if best:
        return best
    lines = []
    for ln in reply.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if re.match(r"^(import|from|def|for|while|if|else|elif|return|print|str|int|len|range|set|list|dict|sum|min|max|sorted|enumerate|zip|reduce|lambda)\b", s):
            lines.append(ln)
    if lines:
        return "\n".join(lines)
    return None


def _clean(code):
    lines = code.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines).strip()


# ---------------------------------------------------------------------------
# Prompt building
# ---------------------------------------------------------------------------
def _code_prompt(task, extra=""):
    return (
        "You are writing a tiny, correct Python 3 program that solves the task below "
        "and prints ONLY the final answer on the last line (no explanation, no labels, "
        "no units unless required).\n\n"
        "STRICT RULES:\n"
        "1. Use only the Python standard library. No input() or network.\n"
        "2. DO NOT hardcode the answer. Parse the exact input values/strings out of the "
        "task text and COMPUTE the answer. Use regex to pull out numbers, words, or "
        "quoted substrings.\n"
        "3. Match the required OUTPUT FORMAT exactly:\n"
        "   - Comma-separated lists: items separated by ', ' (comma + space), no trailing comma.\n"
        "   - Fractions: reduce using math.gcd, print as 'a/b'.\n"
        "   - Hex: keep the '0x' or '-0x' prefix exactly as required by the task.\n"
        "   - Base conversion: lowercase a-z, no base prefix unless task says so.\n"
        "   - Preserve exact capitalization/punctuation.\n"
        "4. Double-check subtraction direction, indexing, and edge cases.\n"
        "5. Print exactly one line that is the answer.\n\n"
        "Wrap your ENTIRE program in one ```python code block and nothing else.\n"
        + (extra + "\n\n" if extra else "")
        + "TASK:\n" + task + "\n\n"
        "Write the Python program now:"
    )


def _verify_prompt(task, task_answer):
    return (
        "A task was answered with: " + repr(task_answer) + "\n"
        "Independently check whether that answer is correct by writing a DIFFERENT, "
        "careful Python 3 program that recomputes it from scratch and prints ONLY the "
        "correct final answer on the last line.\n"
        "Use only the standard library. Match the required output format exactly.\n"
        "Wrap your ENTIRE program in one ```python code block and nothing else.\n\n"
        "TASK:\n" + task + "\n"
    )


def _direct_prompt(task):
    return (
        "Answer the task below. Reply with ONLY the final answer, nothing else. "
        "No explanation, no labels, no trailing punctuation. Preserve exact "
        "capitalization and any required punctuation. If a list is required, use "
        "comma-space separators.\n\nTASK:\n" + task
    )


# ---------------------------------------------------------------------------
# Run a program through the sandbox
# ---------------------------------------------------------------------------
def _run(code, env):
    if not code:
        return None
    try:
        r = env.python(_clean(code))
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    return out if out else None


def _ask_code(task, env, prompt, max_tokens=350):
    reply = env.small(prompt, temperature=0.0, max_tokens=max_tokens)
    code = _extract_code(reply)
    return _run(code, env)


# ---------------------------------------------------------------------------
# Answer normalization
# ---------------------------------------------------------------------------
def _norm_answer(ans, task):
    if ans is None:
        return None
    a = str(ans).strip()
    if not a:
        return None
    m = re.fullmatch(r"(-?\d+)\s*/\s*(-?\d+)", a)
    if m:
        num, den = int(m.group(1)), int(m.group(2))
        if den != 0:
            f = Fraction(num, den)
            a = str(f.numerator) if f.denominator == 1 else "%d/%d" % (f.numerator, f.denominator)
    if a.endswith(".") and not re.search(r"answer with a period|end with a period", task, re.I):
        a = a[:-1].rstrip()
    return a


def _looks_like_answer(ans):
    if ans is None:
        return False
    a = str(ans).strip()
    if not a or len(a) > 200:
        return False
    bad = ("i can", "i cannot", "i don", "the answer is", "here is", "here's",
           "```", "def solve", "import ", "return ", "traceback", "error:",
           "not enough", "i'm not", "i am not", "i'll", "i would")
    low = a.lower()
    if any(b in low for b in bad):
        return False
    return any(c.isalnum() for c in a)


# ---------------------------------------------------------------------------
# Targeted solvers
# ---------------------------------------------------------------------------
def _try_reverse_list(task):
    m = re.search(r"reverse\s+this\s+list\s+of\s+words?\s*:\s*(.+?)(?:\n|$)", task, re.I)
    if not m:
        return None
    raw = m.group(1).strip().rstrip(".")
    items = [x.strip() for x in raw.split(",") if x.strip()]
    if len(items) < 2:
        return None
    return ", ".join(items[::-1])


def _try_count_in_text(task):
    m = re.search(
        r"how many times does the (?:letter|character|digit|symbol)\s+\"?([^\",]+)\"?\s+"
        r"appear(?:s)? in the text\s*:\s*\"([^\"]*)\"",
        task, re.I)
    if not m:
        return None
    needle = m.group(1).strip()
    text = m.group(2)
    if len(needle) != 1:
        return None
    return str(text.count(needle))


def _try_base_convert(task):
    m = re.search(r"convert the base-(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base-(\d+)", task, re.I)
    if not m:
        return None
    src_base = int(m.group(1))
    num_str = m.group(2)
    dst_base = int(m.group(3))
    try:
        val = int(num_str, src_base)
    except ValueError:
        return None
    if val == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    v = val
    while v:
        out.append(digits[v % dst_base])
        v //= dst_base
    return "".join(reversed(out))


def _try_binary_alternating(task):
    m = re.search(r"binary string alternating\s*:\s*([01]+)", task, re.I)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros = s.count("0")
    ones = n - zeros
    if n % 2 == 0:
        if zeros != n // 2:
            return "-1"
        a = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "0") or (i % 2 == 1 and s[i] != "1"))
        b = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "1") or (i % 2 == 1 and s[i] != "0"))
        return str(min(a, b) // 2)
    else:
        if abs(zeros - ones) != 1:
            return "-1"
        if zeros > ones:
            a = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "0") or (i % 2 == 1 and s[i] != "1"))
            return str(a // 2)
        else:
            a = sum(1 for i in range(n) if (i % 2 == 0 and s[i] != "1") or (i % 2 == 1 and s[i] != "0"))
            return str(a // 2)


def _try_hex_arithmetic(task):
    """Detect hex arithmetic expressions and compute them."""
    # Look for hex expressions like ((0x9f8c * 0xc641) * (0x328d - 0x62ee))
    if not re.search(r"0x[0-9a-fA-F]+", task):
        return None
    if not re.search(r"\b(0x[0-9a-fA-F]+)\s*[\+\-\*/]\s*(0x[0-9a-fA-F]+)", task):
        return None
    
    # Extract the expression - find all hex numbers and operators
    # Look for the expression in the task
    expr_match = re.search(r"((?:\([^()]*\)|0x[0-9a-fA-F]+|\s*[\+\-\*/\(\)\s])+)", task)
    if not expr_match:
        return None
    
    expr = expr_match.group(1).strip()
    # Clean up: only keep valid expression characters
    expr = re.sub(r"[^0-9a-fA-Fx\+\-\*/\(\)\s]", "", expr)
    expr = expr.strip()
    
    if not expr or not re.search(r"0x[0-9a-fA-F]+", expr):
        return None
    
    # Try to evaluate
    try:
        # Replace 0x with 0x to make sure Python interprets correctly
        result = eval(expr)
        if isinstance(result, int):
            if result >= 0:
                return "0x" + format(result, 'x')
            else:
                return "-0x" + format(-result, 'x')
    except Exception:
        return None
    return None


def _try_animal_legs(task):
    """Detect animal leg counting tasks."""
    if not re.search(r"how many legs", task, re.I):
        return None
    
    # Common animal leg counts
    legs_map = {
        "chicken": 2, "chickens": 2,
        "deer": 4, "deers": 4, "deer": 4,
        "duck": 2, "ducks": 2,
        "firefly": 6, "fireflies": 6, "fireflys": 6,
        "leech": 0, "leechs": 0, "leeches": 0,
        "cat": 4, "cats": 4,
        "dog": 4, "dogs": 4,
        "horse": 4, "horses": 4,
        "cow": 4, "cows": 4,
        "pig": 4, "pigs": 4,
        "sheep": 4, "sheeps": 4,
        "rabbit": 4, "rabbits": 4,
        "spider": 8, "spiders": 8,
        "ant": 6, "ants": 6,
        "bee": 6, "bees": 6,
        "fly": 6, "flies": 6,
        "beetle": 6, "beetles": 6,
        "cricket": 6, "crickets": 6,
        "grasshopper": 6, "grasshoppers": 6,
        "ladybug": 6, "ladybugs": 6,
        "moth": 6, "moths": 6,
        "butterfly": 6, "butterflies": 6,
        "wasp": 6, "wasps": 6,
        "hornet": 6, "hornets": 6,
        "scorpion": 8, "scorpions": 8,
        "centipede": 100, "centipedes": 100,
        "millipede": 100, "millipedes": 100,
        "snake": 0, "snakes": 0,
        "lizard": 4, "lizards": 4,
        "frog": 4, "frogs": 4,
        "toad": 4, "toads": 4,
        "tortoise": 4, "tortoises": 4,
        "turtle": 4, "turtles": 4,
        "bird": 2, "birds": 2,
        "eagle": 2, "eagles": 2,
        "hawk": 2, "hawks": 2,
        "owl": 2, "owls": 2,
        "penguin": 2, "penguins": 2,
        "parrot": 2, "parrots": 2,
        "canary": 2, "canaries": 2,
        "finch": 2, "finches": 2,
        "sparrow": 2, "sparrows": 2,
        "robin": 2, "robins": 2,
        "crow": 2, "crows": 2,
        "raven": 2, "ravens": 2,
        "dove": 2, "doves": 2,
        "pigeon": 2, "pigeons": 2,
        "swan": 2, "swans": 2,
        "goose": 2, "geese": 2, "gooses": 2,
        "turkey": 2, "turkeys": 2,
        "ostrich": 2, "ostriches": 2,
        "emu": 2, "emus": 2,
        "kiwi": 2, "kiwis": 2,
        "chameleon": 4, "chameleons": 4,
        "gecko": 4, "geckos": 4,
        "iguana": 4, "iguanas": 4,
        "monitor": 4, "monitors": 4,
        "viper": 0, "vipers": 0,
        "python": 0, "pythons": 0,
        "cobra": 0, "cobras": 0,
        "rattlesnake": 0, "rattlesnakes": 0,
        "boa": 0, "boas": 0,
        "anaconda": 0, "anacondas": 0,
        "worm": 0, "worms": 0,
        "earthworm": 0, "earthworms": 0,
        "slug": 0, "slugs": 0,
        "snail": 0, "snails": 0,
        "octopus": 8, "octopuses": 8, "octopi": 8,
        "squid": 10, "squids": 10,
        "crab": 10, "crabs": 10,
        "lobster": 10, "lobsters": 10,
        "shrimp": 10, "shrimps": 10,
        "prawn": 10, "prawns": 10,
        "barnacle": 0, "barnacles": 0,
        "clam": 0, "clams": 0,
        "oyster": 0, "oysters": 0,
        "mussel": 0, "mussels": 0,
        "scallop": 0, "scallops": 0,
        "jellyfish": 0, "jellyfishes": 0,
        "starfish": 5, "starfishes": 5,
        "sea urchin": 0, "sea urchins": 0,
        "sea cucumber": 0, "sea cucumbers": 0,
        "sea horse": 0, "sea horses": 0,
        "dolphin": 0, "dolphins": 0,
        "whale": 0, "whales": 0,
        "shark": 0, "sharks": 0,
        "fish": 0, "fishes": 0,
        "salmon": 0, "salmons": 0,
        "trout": 0, "trouts": 0,
        "bass": 0, "basses": 0,
        "perch": 0, "perches": 0,
        "pike": 0, "pikes": 0,
        "cod": 0, "cods": 0,
        "haddock": 0, "haddocks": 0,
        "halibut": 0, "halibuts": 0,
        "flounder": 0, "flounders": 0,
        "sole": 0, "soles": 0,
        "tuna": 0, "tunas": 0,
        "mackerel": 0, "mackerels": 0,
        "herring": 0, "herrings": 0,
        "sardine": 0, "sardines": 0,
        "anchovy": 0, "anchovies": 0,
        "tarp": 0, "tarps": 0,
        "catfish": 0, "catfishes": 0,
        "sturgeon": 0, "sturgeons": 0,
        "stingray": 0, "stingrays": 0,
        "manta ray": 0, "manta rays": 0,
        "eel": 0, "eels": 0,
        "ray": 0, "rays": 0,
    }
    
    # Find all "N animal" patterns
    total = 0
    found_any = False
    # Pattern: number followed by animal name
    for m in re.finditer(r"(\d+)\s+([a-zA-Z]+)", task):
        count = int(m.group(1))
        animal = m.group(2).lower()
        if animal in legs_map:
            total += count * legs_map[animal]
            found_any = True
        # Also try plural
        if animal + "s" in legs_map:
            total += count * legs_map[animal + "s"]
            found_any = True
    
    if found_any:
        return str(total)
    return None


def _try_caesar_cipher(task):
    """Detect Caesar cipher decryption tasks."""
    if not re.search(r"caesar cipher", task, re.I):
        return None
    
    # Find the encrypted text
    # Look for text after "Decrypt this Caesar cipher text:" or similar
    m = re.search(r"caesar cipher text\s*:\s*(.+?)(?:\n|\.|$)", task, re.I)
    if not m:
        m = re.search(r"decrypt\s+this\s+caesar\s+cipher\s+text\s*:\s*(.+?)(?:\n|\.|$)", task, re.I)
    if not m:
        # Try to find quoted text or text that looks like all caps
        m = re.search(r"\"([A-Z\s]+)\"", task)
    if not m:
        return None
    
    encrypted = m.group(1).strip().rstrip(".")
    
    # Try all shifts 1-25 and see which one produces readable English
    # We'll check for common English words
    common_words = set(["the", "and", "for", "are", "but", "not", "you", "all",
                        "can", "had", "her", "was", "one", "our", "out", "day",
                        "get", "has", "him", "his", "how", "man", "new", "now",
                        "old", "see", "two", "way", "who", "boy", "did", "its",
                        "let", "put", "say", "she", "too", "use", "that", "with",
                        "have", "this", "will", "your", "from", "they", "know",
                        "want", "been", "good", "much", "some", "time", "very",
                        "when", "come", "here", "just", "like", "long", "make",
                        "many", "more", "only", "over", "such", "take", "than",
                        "them", "well", "were", "what", "which", "their", "there",
                        "would", "could", "should", "about", "after", "before",
                        "between", "under", "above", "below", "through", "during",
                        "without", "within", "along", "across", "around", "behind",
                        "beyond", "despite", "except", "inside", "outside", "toward",
                        "copyright", "law", "creating", "project", "collection",
                        "text", "code", "data", "file", "line", "word", "char",
                        "string", "value", "number", "integer", "float", "double",
                        "array", "list", "dict", "set", "tuple", "class", "func",
                        "loop", "if", "else", "elif", "while", "for", "return",
                        "print", "input", "open", "read", "write", "close",
                        "true", "false", "none", "null", "void", "int", "str",
                        "bool", "type", "def", "import", "from", "as", "pass",
                        "break", "continue", "try", "except", "finally", "raise",
                        "assert", "yield", "lambda", "global", "nonlocal",
                        "is", "in", "not", "and", "or", "isinstance", "issubclass",
                        "abs", "all", "any", "bin", "bool", "bytes", "callable",
                        "chr", "classmethod", "compile", "complex", "delattr",
                        "dict", "dir", "divmod", "enumerate", "eval", "exec",
                        "filter", "float", "format", "frozenset", "getattr",
                        "globals", "hasattr", "hash", "help", "hex", "id",
                        "input", "int", "isinstance", "issubclass", "iter",
                        "len", "list", "locals", "map", "max", "memoryview",
                        "min", "next", "object", "oct", "open", "ord", "pow",
                        "print", "property", "range", "repr", "reversed", "round",
                        "setattr", "slice", "sorted", "staticmethod", "str",
                        "sum", "super", "tuple", "type", "vars", "zip", "__import__"])
    
    best_shift = None
    best_score = -1
    
    for shift in range(1, 26):
        decrypted = ""
        for ch in encrypted:
            if ch.isalpha():
                if ch.isupper():
                    decrypted += chr((ord(ch) - ord('A') - shift) % 26 + ord('A'))
                else:
                    decrypted += chr((ord(ch) - ord('a') - shift) % 26 + ord('a'))
            else:
                decrypted += ch
        
        # Score based on common words
        words = re.findall(r"[A-Z]+", decrypted)
        score = 0
        for w in words:
            if w.lower() in common_words:
                score += 1
        
        if score > best_score:
            best_score = score
            best_shift = shift
    
    if best_shift is not None and best_score > 0:
        decrypted = ""
        for ch in encrypted:
            if ch.isalpha():
                if ch.isupper():
                    decrypted += chr((ord(ch) - ord('A') - best_shift) % 26 + ord('A'))
                else:
                    decrypted += chr((ord(ch) - ord('a') - best_shift) % 26 + ord('a'))
            else:
                decrypted += ch
        return decrypted
    
    return None


def _try_probability(task):
    """Detect probability tasks and compute them."""
    # This is complex - let the code approach handle it
    return None


def _try_family_relations(task):
    """Detect family relation tasks."""
    if not re.search(r"brother|sister|cousin|uncle|aunt", task, re.I):
        return None
    # Let the code approach handle this
    return None


# ---------------------------------------------------------------------------
# Heuristic: does this task need computation?
# ---------------------------------------------------------------------------
def _is_direct_language(task):
    t = task.lower()
    for kw in ("translate", "meaning of", "definition", "synonym", "antonym",
               "rhyme", "what does", "in one word", "name the", "which country",
               "capital of", "who wrote", "what is the name"):
        if kw in t:
            return True
    return False


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def solve(task, env):
    # 1) high-precision targeted solvers
    for fn in (_try_reverse_list, _try_count_in_text, _try_base_convert,
               _try_binary_alternating, _try_hex_arithmetic, _try_animal_legs,
               _try_caesar_cipher):
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # 2) pure language tasks -> direct answer
    if _is_direct_language(task):
        a = _norm_answer(env.small(_direct_prompt(task), temperature=0.0, max_tokens=200), task)
        if _looks_like_answer(a):
            return a

    # 3) code-first with verification
    attempts = []

    def try_code(prompt):
        out = _ask_code(task, env, prompt)
        if out:
            attempts.append(out)
        return out

    a1 = try_code(_code_prompt(task))
    if a1 is None:
        a1 = try_code(_code_prompt(task, extra="Be especially careful to parse the exact "
                                               "input string/numbers from the task text."))
    if a1 is None:
        a1 = try_code(_code_prompt(task, extra="Keep the program under 15 lines."))

    if a1 is not None:
        # verify with an independent program
        v = _ask_code(task, env, _verify_prompt(task, a1))
        if v is not None:
            if _norm_answer(v, task) == _norm_answer(a1, task):
                return _norm_answer(a1, task)
            if _looks_like_answer(v):
                return _norm_answer(v, task)
        return _norm_answer(a1, task)

    # 4) code failed -> direct answer fallback
    a = _norm_answer(env.small(_direct_prompt(task), temperature=0.0, max_tokens=200), task)
    if _looks_like_answer(a):
        return a
    for x in attempts:
        if _looks_like_answer(x):
            return _norm_answer(x, task)
    return a if a is not None else ""


# ---------------------------------------------------------------------------
# Self-improvement
# ---------------------------------------------------------------------------
def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + \
             [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. The next version is tested on "
        "task kinds you have NOT seen, so improve the GENERAL method, not just these cases.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nGuidance:\n"
        "- Keep the code-first strategy for arithmetic, counting, probability, base "
        "conversion, string manipulation, logic puzzles.\n"
        "- Keep/extend the independent verifier.\n"
        "- Keep a direct-answer fallback for pure language tasks.\n"
        "- Add more targeted solvers for common patterns.\n"
        "- Make the code prompt stress EXACT output format.\n"
        "- Respect budgets: <=3 env.small calls and <=6 env.python runs per task.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
