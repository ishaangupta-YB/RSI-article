 block."
    )
    return extract(env.big(prompt))

</invoke>


OK I need to stop overthinking and just produce the final answer. Let me write the complete improved file:

<tool_call>
def solve(task, env):
    FENCE = "```"
    
    # Prompt 1: Ask small model to write Python code
    prompt = (
        "Write a short Python program that solves this task. Print ONLY the final answer.\n"
        "Rules:\n"
        "- Do ALL arithmetic in Python code, never compute numbers mentally\n"
        "- If a fraction is required, use: from fractions import Fraction; print(Fraction(num,den))\n"
        "- If reversing a list of words, use: words = words[::-1]\n"
        "- For word problems, extract numbers into variables, then compute\n"
        "- For relationship/family questions, reason step by step in comments, then print the relationship word\n"
        "- Use only standard library\n\n"
        "TASK:\n" + task + "\n\n"
        "Code:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        try:
            res = env.python(code)
            out = res.get("stdout", "").strip()
            err = res.get("stderr", "")
            if out and not err:
                if looks_valid(task, out):
                    return out
                # Try to fix common issues
                fixed = try_fix(task, out)
                if fixed:
                    return fixed
                return out
        except Exception:
            pass
    
    # Prompt 2: different angle
    prompt2 = (
        "Solve: " + task + "\n\n"
        "Write Python code that prints only the answer. "
        "Use Python for all math. For fractions use Fraction. For reversing use [::-1]. "
        "Print exactly the answer format requested."
    )
    reply2 = env.small(prompt2, temperature=0.2, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        try:
            res = env.python(code2)
            out = res.get("stdout", "").strip()
            if out:
                fixed = try_fix(task, out)
                return fixed if fixed else out
        except Exception:
            pass
    
    # Prompt 3: direct answer
    prompt3 = (
        "Answer only, no explanation. "
        "If math, compute carefully. If fraction, give n/d reduced. If reversing words, reverse the order. "
        "TASK: " + task
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=100)
    return reply3.strip()

def extract_code(reply):
    FENCE = "```"
    if FENCE in reply:
        parts = reply.split(FENCE)
        for part in parts:
            p = part.strip()
            if p.startswith("python"):
                p = p[6:].strip()
            if ("print(" in p or "import " in p or "def " in p) and len(p) > 3:
                return p
        for part in parts:
            p = part.strip()
            if len(p) > 5 and ("print(" in p or "import " in p):
                return p
    if "print(" in reply or "import " in reply:
        lines = reply.strip().split("\n")
        code_lines = [l for l in lines if l.strip() and not l.strip().startswith("#") or "print" in l]
        if code_lines:
            return "\n".join(code_lines)
        return reply.strip()
    return None

def looks_valid(task, answer):
    if not answer:
        return False
    if "fraction" in task.lower():
        if "." in answer and "/" not in answer:
            return False
    return True

def try_fix(task, answer):
    """Try to fix common format issues."""
    answer = answer.strip()
    # If task wants fraction and we got a decimal, try to convert
    if "fraction" in task.lower() and "." in answer and "/" not in answer:
        try:
            from fractions import Fraction
            val = float(answer)
            fr = Fraction(val).limit_denominator(100000)
            return str(fr)
        except Exception:
            pass
    return answer

def extract(reply):
    FENCE = "```"
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "a.py", "exec")
        except Exception:
            continue
        if "def solve" in b and "def improve" in b:
            return b
    if blocks:
        return blocks[0]
    raise ValueError("no valid file")

def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    analysis = env.big(
        "Analyze these failures of an AI agent (small weak LLM + Python). Suggest 5 fixes.\n" + cases
    )
    prompt = (
        "Rewrite this agent to fix failures. Keep solve(task,env) and improve(source,report,env).\n"
        + env.doc + "\n\nCURRENT:\n" + source
        + "\n\nSCORE: " + str(report["score"]) + "\n\nFAILURES:\n" + cases
        + "\n\nANALYSIS:\n" + analysis
        + "\n\nReply with complete new file in one 