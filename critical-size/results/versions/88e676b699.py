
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
        responses = []
        prompt = task + "\n\nReply with the solution in the following format:\n- For reversing a list of words: ' ' joined list\n- For counting occurrences of a letter: integer\n- For converting bases: string\n- For finding minimum swaps in a binary string: integer\n"
        for _ in range(3):
            response = env.small(prompt, max_tokens=100)
            response = response.split("\n")[0]  # Take the first line of the response
            responses.append(response)
            if any(" " in response for response in responses) and len(set(responses)) == 1:
                break
        return response
    except Exception as e:
        return str(e)

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        f"You are an agent tasked with improving itself. Your entire program is within this Python file. Enhance the 'solve()' function to solve more tasks correctly.\n\n"
        f"The next version of you will encounter tasks you haven't seen before, so improve your general approach.\n\n"
        f"You can also modify the 'improve()' function, which creates the subsequent version. Maintain both functions and their arguments.\n\n"
        f"{env.doc}\n\nYOUR CURRENT FILE:\n{source}\n\nYOUR SCORE: {report['score']}\n\nSOME TASKS YOU GOT WRONG:\n{cases}\n\n"
        f"Reply with the complete new file in one {FENCE}python code block."
    )
    return extract(env.big(prompt))
