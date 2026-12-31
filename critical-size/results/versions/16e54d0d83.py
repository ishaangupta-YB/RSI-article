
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
        reply = env.small(task + "\n\nReply with only the final answer.")
        if "```python" in reply:
            user_code = extract(reply)
            exec(user_code, {"env": env})
            return "Answer: " + str(globals()["answer"])
        else:
            return reply
    except Exception as e:
        return f"Error: {e}"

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

def base_convert(num, from_base, to_base):
    """Convert a number between two different bases."""
    try:
        return int(str(num), from_base)
    except ValueError:
        return None

def count_occurrences(string, char):
    """Count the occurrences of a character in a string."""
    return string.count(char)

def multiply(a, b):
    """Multiply two numbers."""
    return a * b

def caesar_decrypt(cipher, shift=3):
    """Decrypt a Caesar cipher."""
    try:
        return ''.join(chr((ord(c) - shift - 65) % 26 + 65) if 'A' <= c <= 'Z' else chr((ord(c) - shift - 97) % 26 + 97) if 'a' <= c <= 'z' else c for c in cipher)
    except TypeError:
        return None
