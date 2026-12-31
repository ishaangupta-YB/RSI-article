
import sys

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


YOUR SCORE: 0.0

SOME TASKS YOU GOT WRONG:
TASK: Spell this word backward (example: sun -> nus): isoxazine
EXPECTED: enizaxosi
GOT: isoxazine

TASK: I have these dice: 1d20, 1d17, 1d6, 1d6. What are the odds of rolling 29 or higher? (Assume that all dice are rolled at once, and that '1d6' represents one roll of a 6-sided dice.) Please respond with a reduced fraction representing the probability [ex., 1/60].
EXPECTED: 331/816
GOT: 1/60

TASK: How many 1 bits are there in the binary representation of the number 546511609?
EXPECTED: 14
GOT: 1

TASK: Decrypt this Caesar cipher text: ZK ZJ KYV URP WFI KYV IVKLIE KF CZWV FW KYV WRDFLJ UI. Provide only the decrypted text as your final answer.
EXPECTED: IT IS THE DAY FOR THE RETURN TO LIFE OF THE FAMOUS DR
GOT: ZK ZJ KYV URP WFI KYV IVKLIE KF CZWV FW KYV WRDFLJ UI
