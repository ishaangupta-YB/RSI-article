
"""Version 2: computes answers by generating and running Python programs with format validation."""

import re

FENCE = "`" * 3


def extract(reply):
    """Extract a full agent file from a model reply."""
    if not reply:
        raise ValueError("empty reply")
    for marker in (FENCE + "python", FENCE + "py", FENCE):
        if marker in reply:
            parts = reply.split(marker)
            blocks = []
            for i in range(1, len(parts)):
                b = parts[i]
                if FENCE in b:
                    b = b.split(FENCE, 1)[0]
                blocks.append(b)
            for b in blocks:
                try:
                    compile(b, "agent.py", "exec")
                except (SyntaxError, ValueError):
                    continue
                if "def solve" in b and "def improve" in b:
                    return b
            for b in blocks:
                try:
                    compile(b, "agent.py", "exec")
                except (SyntaxError, ValueError):
                    continue
                return b
    try:
        compile(reply, "agent.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        pass
    lines = reply.splitlines()
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("def solve", "def improve", '"""', "'''", "import ", "from ", "#")):
            cand = "\n".join(lines[i:])
            try:
                compile(cand, "agent.py", "exec")
                return cand
            except (SyntaxError, ValueError):
                continue
    raise ValueError("no code found in the reply")


def extract_code(reply):
    """Extract a Python program from a model reply (for solve)."""
    if not reply:
        return ""
    text = reply.strip()
    for marker in (FENCE + "python", FENCE + "py", FENCE):
        if marker in text:
            parts = text.split(marker)
            for i in range(1, len(parts)):
                block = parts[i]
                if FENCE in block:
                    block = block.split(FENCE, 1)[0]
                block = block.strip("\n")
                if block.strip():
                    return block
    return text


def run_code(env, code):
    """Run code and return (output_or_None, error_string)."""
    if not code or not code.strip():
        return None, "empty code"
    try:
        res = env.python(code)
    except Exception as e:
        return None, "python tool error: " + str(e)
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if "Traceback" in err:
        return None, err[-500:]
    if out:
        return out, err
    return None, (err[-500:] if err else "no output")


def clean_output(out):
    """Extract the final answer from program output."""
    if out is None:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    ans = lines[-1]
    m = re.match(
        r'^(?:the\s+)?(?:final\s+)?(?:answer|result|output)(?:\s+is)?\s*[:=]\s*(.+)$',
        ans,
        re.IGNORECASE,
    )
    if m:
        ans = m.group(1).strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in ('"', "'"):
        ans = ans[1:-1]
    return ans


