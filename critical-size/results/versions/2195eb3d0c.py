
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Use the small model to generate a Python solution for the task
    solution = env.small(task + "\n\nReply with only the Python code to solve this task.")

    # Try to run the generated code and get the output
    try:
        output = env.python(solution)["stdout"].strip()
    except Exception as e:
        output = str(e)

    return output

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Find tasks the current version got wrong
    wrong_tasks = [r for r in report["results"] if not r["correct"]]

    # Generate a prompt for the big model to suggest improvements
    prompt = (
        f"Your current score is {report['score']}. You got the following tasks wrong:\n\n"
        + "\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r['error']}" for r in wrong_tasks)
        + "\n\nYour current code:\n" + source
        + "\n\nSuggest improvements to the solve() function to handle these tasks better. Keep the function signature and the usage of the env object. You can also modify the improve() function if needed. Reply with the updated code in one ```python code block."
    )

    # Use the big model to generate an improved version of the code
    improved_code = env.big(prompt)

    # Return the improved code
    return improved_code
