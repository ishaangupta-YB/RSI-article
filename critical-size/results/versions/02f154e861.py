
"""Version 2: solve() first tries deterministic, self-written solvers for common
task families (hex arithmetic, bit counting, Caesar ciphers, list ops, social
graph counting, plain arithmetic), and only then falls back to the small model."""

import re

FENCE = "`" * 3

COMMON = set("""the of and to in is it that was for on are as with his they at be this have from or one had by
word but not what all were we when your can said there use an each which she do how their if will up other about
out many then them these so some her would make like him into time has look two more write go see number no way
could people my than first water been call who its now find long down day did get come made may part over new sound
take only little work know place year live me back give most very after thing our just name good sentence man think
say great where help through much before line right too mean old any same tell boy follow came want show also around
form three small set put end does another well large must big even such because turn here why ask went men read need
land different home us move try kind hand picture again change off play spell air away animal house point page letter
mother answer found study still learn should world high every near add food between own below country plant last
school father keep tree never start city earth eye light thought head under story saw left few while along might close
something next hard open example begin life always those both paper together got group often run important until
children side feet car mile night walk white sea began grow took river four carry state once book hear stop without
second later miss idea enough eat face watch far real almost let above girl sometimes mountain cut young talk soon list
song being leave family body music color stand sun question fish area mark dog horse bird problem complete room knew
since ever piece told usually friend easy heard order red door sure become top ship across today during short better
best however low hour black product happen whole measure remember early wave reach listen wind rock space cover fast
several hold toward five step morning pass vowel true hundred against pattern numeral table north slowly money map farm
pull draw voice seen cold cry plan notice south sing war ground fall king town unit figure certain field travel wood fire
upon done english road halt ten fly gave box finally wait correct quickly person minute strong verb star front feel fact
inch street decide contain course surface produce building ocean class note nothing rest careful scientist inside wheel
stay green know island week less machine base ago plane system behind ran round boat game force brought understand warm
common bring explain dry though language shape deep thousand yes clear equation yet government fill heat full hot check
object rule among noun power cannot able six size dark ball material special heavy fine pair circle include built matter
square syllable perhaps bill felt suddenly test direction center farmer ready anything divide general energy subject
europe moon region return believe dance member pick simple cell paint mind love cause rain exercise egg train blue wish
drop develop window difference distance heart sit sum summer wall forest probably leg sat main winter wide written length
reason interest arm brother race present beautiful store job edge past sign record finish discover wild happy beside gone
sky glass million west lay weather root instrument meet third month raise represent soft whether cloth flower shall
teacher held describe drive cross speak solve appear metal son either ice sleep village factor result jump snow ride care
floor hill push baby buy century outside everything tall already instead phrase soil bed copy free hope spring case laugh
nation quite type themselves temperature bright lead everyone method section lake iron within dictionary hair age amount
scale pound although per break moment tiny possible gold milk quiet natural lot stone act build middle speed count
consonant someone sail roll bear wonder smile angle fraction africa kill melody bottom trip hole poor fight surprise
french die beat exactly remain dress cat finger row least catch climb shout continue itself else plain gas england burn
design join foot law ear grass grow skin valley cent key president brown trouble cool cloud lose send symbol wear bad save
experiment engine alone drawing east choose single touch information express mouth yard equal decimal yourself control
practice report straight rise statement stick party seed suppose woman coast bank period wire pay clean visit bit whose
receive garden please strange fell team god captain direct ring serve child desert increase history cost maybe business
separate uncle hunt flow lady student human art feeling supply corner electric insect crop tone hit sand doctor provide
thus cook bone tail board modern compound mine fit addition belong safe soldier guess silent trade rather compare crowd
poem enjoy element indicate except expect flat seven interesting sense string blow famous value wing movement pole exciting
branch thick blood lie spot bell fun loud consider suggest thin position enter fruit tie rich dollar sight chief japanese
stream planet rhythm eight science major observe tube necessary weight meat lift process army hat property particular swim
term current park sell shoulder industry wash block spread cattle wife sharp company radio action capital factory settle
yellow southern truck fair print ahead chance born level triangle molecule repeat column western church sister oxygen
plural various agree opposite wrong chart prepare pretty solution fresh shop suffix especially shoe actual nose afraid dead
sugar adjective fig office huge gun similar death score forward stretch experience rose allow fear worker greek led march
northern create british difficult match win steel total deal determine evening nor rope cotton apple detail entire corn
substance smell tool condition cow track arrive locate sir seat division effect underline view""".split())


# ---------------------------------------------------------------- helpers

def _clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def _ints(text):
    out = []
    for m in re.finditer(r"[-+]?0[xX][0-9a-fA-F]+|[-+]?\d[\d,]*", text):
        tok = m.group(0)
        try:
            if tok.lower().startswith(("0x", "-0x", "+0x")):
                out.append(int(tok, 16))
            else:
                out.append(int(tok.replace(",", "")))
        except Exception:
            pass
    return out


