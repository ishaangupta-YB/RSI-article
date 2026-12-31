
FENCE = "<<" * 3

def parse_task(task):
    """Extract relevant information from the task description."""
    lines = task.strip().split("\n")
    return "\n".join(lines)

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task = parse_task(task)

    # Try to solve using a targeted prompt
    solve Prompt: "Solve this task and reply with only the final answer: " + task
    reply = env.small(solve_prompt)
    answer = reply.strip()

    # If the first attempt fails, try a different approach
    if not answer or answer.lower() == "unknown":
        solve_prompt = "Write a Python program to solve this task and capture the output: " + task
        reply = env.small(solve_prompt)
        try:
            output = reply.split("```")[1].split("```")[0]
            answer = output.strip()
        except (IndexError, AttributeError):
            pass

    return answer

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    improve_prompt = (
        "Given the following tasks where the current version of the agent failed, improve the `solve` function to handle these types of tasks better:\n\n"
        + cases
        + "\n\nYour current source code:\n"
        + source
        + "\n\nReply with the complete new file within a " + FENCE + " update " + FENCE + " code block."
    )

    update = extract(env.big(improve_prompt))
    return update
