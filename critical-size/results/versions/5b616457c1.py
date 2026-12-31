
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        raise ValueError("no file in the reply")
    blocks = [FENCE + "python".join(parts[i:i+2]) for i in range(1, len(parts), 2)]
    for b in blocks:
        try:
            code = compile(b, "<string>", "exec")
            locals_ = {}
            exec(code, {}, locals_)
            if "solve" in locals_ and "improve" in locals_:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve_task_with_retry(task, env, num_retries=3):
    """Attempt to solve a task with retries using the small model."""
    for i in range(num_retries):
        try:
            return env.small(task + "\n\nReply with only the final answer.")
        except Exception as e:
            print(f"Retry {i+1}: Failed to solve task due to {e}. Trying again.")
    raise Exception(f"Failed to solve task after {num_retries} retries.")

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        return solve_task_with_retry(task, env)
    except Exception as e:
        print(f"Failed to solve task due to {e}. Trying with the big model.")
        big_model_answer = env.big(task, temperature=0.7)
        try:
            return solve_task_with_retry(big_model_answer, env)
        except Exception as ex:
            print(f"Failed to solve task even after using the big model due to {ex}.")
            return "Unable to solve the task."

def get_improvement_prompt(wrong_results, source_code):
    """Generate a prompt for the big model to suggest improvements."""
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong_results)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source_code
        + "\n\nYOUR PREVIOUS SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return prompt

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong_results = [r for r in report["results"] if not r["correct"]][:4]
    if not wrong_results:
        return source

    prompt = get_improvement_prompt(wrong_results, source)
    return extract(env.big(prompt))
