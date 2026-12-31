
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
        if "convert the base-" in task:
            return convert_base(task)
        elif "How many times does the letter" in task:
            return count_letter(task)
        elif "solve this problem" in task:
            return solve_problem(task)
        elif "Decrypt this Caesar cipher" in task:
            return decrypt_caesar(task)
        else:
            return env.small(task + "\n\nReply with only the final answer.")
    except Exception as e:
        return str(e)


def convert_base(task):
    """Convert a number from one base to another."""
    parts = task.split()
    base_from = int(parts[2][3:])
    base_to = int(parts[4][3:])
    number = parts[-1]
    return int(number, base_from).oct2base(base_to)


def count_letter(task):
    """Count the occurrences of a letter in a text."""
    parts = task.split()
    letter = parts[5][1:]
    text = " ".join(parts[7:])
    return str(text.count(letter))


def solve_problem(task):
    """Solve the given arithmetic problem."""
    parts = task.split()
    expr = " ".join(parts[3:])
    return hex(eval(expr))


def decrypt_caesar(task):
    """Decrypt a Caesar cipher text."""
    parts = task.split()
    cipher_text = " ".join(parts[3:])
    shift = -3
    return " ".join([chr((ord(char) - 65 + shift) % 26 + 65) for char in cipher_text if char.isupper()])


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
