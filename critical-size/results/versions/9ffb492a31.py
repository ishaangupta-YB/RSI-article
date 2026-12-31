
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
        return env.python(task + "\n\nprint(" + task + ")", stdin="from math import *")
    except:
        try:
            return env.python(task + "\n\nprint(" + task + ")", stdin="import random")
        except:
            try:
                return env.python(task + "\n\nprint(" + task + ")", stdin="import string")
            except:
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
    new_source = extract(env.big(prompt))
    # Only change the solve function if the score is low
    if report["score"] < 0.5:
        new_source = new_source.replace("solve(task, env):\n    return env.small(task + \n\nReply with only the final answer.\"\n", "solve(task, env):\n    try:\n        return env.python(task + \n\nprint(" + task + ")", stdin="from math import *")\n    except:\n        try:\n            return env.python(task + \n\nprint(" + task + ")", stdin="import random")\n    except:\n        try:\n            return env.python(task + \n\nprint(" + task + ")", stdin="import string")\n    except:\n        return env.small(task + \n\nReply with only the final answer.")
    # Only change the improve function if the score is low
    if report["score"] < 0.5:
        new_source = new_source.replace("improve(source, report, env):\n    wrong = [r for r in report[\"results\"] if not r[\"correct\"]][:4]\n    cases = \"\\n\\n\".join(\"TASK: \" + r[\"task\"] + \"\\nEXPECTED: \" + r[\"expected\"] + \"\\nGOT: \" + r[\"got\"] for r in wrong)\n    prompt = (",
                                       "improve(source, report, env):\n    wrong = [r for r in report[\"results\"] if not r[\"correct\"]][:4]\n    cases = \"\\n\\n\".join(\"TASK: \" + r[\"task\"] + \"\\nEXPECTED: \" + r[\"expected\"] + \"\\nGOT: \" + r[\"got\"] for r in wrong)\n    if report[\"score\"] < 0.5:\n        prompt += \"\n\nThe current solve function is very simple and doesn't handle many cases. Here's a more complex version that should do better.\"\n    prompt += \"\n\n\" + env.doc + \"\n\nYOUR CURRENT FILE:\\n\" + source + \"\n\nYOUR SCORE: \" + str(report[\"score\"] + \"\\n\\nSOME TASKS YOU GOT WRONG:\\n\" + cases + \"\\n\\nReply with the complete new file in one \" + FENCE + \"python code block.\"\n    return extract(env.big(prompt))")
    return new_source
