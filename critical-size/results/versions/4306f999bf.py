
"""
You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.
The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.
You may also change improve(), which writes the version after that. Keep both functions and their arguments.

YOUR CURRENT FILE:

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    response = env.small(task + "\n\nReply with only the final answer.")
    # Attempt to evaluate the response to ensure it's a valid Python expression
    try:
        result = eval(response)
        return str(result)
    except Exception:
        return response


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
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


YOUR SCORE: 0.071

SOME TASKS YOU GOT WRONG:
TASK: Spell this word backward (example: sun -> nus): tula
EXPECTED: alut
GOT: sun

TASK: Given a binary string, return the minimum number of character swaps to make it alternating, or -1 if it is impossible.

The string is called alternating if no two adjacent characters are equal. For example, the strings "010" and "1010" are alternating, while the string "0100" is not.

Any two characters may be swapped, even if they are not adjacent.

Now, determine the minimum number of swaps to make the following binary string alternating: 11110010000010
EXPECTED: -1
GOT: 1

TASK: Richard scored 478 points in one game of tennis. William scored 6 more than 50% as many as Richard. How many points did Richard and William have in total? Give the result as your final answer. Do not include units.
EXPECTED: 723
GOT: 1000

TASK: Your task is to convert a number between two different bases.

If the target base is > 10, use lowercase letters a-z for digits above 9.

Now, convert the base-11 number 20a to base-10
EXPECTED: 252
GOT: 20a

Reply with the complete new file in one ```python code block.
