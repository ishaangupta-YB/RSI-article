
"""
Version 1, improved by the agent itself.
"""

FENCE = "`" * 3

def extract(reply: str) -> str:
    """Find the file in a reply. Try the widest block first, then each block alone. Fallback to the last block if no valid code is found."""
    parts = reply.split(FENCE + "python")
    if not parts:
        raise ValueError("no file in the reply")

    blocks = [FENCE + "python".join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]

    for b in blocks:
        try:
            compile(b, "<string>", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            pass

    return blocks[-1]

def run_code(code: str) -> str:
    """Run a Python code snippet and return the stdout output."""
    result = env.python(code, stdin="")
    return result.get("stdout", "")

def solve(task: str, env) -> str:
    """Answer one task. Return the answer as a string."""
    # Try to get a direct answer using the small model.
    answer = env.small(task + "\n\nReply with only the final answer.", max_tokens=200)

    # If the answer is not found, try to generate a Python code snippet to solve the task.
    if not answer.strip():
        code = env.small(f"Write a Python code snippet to solve this task:\n{task}\nReply with only the code.", max_tokens=200)
        answer = run_code(code)

    return answer

def improve(source: str, report: dict, env) -> str:
    """Write a better version of this file. Return its complete source code as a string."""
    wrong_count = len([r for r in report["results"] if not r["correct"]])
    score_str = f"Your score: {report['score']:.4f}\n"
    tasks_str = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in report["results"] if not r["correct"][:wrong_count]
    )

    prompt = (
        f"{score_str}You got {wrong_count} tasks wrong.\n\n{tasks_str}\n\n"
        f"Improve your solve() function to get more tasks right. You can also modify improve() if needed.\n\n"
        f"{env.doc}\n\nYOUR CURRENT FILE:\n{source}\n\n"
        "Reply with the complete new file in one python code block."
    )

    return extract(env.big(prompt))