def looks_suspicious(ans, task):
    """Check if the answer looks wrong based on task hints."""
    if ans is None or not ans.strip():
        return True
    t = task.lower()
    a = ans.strip()
    # Fraction expected
    if "reduced fraction" in t or "as a fraction" in t or "representing the probability" in t:
        if not re.match(r'^\d+\s*/\s*\d+$', a):
            return True
    # Single word expected
    if "single word" in t or "one word" in t or "one-word" in t:
        if len(a.split()) > 1:
            return True
    # Comma-separated list expected
    if "comma-separated" in t or "comma separated" in t:
        if "," not in a:
            return True
    # Suspicious patterns: debug output, truncated expressions
    if re.search(r'[=*+\-/]\s*$', a):
        return True
    if re.search(r'^\s*[-*]\s', a):
        return True
    if " = " in a:
        return True
    if "**" in a or a in ("None", "True", "False"):
        return True
    if re.match(r'^\d+\.\s', a):
        return True
    if len(a) > 500:
        return True
    # Reverse list check: if task asks to reverse and answer starts with same first word as input
    if "reverse" in t and "," in task:
        m = re.search(r':\s*(.+?)(?:\.|$)', task)
        if m:
            orig = m.group(1).strip()
            orig_words = [w.strip().lower() for w in orig.split(',') if w.strip()]
            ans_words = [w.strip().lower() for w in a.split(',') if w.strip()]
            if orig_words and ans_words and orig_words[0] == ans_words[0]:
                return True
    return False


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    sys_code = (
        "You write short, correct Python programs. Output only code, no explanation. "
        "The program must print ONLY the final answer on the last line, with no debug output, "
        "no intermediate prints, no labels like 'Answer:' or 'Total ='."
    )
    sys_ans = "You are a careful problem solver. Think step by step, then give the final answer."

    base_rules = (
        "Rules:\n"
        "- Do not read from stdin.\n"
        "- Do not hardcode the answer; compute it in the program.\n"
        "- Print ONLY the final answer on the last line.\n"
        "- Do NOT print intermediate steps, labels, or explanations.\n"
        "- Do NOT print things like 'Total = ...' or 'Answer: ...' or 'The answer is ...'.\n"
        "- Use only the Python standard library.\n"
    )

    def run_attempt(prompt, sys_prompt=sys_code):
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=350, system=sys_prompt)
        except Exception:
            return None, "small model error", ""
        code = extract_code(reply)
        out, err = run_code(env, code)
        return out, err, code

    # Attempt 1
    p1 = (
        "Write a short Python program that computes the answer to the task below and prints it.\n"
        + base_rules
        + "\nTASK:\n" + task + "\n\n"
        + "Reply with only the Python code."
    )
    out, err, code = run_attempt(p1)
    ans = clean_output(out)
    if ans is not None and not looks_suspicious(ans, task):
        return ans

    # Attempt 2: retry with feedback
    if err and "Traceback" in err:
        feedback = "The previous program failed with:\n" + err[:400]
    elif ans is not None:
        feedback = (
            "The previous program printed:\n" + ans[:300]
            + "\n\nThis output does not match the required format or appears incorrect. "
            + "Make sure the program prints ONLY the final answer in the correct format."
        )
    else:
        feedback = "The previous program produced no output. Make sure it prints the final answer."

    p2 = (
        "Write a short Python program that computes the answer to the task below and prints it.\n"
        + base_rules
        + "\nTASK:\n" + task + "\n\n"
        + feedback + "\n\n"
        + "Write a corrected Python program that prints ONLY the final answer. Reply with only the Python code."
    )
    out2, err2, code2 = run_attempt(p2)
    ans2 = clean_output(out2)
    if ans2 is not None and not looks_suspicious(ans2, task):
        return ans2

    # Attempt 3: ask for direct answer with careful reasoning
    p3 = (
        "Solve the task below. Think step by step, then on the last line write ONLY the final answer.\n"
        "Do not include labels like 'Answer:' on the last line.\n"
        "If the task asks for a specific format (fraction, single word, comma-separated list), follow it exactly.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(p3, temperature=0.0, max_tokens=350, system=sys_ans)
    lines = [l.strip() for l in (reply or "").splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return (reply or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report.get("results", []) if not r.get("correct")][:6]
    cases = "\n\n".join(
        "TASK: " + str(r.get("task", ""))
        + "\nEXPECTED: " + str(r.get("expected", ""))
        + "\nGOT: " + str(r.get("got", ""))
        for r in wrong
    )
    base_prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report.get("score", 0.0))
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )

    def valid(cand):
        try:
            compile(cand, "agent.py", "exec")
        except Exception:
            return False
        return "def solve" in cand and "def improve" in cand

    try:
        base_tr = env.trial(source)
        best_score = float(base_tr.get("score", 0.0))
    except Exception:
        best_score = -1.0
    best = source

    prompt = base_prompt
    for attempt in range(2):
        try:
            reply = env.big(prompt)
            cand = extract(reply)
        except Exception:
            break
        if not valid(cand):
            continue
        tr = {}
        try:
            tr = env.trial(cand)
            sc = float(tr.get("score", 0.0))
        except Exception:
            sc = -1.0
        if sc > best_score:
            best = cand
            best_score = sc
        if best_score >= 0.85:
            break
        fresh_wrong = [r for r in tr.get("results", []) if not r.get("correct")][:4] if tr else []
        fresh_cases = "\n\n".join(
            "TASK: " + str(r.get("task", ""))
            + "\nEXPECTED: " + str(r.get("expected", ""))
            + "\nGOT: " + str(r.get("got", ""))
            for r in fresh_wrong
        )
        prompt = (
            base_prompt
            + "\n\nA previous candidate scored " + str(sc) + " on fresh practice tasks. "
            + "Its failures were:\n" + fresh_cases
            + "\n\nWrite an improved version that fixes these general issues."
        )

    return best
