
"""Version 1: deterministic solvers for common task shapes + small-model fallback."""

import re

FENCE = "`" * 3

COMMON_WORDS = set("""THE OF AND TO A IN IS IT FOR THAT WAS ON ARE AS WITH HIS THEY I AT BE THIS HAVE FROM OR ONE HAD BY BUT NOT WHAT ALL WERE WHEN WE THERE CAN AN YOUR WHICH THEIR SAID IF WILL EACH ABOUT HOW UP OUT THEN THEM THESE SO SOME HER WOULD MAKE LIKE HIM INTO TIME HAS LOOK TWO MORE WRITE GO SEE NUMBER NO WAY COULD PEOPLE MY THAN FIRST WATER BEEN CALL WHO ITS NOW FIND LONG DOWN DAY DID GET COME MADE MAY PART OVER NEW SOUND TAKE ONLY LITTLE WORK KNOW PLACE YEARS LIVE ME BACK GIVE MOST VERY AFTER THING OUR JUST NAME GOOD SENTENCE MAN THINK SAY GREAT WHERE HELP THROUGH MUCH BEFORE LINE RIGHT TOO MEAN OLD ANY SAME TELL BOY FOLLOW CAME WANT SHOW ALSO AROUND FORM THREE SMALL SET PUT END DOES ANOTHER WELL LARGE MUST EVEN SUCH BECAUSE TURN HERE WHY ASK WENT MEN READ NEED LAND DIFFERENT HOME MOVE TRY KIND HAND PICTURE AGAIN CHANGE OFF PLAY SPELL AIR AWAY ANIMAL HOUSE POINT PAGE LETTER MOTHER ANSWER FOUND STUDY STILL LEARN SHOULD AMERICA WORLD HIGH EVERY NEAR ADD FOOD BETWEEN OWN BELOW COUNTRY PLANT LAST SCHOOL FATHER KEEP TREE NEVER START CITY EARTH EYE LIGHT THOUGHT HEAD UNDER STORY SAW LEFT FEW WHILE ALONG MIGHT CLOSE SOMETHING NEXT HARD OPEN EXAMPLE BEGIN LIFE ALWAYS THOSE BOTH PAPER TOGETHER GOT GROUP OFTEN RUN IMPORTANT UNTIL CHILDREN SIDE FEET CAR MILE NIGHT WALK WHITE SEA BEGAN GROW TOOK RIVER CARRY STATE ONCE BOOK HEAR STOP WITHOUT SECOND LATER MISS IDEA ENOUGH EAT FACE WATCH FAR INDIAN REALLY ALMOST LET ABOVE GIRL SOMETIMES MOUNTAIN CUT YOUNG TALK SOON LIST SONG BEING LEAVE FAMILY ITS DON'T""".split())


# ---------------------------------------------------------------- helpers

def _clean_num(s):
    s = s.strip()
    s = re.sub(r"[`'\"]", "", s)
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    if re.fullmatch(r"-?\d+", s):
        s = s.split(".")[0]
    return s.strip()


def _caesar_answer(task):
    m = re.search(r"caesar cipher text\s*:\s*(.+)", task, re.I)
    if not m:
        return None
    text = m.group(1).split("\n")[0].strip().strip('"').strip("'")
    text = re.sub(r"\s*\.\s*$", "", text).strip()
    if len(re.findall(r"[A-Za-z]", text)) < 10:
        return None
    best = None
    for k in range(26):
        out = []
        for ch in text:
            if ch.isalpha():
                base = 65 if ch.isupper() else 97
                out.append(chr((ord(ch) - base - k) % 26 + base))
            else:
                out.append(ch)
        d = "".join(out)
        up = d.upper()
        toks = re.findall(r"[A-Z]+", up)
        score = sum(1 for t in toks if t in COMMON_WORDS)
        score += 0.05 * sum(up.count(c) for c in "ETAOIN")
        if best is None or score > best[0]:
            best = (score, d)
    return best[1].strip()


def _hex_answer(task):
    if "0x" not in task and "hex" not in task.lower():
        return None
    lines = [l for l in task.split("\n") if "0x" in l.lower()]
    if not lines:
        return None
    line = lines[-1]
    tok = re.compile(r"0[xX][0-9a-fA-F]+|\d+|[+\-*()]")
    parts = []
    prev = None
    for m in tok.finditer(line):
        t = m.group(0)
        if t.lower().startswith("0x"):
            parts.append(str(int(t, 16)))
            prev = "num"
        elif t.isdigit():
            if prev in ("op", "(", None):
                parts.append(t)
                prev = "num"
            else:
                prev = "skip"
        else:
            parts.append(t)
            prev = "(" if t == "(" else (")" if t == ")" else "op")
    expr = "".join(parts)
    if "0x" not in line.lower() or not expr:
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, int):
        return None
    if "hex" in task.lower():
        if val < 0:
            return "-0x%x" % (-val)
        return "0x%x" % val
    return str(val)


