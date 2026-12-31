
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    # Try ```python blocks first
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        blocks = []
        for p in parts[1:]:
            b = p.split(FENCE, 1)[0].strip()
            if b:
                blocks.append(b)
        # Also try the full join
        full = (FENCE + "python").join(parts[1:])
        full = full.rsplit(FENCE, 1)[0].strip()
        if full:
            blocks.append(full)
        # Try to compile each
        for b in blocks:
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
        if blocks:
            return blocks[0]
    # Try any code block
    parts2 = reply.split(FENCE)
    if len(parts2) > 1:
        blocks = [p.strip() for p in parts2[1::2] if p.strip()]
        for b in blocks:
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
        if blocks:
            return blocks[0]
    # Maybe the whole thing is code
    try:
        compile(reply.strip(), "code.py", "exec")
        return reply.strip()
    except (SyntaxError, ValueError):
        return reply.strip()


def run_code(code, env):
    """Run Python code and return stdout stripped."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "").strip()
        if stderr and "Traceback" in stderr:
            return ""
        return stdout
    except Exception:
        return ""


def clean_answer(ans):
    """Try to extract just the answer from a verbose response."""
    if not ans:
        return ""
    ans = ans.strip()
    # Remove common prefixes
    for prefix in ["The answer is", "Answer:", "answer:", "The answer:", "Result:", "result:", "Final answer:"]:
        if ans.startswith(prefix):
            ans = ans[len(prefix):].strip()
    # Remove trailing period
    if ans.endswith("."):
        ans = ans[:-1].strip()
    # If it's a single number, keep it
    try:
        float(ans)
        return ans
    except ValueError:
        pass
    # If it looks like "X is Y" or "X: Y", try to extract
    import re
    m = re.search(r'is\s+([^\s]+)$', ans)
    if m:
        return m.group(1)
    m = re.search(r':\s*(.+)$', ans)
    if m:
        return m.group(1).strip().rstrip('.')
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask small model to write Python that computes the answer
    prompt1 = (
        "Write a Python program that solves the task below. "
        "The program must print ONLY the final answer as a single line, with no explanation, no labels, no extra text. "
        "If the answer is a number, print just the number. If it's text, print just the text. "
        "Use standard library only.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the code in a ```python block."
    )
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    ans1 = run_code(code1, env)
    ans1 = clean_answer(ans1)

    if ans1:
        # Verify by asking for a different approach
        prompt2 = (
            "Solve this task. Write a Python program that computes the answer step by step. "
            "Print ONLY the bare final answer on the last line - no words, no explanation.\n\n"
            "TASK:\n" + task + "\n\n"
            "Write the code in a ```python block."
        )
        reply2 = env.small(prompt2, temperature=0.3, max_tokens=400)
        code2 = extract_code(reply2)
        ans2 = run_code(code2, env)
        ans2 = clean_answer(ans2)

        if ans2 and ans2 == ans1:
            return ans1
        if ans2 and not ans1:
            return ans2
        if ans1 and not ans2:
            return ans1
        # Both exist but differ - try a third approach
        prompt3 = (
            "Carefully solve this task. Write Python code that computes the answer. "
            "Think through the logic carefully before coding. Print ONLY the final answer.\n\n"
            "TASK:\n" + task + "\n\n"
            "Write the code in a ```python block."
        )
        reply3 = env.small(prompt3, temperature=0.5, max_tokens=400)
        code3 = extract_code(reply3)
        ans3 = run_code(code3, env)
        ans3 = clean_answer(ans3)

        # Pick the most common answer
        from collections import Counter
        votes = Counter(x for x in [ans1, ans2, ans3] if x)
        if votes:
            return votes.most_common(1)[0][0]
        return ans1 or ans2 or ans3 or ""

    # Fallback: ask directly
    reply = env.small(task + "\n\nReply with ONLY the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return clean_answer(reply)


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")
    if not parts or len(parts) < 2:
        # Try any fence
        parts2 = reply.split(FENCE)
        if len(parts2) < 2:
            raise ValueError("no file in the reply")
        blocks = [p.strip() for p in parts2[1::2] if p.strip()]
    else:
        blocks = [p.split(FENCE, 1)[0].strip() for p in parts[1:]]
        full = (FENCE + "python").join(parts[1:]).rsplit(FENCE, 1)[0].strip()
        blocks.append(full)

    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    if blocks:
        return blocks[0]
    raise ValueError("no valid file found")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"][:200] + "\nEXPECTED: " + r["expected"][:100] + "\nGOT: " + r["got"][:100]
        for r in wrong
    )

    # Analyze error patterns
    hints = ""
    if wrong:
        hints = "Analyze these failures:\n"
        for r in wrong:
            hints += f"- Expected: {r['expected'][:80]}, Got: {r['got'][:80]}\n"
        hints += "\nKey issues to fix:\n"
        hints += "1. The small model often adds explanatory text around the answer. The code it writes must print ONLY the bare answer.\n"
        hints += "2. The small model makes arithmetic and logic errors. Have it write Python that COMPUTES the answer rather than trying to reason.\n"
        hints += "3. Verify answers by running the code and cross-checking with a second attempt.\n"
        hints += "4. For probability questions, the answer should be a reduced fraction, not a decimal.\n"
        hints += "5. For cipher/encoding tasks, make sure the code actually performs the transformation.\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. The next version will be tested on new task types.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nSCORE: " + str(report["score"]) + "\n\nFAILURES:\n" + cases
        + "\n\n" + hints
        + "\n\nIMPORTANT PRINCIPLES:\n"
        "- The small model (env.small) is weak at math/logic but can write Python. Use it to generate code, then run with env.python.\n"
        "- The generated code must print ONLY the bare answer.\n"
        "- Cross-verify by generating code with different prompts and comparing outputs.\n"
        "- Handle edge cases: fractions vs decimals, text vs numbers, exact formatting.\n"
        "- Keep both solve(task, env) and improve(source, report, env) with their exact signatures.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
