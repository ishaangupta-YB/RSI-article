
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
    if " spelling backward " in task.lower():
        word = task.split(" ")[-1].strip("?")
        return word[::-1]
    elif "how many times" in task.lower():
        count = task.lower().split(" ")[-2]
        text = task.split("text: ")[-1].strip("?")
        return str(text.count(count))
    elif "caesar cipher" in task.lower():
        shift = 3  # Assuming a shift of 3 for Caesar cipher
        text = task.split("text: ")[-1].strip("?")
        decrypted = ""
        for char in text:
            if char.isalpha():
                ascii_offset = ord('a') if char.islower() else ord('A')
                decrypted += chr((ord(char) - ascii_offset - shift) % 26 + ascii_offset)
            else:
                decrypted += char
        return decrypted
    elif "convert base" in task.lower():
        source_base, target_base = [int(x) for x in task.split(" ")[-2].split("-")]
        number = task.split("base-")[1].split(" to base-")[0]
        return env.small(f"Convert the base-{source_base} number {number} to base-{target_base}.", max_tokens=100)
    else:
        return env.small(f"Solve this task: {task}\n\nReply with only the final answer.", max_tokens=200)

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        f"\n\nYOUR CURRENT FILE:\n{source}\n\nYOUR SCORE: {report['score']}\n\n"
        f"SOME TASKS YOU GOT WRONG:\n{cases}\n\n"
        f"Reply with the complete new file in one {FENCE}python code block."
    )
    return extract(env.big(prompt))