def _bits_answer(task):
    if not re.search(r"how many\s+(?:1|one)\s+bits|set bits|popcount|bits are set|ones? in the binary", task, re.I):
        return None
    nums = re.findall(r"0[xX][0-9a-fA-F]+|\d+", task)
    if not nums:
        return None
    pick = None
    m = re.search(r"number\s+(0[xX][0-9a-fA-F]+|\d+)", task, re.I)
    if m:
        pick = m.group(1)
    else:
        pick = nums[-1]
    try:
        n = int(pick, 0)
    except Exception:
        return None
    return str(bin(abs(n)).count("1"))


def _parse_answer(text):
    if not text:
        return None
    m = re.findall(r"ANSWER\s*[:=]\s*(.+)", text)
    if m:
        ans = m[-1].strip()
    else:
        lines = [l.strip() for l in text.strip().split("\n") if l.strip()]
        if not lines:
            return None
        ans = lines[-1]
    ans = ans.strip().strip("`").strip()
    ans = re.sub(r"^\**\s*", "", ans)
    if re.fullmatch(r"-?\d+\.?", ans):
        ans = ans.rstrip(".")
    return ans.strip() or None


def _extract_code(reply):
    if not reply:
        return None
    blocks = re.findall(r"```[a-zA-Z0-9_+-]*\s*\n(.*?)```", reply, re.S)
    cands = list(blocks)
    if "print" in reply and not blocks:
        cands.append(reply)
    for b in blocks:
        try:
            compile(b, "gen.py", "exec")
        except SyntaxError:
            continue
        if "print" in b:
            return b
    for b in cands:
        try:
            compile(b, "gen.py", "exec")
        except SyntaxError:
            continue
        return b
    return None


def _ask_reasoning(task, env, extra=""):
    p = (task + "\n\n" + extra +
         "\n\nSolve the problem carefully, step by step, in at most 6 short lines. "
         "Pay attention to exactly who or what is being counted or included. "
         "Then write the final line exactly as:\nANSWER: <answer only, no units, no explanation>")
    try:
        r = env.small(p, temperature=0.0, max_tokens=350)
    except Exception:
        return None
    return _parse_answer(r)


def _ask_program(task, env):
    p = (task + "\n\nWrite a Python 3 program (standard library only) that reads the problem "
         "text from standard input and prints ONLY the final answer (no explanation, no extra "
         "text). The program must actually compute the answer. Reply with the program in a "
         "single ```python code block.")
    try:
        r = env.small(p, temperature=0.0, max_tokens=350)
    except Exception:
        return None
    code = _extract_code(r)
    if not code:
        return None
    try:
        res = env.python(code, stdin=task)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    lines = [l.strip() for l in out.split("\n") if l.strip()]
    if not lines:
        return None
    ans = lines[-1]
    ans = re.sub(r"^\**\s*", "", ans).strip()
    if re.fullmatch(r"-?\d+\.?", ans):
        ans = ans.rstrip(".")
    return ans


# ---------------------------------------------------------------- solve

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        for fn in (_caesar_answer, _hex_answer, _bits_answer):
            try:
                a = fn(task)
            except Exception:
                a = None
            if a:
                return str(a)
    except Exception:
        pass

    a1 = _ask_reasoning(task, env)
    a2 = _ask_program(task, env)
    if a1 and a2:
        if a1 == a2:
            return a1
        a3 = _ask_reasoning(task, env,
                            "Solve it again, independently and carefully. Check the wording: "
                            "does the person mentioned count among their own friends? Are all "
                            "people said to be friends with each other?")
        if a3 == a1:
            return a1
        if a3 == a2:
            return a2
        return a3 or a1
    if a1:
        return a1
    if a2:
        return a2
    try:
        r = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200)
        return (r or "").strip()
    except Exception:
        return ""


# ---------------------------------------------------------------- improve

def extract(reply):
    """Find the file in a reply. Try fenced blocks first, then the raw reply."""
    blocks = re.findall(r"```[a-zA-Z0-9_+-]*\s*\n(.*?)```", reply, re.S)
    cands = blocks + [reply]
    for b in cands:
        if "def solve" in b and "def improve" in b:
            try:
                compile(b, "agent.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKeep the deterministic helper solvers (caesar, hex arithmetic, bit counting) and the "
          "small-model fallback in solve(), and improve the general method. "
          "Reply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        reply = env.big(prompt)
    except Exception:
        return source
    cand = extract(reply or "")
    if cand and "def solve" in cand and "def improve" in cand:
        return cand
    return source
