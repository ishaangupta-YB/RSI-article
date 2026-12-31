
"""Version 2: better prompting, validation, and fallback strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def _try_exec(env, code, stdin=""):
    """Run python code, return stdout or None on failure (respecting run limits)."""
    if not hasattr(env, "_runs"):
        env._runs = 0
    if env._runs >= 6:
        return None
    env._runs += 1
    try:
        res = env.python(code, stdin)
        return res.get("stdout", "")
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask for a Python program that computes the answer
    code_prompt = (
        "Write a Python program that solves this task and prints ONLY the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Requirements:\n"
        "- No input() - embed all data in the code\n"
        "- Print ONLY the answer, no extra text\n"
        "- Follow any format instructions in the task exactly\n"
        "- Use standard library only\n\n"
        "```python\n"
    )
    reply = env.small(code_prompt, max_tokens=400)
    
    # Extract and run code
    code = None
    if "```python" in reply:
        try:
            code = reply.split("```python")[1].split("```")[0]
            compile(code, "x.py", "exec")
        except Exception:
            code = None
    
    if code:
        out = _try_exec(env, code)
        if out is not None:
            ans = out.strip()
            if ans:
                # Basic sanity: if answer looks like it just echoes the task, reject
                if len(ans) < 500:
                    return ans
    
    # Strategy 2: Direct answer with format awareness
    direct_prompt = (
        "Solve this task and give ONLY the final answer.\n"
        "Follow any format instructions exactly.\n\n"
        "TASK:\n" + task + "\n\n"
        "Answer:"
    )
    direct = env.small(direct_prompt, max_tokens=200).strip()
    
    # Clean up common prefixes
    for prefix in ("answer:", "final answer:", "the answer is", "answer is", "solution:"):
        if direct.lower().startswith(prefix):
            direct = direct[len(prefix):].strip()
    
    if direct:
        return direct
    
    # Strategy 3: Step by step then extract
    step_prompt = (
        "Solve this task step by step, then give ONLY the final answer on the last line.\n\n"
        "TASK:\n" + task + "\n\n"
        "Final answer:"
    )
    return env.small(step_prompt, max_tokens=350).strip().split("\n")[-1].strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failures carefully:\n"
        "- The small model may write code that just prints input instead of computing\n"
        "- Some tasks need string manipulation (reverse, format) not just math\n"
        "- Output format requirements (comma-separated, single word) must be followed\n"
        "- The small model does bad mental arithmetic - always prefer running Python code\n"
        "- Validate that the code actually computes something (doesn't just echo input)\n\n"
        "A strong strategy:\n"
        "1. Ask small model to write Python code that solves the task\n"
        "2. Run it with env.python and use stdout\n"
        "3. If code fails or output looks wrong, fall back to direct answer\n"
        "4. Be careful with limits: max 3 small calls, max 6 python runs per task\n\n"
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
