
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    return env.small(task + "\n\nReply with only the final answer.")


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
TASK: Your task is to count how many legs there are in total when given a list of animals.

Now, how many legs are there in total if you have 14 elephants, 1 cow, 14 jellyfishs, 15 lobsters, 8 tigers, 4 chickens, 8 sheeps, 14 spiders, 14 lions, 10 butterflys?
EXPECTED: 510
GOT: 140

TASK: Please solve this problem. Assume there is arbitrary bit depth and that there are signed integers. If the answer is negative, reply as a negative value (ex., -0x3), not the two's-compliment form. Reply only with the final hexidecimal value.
((0xe586 << 0x2) + (0xc019 + 0x9ea7))
EXPECTED: 0x4f4d8
GOT: -0x3

TASK: Your task is to convert a number between two different bases.

If the target base is > 10, use lowercase letters a-z for digits above 9.

Now, convert the base-7 number 2460 to base-8
EXPECTED: 1634
GOT: 2460 in base-7 is 1202 in base-8.

TASK: Andrew is married to Lisa. They have a child called Charles. Charles is married to Alice. They have children called Jayden and Jennifer. Joseph is married to Ava. They have a child called Alice.

What relation is Alice to Andrew? Answer with a single word.
EXPECTED: father-in-law
GOT: married