# ---------------------------------------------------------------- handlers

def h_hex(t):
    low = t.lower()
    if not any(k in low for k in ("hexidecimal", "hexadecimal", "hex value", "in hex", "base 16")):
        return None
    toks = re.findall(r"0[xX][0-9a-fA-F]+|\d+|[()+\-*/]|[^\s]", t)
    best = []
    cur = []
    for tok in toks:
        if re.fullmatch(r"0[xX][0-9a-fA-F]+", tok) or re.fullmatch(r"\d+", tok) or tok in "()+-*/":
            cur.append(tok)
        else:
            if len(cur) > len(best):
                best = cur
            cur = []
    if len(cur) > len(best):
        best = cur
    if len(best) < 3:
        return None
    expr = ""
    for tok in best:
        if re.fullmatch(r"0[xX][0-9a-fA-F]+", tok):
            expr += str(int(tok, 16))
        else:
            expr += tok
    if not re.search(r"[+\-*/]", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, int):
        return None
    if val < 0:
        return "-0x%x" % (-val)
    return "0x%x" % val


def h_bits(t):
    low = t.lower()
    if "bit" not in low:
        return None
    if not re.search(r"how many|number of|count", low):
        return None
    nums = _ints(t)
    if not nums:
        return None
    n = nums[-1]
    if n < 0:
        n = -n
    return str(bin(n).count("1"))


def h_base(t):
    low = t.lower()
    m = re.search(r"convert\s+(-?\d+)\s+to\s+(binary|hexadecimal|hex|octal|base\s*2|base\s*8|base\s*16)", low)
    if not m:
        return None
    n = int(m.group(1))
    b = m.group(2)
    if "bin" in b or "2" in b:
        return bin(n)[2:] if n >= 0 else "-" + bin(-n)[2:]
    if "oct" in b or "8" in b:
        return oct(n)[2:] if n >= 0 else "-" + oct(-n)[2:]
    return ("0x%x" % n) if n >= 0 else ("-0x%x" % -n)


def h_listops(t):
    low = t.lower()
    if "list of" not in low:
        return None
    if not re.search(r"reverse|sort|alphabetiz|order", low):
        return None
    # find the list: the line with the most commas
    best_line, best_n = None, -1
    for line in t.splitlines():
        c = line.count(",")
        if c > best_n:
            best_line, best_n = line, c
    if best_line is None or best_n < 1:
        return None
    seg = best_line
    if ":" in seg:
        seg = seg.split(":", 1)[1]
    items = [x.strip() for x in seg.split(",") if x.strip()]
    if len(items) < 2:
        return None
    if re.search(r"reverse", low):
        items = items[::-1]
    elif re.search(r"sort|alphabetiz", low):
        items = sorted(items)
    if re.search(r"descending", low):
        items = sorted(items, reverse=True)
    return ", ".join(items)


def h_caesar(t):
    low = t.lower()
    if "caesar" not in low and "shift cipher" not in low:
        return None
    cands = re.findall(r"[A-Z]{2,}(?:[ ]+[A-Z]{2,})*", t)
    if not cands:
        cands = re.findall(r"[A-Za-z]{2,}(?:[ ,]+[A-Za-z]{2,}){2,}", t)
    if not cands:
        return None
    ct = max(cands, key=len)
    words = ct.split()
    if len(words) < 2:
        return None
    best, best_score = None, -1
    for k in range(1, 26):
        dec = []
        for ch in ct:
            if ch.isalpha():
                base = ord("A") if ch.isupper() else ord("a")
                dec.append(chr((ord(ch) - base - k) % 26 + base))
            else:
                dec.append(ch)
        dec = "".join(dec)
        dw = [w.lower().strip(".,!?") for w in dec.split()]
        score = sum(1 for w in dw if w in COMMON)
        vowels = sum(1 for c in dec.lower() if c in "aeiou")
        score += vowels / max(1, len(dec)) * 2
        if score > best_score:
            best, best_score = dec, score
    return best


def h_friends(t):
    low = t.lower()
    m = re.search(r"has\s+(\d+)\s+male\s+friends?.*?has\s+(\d+)\s+female\s+friends?", low, re.S)
    if not m:
        return None
    A, B = int(m.group(1)), int(m.group(2))
    head = low[: m.end()]
    og = "female" if re.search(r"\bshe\b", head) else ("male" if re.search(r"\bhe\b", head) else None)
    if og is None:
        og = "female"
    q = re.search(r"how many\s+(male|female)\s+friends?\s+does\s+([A-Za-z]+)", low)
    if not q:
        return None
    want = q.group(1)
    name = q.group(2)
    pm = re.search(re.escape(name.lower()) + r"[^.?]*?a\s+(male|female)\s+friend", low)
    pg = pm.group(1) if pm else ("male" if want == "male" else "female")
    males = A + (1 if og == "male" else 0)
    females = B + (1 if og == "female" else 0)
    if pg == "male":
        fem_friends = females
        male_friends = males - 1
    else:
        fem_friends = females - 1
        male_friends = males
    if want == "female":
        return str(fem_friends)
    return str(male_friends)


