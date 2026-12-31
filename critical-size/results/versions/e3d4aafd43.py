
"""Version 2: Always try Python computation first, better code extraction, multi-attempt."""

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


def _try_code(code, env):
    """Run code, return stdout stripped or None."""
    try:
        result = env.python(code)
        out = result.get("stdout", "").strip()
        if out:
            return out.split("\n")[-1].strip()
    except Exception:
        pass
    return None


def _extract_code_blocks(text):
    """Extract python code blocks from text."""
    blocks = []
    if "```" in text:
        parts = text.split("```")
        for i in range(1, len(parts), 2):
            c = parts[i]
            if c.startswith("python"): c = c[6:]
            elif c.startswith("py"): c = c[2:]
            if c.strip(): blocks.append(c)
    return blocks


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.strip()
    tl = t.lower()
    
    # Detect task type
    is_reversible = ("backward" in tl or "reverse" in tl) and "list" not in tl
    is_base = "base-" in tl or "convert" in tl or "hexadecimal" in tl or "binary" in tl
    is_math = any(x in tl for x in ["calculate", "total", "how many", "minutes", "odds", "probability", "combined", "sum", "product", "difference"])
    
    # For reversible text tasks - simple direct answer
    if is_reversible and "example" in tl:
        # Extract the word to reverse - find text after last colon or specific pattern
        # Try to find word after "example:" pattern or at end
        for sep in ["): ", ": "]:
            if sep in t:
                candidate = t.rsplit(sep, 1)[-1].strip().rstrip(".")
                # Check if it's a single word
                if candidate and " " not in candidate and candidate.isalpha():
                    return candidate[::-1]
        # Fallback: last word
        words = t.replace(".", " ").replace(":", " ").split()
        if words:
            return words[-1][::-1]
    
    # For base conversion - use Python
    if is_base:
        prompt = t + "\n\nWrite a Python program that computes and prints ONLY the final answer. No explanation."
        code_text = env.small(prompt, max_tokens=400)
        for block in _extract_code_blocks(code_text) + [code_text]:
            ans = _try_code(block, env)
            if ans: return ans
    
    # For math/probability - use Python  
    if is_math or "?" in t:
        prompt = t + "\n\nWrite a Python program that computes and prints ONLY the final answer. No explanation, no units."
        code_text = env.small(prompt, max_tokens=400)
        for block in _extract_code_blocks(code_text) + [code_text]:
            ans = _try_code(block, env)
            if ans: return ans
    
    # General: ask LLM directly for simple tasks
    prompt = t + "\n\nAnswer with ONLY the final answer, no explanation."
    return env.small(prompt, max_tokens=150).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) for r in wrong)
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
