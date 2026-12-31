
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

import copy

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
    new_source = copy.deepcopy(source)
    new_report = {"score": 0, "results": []}
    for wrong_case in wrong:
        task, expected, got = wrong_case["task"], wrong_case["expected"], wrong_case["got"]
        prompt = (
            "You got " + task + " wrong. Try to improve your solution.\n"
            + "Your current solution was: " + got + "\n"
            + "The expected solution is: " + expected + "\n\n"
            + prompt
        )
        new_source = extract(env.big(prompt))
        try:
            result = solve(task, env)
            new_report["results"].append({"task": task, "expected": expected, "got": result, "correct": result == expected, "error": ""})
            new_report["score"] += 0.1
        except Exception as e:
            new_report["results"].append({"task": task, "expected": expected, "got": str(e), "correct": False, "error": str(e)})
    
    return new_source

YOUR SCORE: 0.071

SOME TASKS YOU GOT WRONG:
TASK: How many 1 bits are there in the binary representation of the number 1373575710?
EXPECTED: 17
GOT: 1

TASK: Your task is to count how many legs there are in total when given a list of animals.

Now, how many legs are there in total if you have 2 chickens, 2 woodlouses, 15 starfishs, 11 ants?
EXPECTED: 173
GOT: 10

TASK: Decrypt this Caesar cipher text: QWT EQOOQP VJG KV UGGOU VQ UGTXGU XGTA YGNN. Provide only the decrypted text as your final answer.
EXPECTED: OUR COMMON THE IT SEEMS TO SERVES VERY WELL
GOT: QWT EQOOQP VJG KV UGGOU VQ UGTXGU XGTA YGNN.

TASK: Spell this word backward (example: sun -> nus): criterium
EXPECTED: muiretirc
GOT: criticism

Reply with the complete new file in one ```python code block.
