
"""Version 2: Multi-strategy approach with deterministic handlers for common task types."""

FENCE = "`" * 3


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


def run_code(env, code, stdin=""):
    try:
        r = env.python(code, stdin)
        if r["stderr"]:
            return None
        return r["stdout"].strip()
    except Exception:
        return None


def try_caesar(task):
    """Try to decrypt Caesar cipher if task looks like one."""
    import re
    if "caesar" not in task.lower() and "decrypt" not in task.lower():
        return None
    # Extract the ciphertext
    m = re.search(r'(?:Decrypt|decrypt)[^:]*:\s*(.+?)(?:\.|Provide|$)', task, re.DOTALL)
    if not m:
        return None
    ct = m.group(1).strip()
    # Try all shifts, pick the one with most common English words
    best_score = -1
    best_pt = ""
    common_words = {"the", "and", "for", "are", "but", "not", "you", "all", "can", "had", "her", "was", "one", "our", "out", "day", "get", "has", "him", "his", "how", "man", "new", "now", "old", "see", "two", "way", "who", "boy", "did", "its", "let", "put", "say", "she", "too", "use", "that", "with", "have", "this", "will", "your", "from", "they", "know", "want", "been", "good", "much", "some", "time", "very", "when", "come", "here", "just", "like", "long", "make", "many", "more", "only", "over", "such", "take", "than", "them", "well", "were"}
    for shift in range(26):
        pt = ""
        for c in ct:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                pt += chr((ord(c) - base - shift) % 26 + base)
            else:
                pt += c
        words = set(w.lower() for w in pt.split())
        score = len(words & common_words)
        if score > best_score:
            best_score = score
            best_pt = pt
    return best_pt if best_score > 0 else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 0: Deterministic handlers for known task types
    caesar = try_caesar(task)
    if caesar:
        return caesar
    
    # Strategy 1: Ask small model for direct answer
    direct = env.small(task + "\n\nReply with ONLY the final answer, no explanation.", max_tokens=350)
    if direct and direct.strip():
        ans1 = direct.strip()
        # Clean up common artifacts
        if ans1 and len(ans1) < 500:
            # Check if it looks like a reasonable answer (not code, not explanation)
            if not ans1.startswith("```") and "def " not in ans1[:50]:
                # Verify with a second opinion
                check = env.small(task + "\n\nWhat is the answer? Reply with ONLY the answer.", max_tokens=350)
                if check and check.strip() == ans1:
                    return ans1
    
    # Strategy 2: Ask small model to write code
    prompt = (
        "Write a short Python program that solves the following task and prints the answer.\n"
        "Print ONLY the final answer, nothing else.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only Python code in a ```python block."
    )
    reply = env.small(prompt, max_tokens=400)
    code = None
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif reply.strip() and "def " in reply:
        code = reply.strip()
    if code:
        out = run_code(env, code)
        if out is not None and out != "" and len(out) <= 200:
            return out
    
    # Strategy 3: Direct answer as fallback
    if direct and direct.strip():
        return direct.strip()
    
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r.get("got") or "") +
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
