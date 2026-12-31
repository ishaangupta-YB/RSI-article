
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
TASK: Given a binary string, return the minimum number of character swaps to make it alternating, or -1 if it is impossible.

The string is called alternating if no two adjacent characters are equal. For example, the strings "010" and "1010" are alternating, while the string "0100" is not.

Any two characters may be swapped, even if they are not adjacent.

Now, determine the minimum number of swaps to make the following binary string alternating: 1110110011101010010000001
EXPECTED: 8
GOT: 1

TASK: Decrypt this Caesar cipher text: HVS DFCXSQH UIHSBPSFU ZWHSFOFM OFQVWJS TCIBROHWCB CF CKBG O QCADWZOHWCB QCDMFWUVH WB HVS QCZZSQHWCB CT DFCXSQH SZSQHFCBWQ KCFYG. Provide only the decrypted text as your final answer.
EXPECTED: THE PROJECT GUTENBERG LITERARY ARCHIVE FOUNDATION OR OWNS A COMPILATION COPYRIGHT IN THE COLLECTION OF PROJECT ELECTRONIC WORKS
GOT: QCDMFWUVH WB HVS QCZZSQHWCB CT DFCXSQH SZSQHFCBWQ KCFYG.

TASK: How many times does the letter "o" appear in the text: "it was that invented the transformer a more wonderful contrivance"?
EXPECTED: 4
GOT: 1

TASK: I have these dice: 1d20, 1d13, 1d13, 1d8. What are the odds of rolling 35 or higher? (Assume that all dice are rolled at once, and that '1d6' represents one roll of a 6-sided dice.) Please respond with a reduced fraction representing the probability [ex., 1/60].
EXPECTED: 707/2704
GOT: 1/60

Reply with the complete new file in one 