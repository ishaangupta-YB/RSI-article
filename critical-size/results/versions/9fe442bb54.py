
"""Version 1, written by an agent. The agent may rewrite every line of this file, including improve()."""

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
    try:
        return str(eval(task, {"__builtins__": None}))
    except (NameError, TypeError, SyntaxError) as e:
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

env = {
    "small": lambda prompt, temperature=0.0, max_tokens=350, system=None: print(prompt),
    "python": lambda code, stdin="": exec(code, {"__builtins__": None}, stdin),
    "big": lambda prompt, temperature=0.7: input(prompt),
    "trial": lambda source: "trial report",
    "doc": """Your task is to convert a number between two different bases.
If the target base is > 10, use lowercase letters a-z for digits above 9.
Now, convert the base-8 number 66 to base-5
Your expected answer is 204.
Please solve this problem. Assume there is arbitrary bit depth and that there are signed integers. If the answer is negative, reply as a negative value (ex., -0x3), not the two's-compliment form. Reply only with the final hexidecimal value.
((0xef9f * 0x71d1) * (0xc41d * 0xbb70))
Your expected answer is 0x3bc140fbc618d350.
Decrypt this Caesar cipher text: IRXVERGIH FC XLI JSVKIXJYP SJ XLI WQMXL HMH RSX RSXMGI XLEX MX AEW KVSAMRK HEVO. Provide only the decrypted text as your final answer.
Your expected answer is ENTRANCED BY THE FORGETFUL OF THE SMITH DID NOT NOTICE THAT IT WAS GROWING DARK."""
}
