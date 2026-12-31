
"""Version 2: solve() has the small model write a short Python program that
computes the answer, runs it with env.python, retries with the error, and
falls back to asking the model directly. Adds: stricter output-format rules
(prefixes like 0x, decimal probabilities), and a built-in Caesar-cipher
brute-force solver for cipher tasks. improve() rewrites the file via big."""

FENCE = "`" * 3

COMMON = set("""the be to of and a in that have i it for not on with he as you do at
this but his by from they we say her she or an will my one all would there their what
so up out if about who get which go me when make can like time no just him know take
people into year your good some could them see other than then now look only come its
over also back use after two how our work first well way even new want because any
these give day most us is are was were""".split())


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


def get_code(reply):
    for marker in (FENCE + "python", FENCE):
        if marker in reply:
            for seg in reply.split(marker)[1:]:
                block = seg.split(FENCE, 1)[0]
                try:
                    compile(block, "prog.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def clean_output(text):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("Answer:", "answer:", "ANSWER:", "Final answer:", "final answer:",
                 "The answer is", "the answer is", "Result:", "Output:"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    return ans.strip()


def _shift(text, k):
    out = []
    for c in text:
        if "a" <= c <= "z":
            out.append(chr((ord(c) - 97 + k) % 26 + 97))
        elif "A" <= c <= "Z":
            out.append(chr((ord(c) - 65 + k) % 26 + 65))
        else:
            out.append(c)
    return "".join(out)


def try_caesar(task):
    """If the task is a Caesar cipher, brute-force all shifts and pick the
    most English-looking plaintext. Return the answer or None."""
    low = task.lower()
    if "caesar" not in low:
        return None
    # ciphertext: text after 'text:' (or 'cipher:') up to an instruction tail
    import re
    m = re.search(r"(?:cipher\s*text|text|ciphertext)\s*:\s*(.+)", task, re.I)
    if not m:
        return None
    ct = m.group(1)
    ct = re.split(r"provide|reply|answer|decrypt|\n", ct, flags=re.I)[0].strip()
    letters = [c for c in ct if c.isalpha()]
    if len(letters) < 10:
        return None
    best, best_score = None, -1.0
    for k in range(26):
        pt = _shift(ct, k)
        words = re.findall(r"[A-Za-z]+", pt.lower())
        if not words:
            continue
        score = sum(1.0 for w in words if w in COMMON) / len(words)
        if score > best_score:
            best_score, best = score, pt
    if best and best_score > 0.15:
        return best.strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Fast path: Caesar cipher tasks (program-writing is unreliable there).
    ca = try_caesar(task)
    if ca is not None:
        return ca

    base = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints the final answer.\n"
        "Rules:\n"
        "- Do not read input; hard-code the data from the task.\n"
        "- The program must print ONLY the final answer on its last line: no labels, "
        "no explanation, no extra text.\n"
        "- Match the exact output format the task requests. If the task shows or "
        "implies a prefix (e.g. hex answers written like 0x1f must keep the 0x "
        "prefix), include it. If it asks for a list, print it in the requested "
        "separator format with no brackets or quotes.\n"
        "- If the answer is a probability or ratio, print it as a decimal (e.g. "
        "0.375), not a fraction.\n"
        "- Print floats rounded to 10 decimal places; print whole numbers as "
        "integers.\n"
        "- Compute the answer with code (math, itertools, re, fractions, etc.); do "
        "not just print a guessed value.\n"
        "- Double-check tricky logic: base conversions, bit operations, greedy "
        "counting. Verify small cases by hand inside your head before writing.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    last_err = ""
    for attempt in range(2):
        prompt = base
        if attempt:
            prompt = base + "\n\nYour previous program failed or printed the wrong "
            "thing. Error/output:\n" + last_err + \
                "\nWrite a corrected, simpler program. Be very careful with the "
                "output format the task requests."
        code = get_code(env.small(prompt, max_tokens=400))
        if code:
            try:
                r = env.python(code)
            except Exception as e:
                last_err = "env.python failed: " + str(e)[:200]
                continue
            out = (r.get("stdout") or "").strip()
            if out:
                ans = clean_output(out)
                if ans:
                    return ans
            last_err = ((r.get("stderr") or "empty stdout"))[:300]
        else:
            last_err = "reply contained no runnable Python code"
    # Fallback: ask the small model directly for the answer.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=150,
        )
        ans = clean_output(direct)
        if ans:
            return ans
    except Exception:
        pass
    return ca or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\n- attempt score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just the listed cases.\n"
        "Current strategy: solve() asks the small model to write a Python program that "
        "computes the answer, runs it with env.python, retries once on failure, then "
        "falls back to asking the small model directly. It also has a built-in "
        "brute-force Caesar-cipher solver. Keep what works; fix what fails.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