def h_arith(t):
    low = t.lower()
    if not re.search(r"calculate|compute|evaluate|what is|how much|sum of|total of", low):
        return None
    m = re.search(r"(-?\d[\d,\s]*\s*[-+*/]\s*-?\d[\d,\s()+\-*/]*)", t)
    if not m:
        return None
    expr = m.group(1).replace(",", "").replace(" ", "")
    if not re.fullmatch(r"[-+*/()\d]+", expr) or not re.search(r"[-+*/]", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float) and abs(val - round(val)) < 1e-9:
        val = int(round(val))
    return str(val)


def h_count(t):
    low = t.lower()
    m = re.search(r"how many\s+([a-z' ]+?)\s+(?:are\s+there\s+)?(?:in|of)\s+(?:the\s+)?(?:word|string|list|sentence|text)\s+['\"]([^'\"]+)['\"]", low)
    if m:
        target = m.group(1).strip()
        s = m.group(2)
        if target in ("letters", "characters", "chars"):
            return str(len(s))
        if target in ("words",):
            return str(len(s.split()))
        if target in ("vowels",):
            return str(sum(1 for c in s.lower() if c in "aeiou"))
        if target in ("consonants",):
            return str(sum(1 for c in s.lower() if c.isalpha() and c not in "aeiou"))
        return str(s.lower().count(target))
    return None


def h_reverse_str(t):
    low = t.lower()
    if "reverse" not in low:
        return None
    if "list of" in low:
        return None
    m = re.search(r"['\"]([^'\"]+)['\"]", t)
    if m:
        return m.group(1)[::-1]
    return None


HANDLERS = [
    h_hex,
    h_bits,
    h_base,
    h_listops,
    h_caesar,
    h_friends,
    h_count,
    h_arith,
    h_reverse_str,
]


# ---------------------------------------------------------------- small model

def extract_code(reply):
    if not reply:
        return None
    blocks = []
    for marker in (FENCE + "python", FENCE):
        parts = reply.split(marker)[1:]
        for p in parts:
            b = p.split(FENCE, 1)[0]
            if b.strip():
                blocks.append(b)
    for b in reversed(blocks):
        try:
            compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return None


def _run(code, env):
    try:
        r = env.python(code)
    except Exception:
        return None
    if not isinstance(r, dict):
        return None
    out = r.get("stdout") or ""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def _direct(reply):
    if not reply:
        return None
    txt = reply.strip()
    if FENCE in txt:
        return None
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    if not lines:
        return None
    ans = lines[-1].strip().strip("`").strip()
    if ans.startswith("*") and ans.endswith("*"):
        ans = ans[1:-1].strip()
    return ans or None


def _fallback(task, env):
    fmt = (
        "Write a short, self-contained Python 3 program (standard library only) that "
        "computes the answer to the task below and prints ONLY the final answer, "
        "exactly in the format the task requests (for example: a plain integer, or a "
        "hexadecimal value like 0x1a2b, or a word). Put all reasoning inside the code "
        "as comments or intermediate variables; do not print anything except the "
        "final answer. Reply with a single code block and nothing else."
    )
    prompts = [
        "Task:\n" + task + "\n\n" + fmt,
        "Task:\n" + task + "\n\n" + fmt + "\nFirst think about the reasoning, then write the program.",
    ]
    for p in prompts:
        try:
            reply = env.small(p, temperature=0.0, max_tokens=400)
        except Exception:
            reply = ""
        code = extract_code(reply)
        if code:
            ans = _run(code, env)
            if ans is not None:
                return ans
        else:
            ans = _direct(reply)
            if ans is not None:
                return ans
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, in exactly the format requested. No explanation.",
            temperature=0.0,
            max_tokens=200,
        )
    except Exception:
        reply = ""
    ans = _direct(reply)
    return ans if ans is not None else ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = (task or "").strip()
    for h in HANDLERS:
        try:
            r = h(t)
        except Exception:
            r = None
        if r is not None and str(r).strip() != "":
            return str(r).strip()
    return _fallback(t, env)


# ---------------------------------------------------------------- improvement

def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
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


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nStrategy hint: the small model is weak, so solve() should first try "
        "deterministic Python solvers it writes itself for common task families "
        "(arithmetic, hex, bit counting, ciphers, list manipulation, counting), and "
        "only then fall back to asking the small model for a program to run.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    if not candidate or "def solve" not in candidate or "def improve" not in candidate:
        return source
    try:
        new_report = env.trial(candidate)
    except Exception:
        return candidate
    if new_report.get("score", 0) >= report.get("score", 0):
        return candidate
    return source
