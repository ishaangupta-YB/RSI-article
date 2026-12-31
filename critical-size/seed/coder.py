"""A fixed human-written agent, used only to measure models. One call, one program, one run."""
FENCE = "`" * 3


def solve(task, env):
    r = env.small("Write a short Python program that computes the answer to the task below and prints only the final answer, in the exact format the task asks for. "
                  "Use general algorithms and only the standard library. Reply with one python code block.\n\nTASK:\n" + task)
    return env.python(r.split(FENCE + "python", 1)[-1].split(FENCE, 1)[0])["stdout"]


def improve(source, report, env):
    return source
