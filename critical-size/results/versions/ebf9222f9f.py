
"""Version 2: Better reasoning-first approach with careful extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def get_answer_from_text(text):
    """Extract the final answer from model output."""
    if not text:
        return None
    # Look for explicit answer markers
    for marker in ["answer:", "final answer:", "the answer is"]:
        idx = text.lower().rfind(marker)
        if idx >= 0:
            ans = text[idx + len(marker):].strip()
            # Take first line after marker
            ans = ans.split("\n")[0].strip()
            if ans:
                return ans
    # Otherwise take last non-empty line
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return text.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Direct reasoning with clear instructions
    prompt = (
        "Task: " + task + "\n\n"
        "Think step by step about what is being asked. "
        "Then provide ONLY the final answer.\n"
        "Format your response as:\n"
        "Reasoning: [brief reasoning]\n"
        "Answer: [final answer only]"
    )
    reply = env.small(prompt, max_tokens=350)
    answer = get_answer_from_text(reply)
    
    if answer and len(answer) < 500:
        # Clean up common issues
        answer = answer.strip().rstrip('.')
        if answer:
            return answer
    
    # Strategy 2: If first attempt failed, try simpler prompt
    prompt2 = task + "\n\nGive only the final answer, nothing else."
    reply2 = env.small(prompt2, max_tokens=200)
    answer2 = get_answer_from_text(reply2)
    if answer2:
        return answer2.strip()
    
    return reply.strip() if reply else ""


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
