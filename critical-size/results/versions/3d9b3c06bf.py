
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

import re
import random

def generate_answer(task, env):
    if "decrypt" in task:
        # Find the shift value
        words = task.split()
        for i, word in enumerate(words):
            if word.isdigit():
                shift = int(word)
                break
        # Decrypt the text
        text = "OZXY XYZID DTZWXJQK FX DTZ QNAJ KWTR IFD YT RD IJFW QFXY"
        decrypted_text = ""
        for char in text:
            if char.isalpha():
                ascii_offset = 65 if char.isupper() else 97
                decrypted_char = chr((ord(char) - ascii_offset - shift) % 26 + ascii_offset)
                decrypted_text += decrypted_char
            else:
                decrypted_text += char
        return decrypted_text
    elif "add" in task:
        # Find the numbers
        words = task.split()
        num1 = int(words[0])
        num2 = int(words[2])
        # Calculate the result
        result = num1 + num2
        return str(result)
    else:
        # Reverse the list of words
        words = task.split(", ")
        reversed_words = " ".join(reversed(words))
        return reversed_words

def main():
    env = env.doc.split("\n\n")
    env = env[1]
    report = {"score": 0, "results": []}
    source = """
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

    for _ in range(10):
        task = random.choice([
            "Spell this word backward (example: sun -> nus): unplanked",
            "Decrypt this Caesar cipher text: OZXY XYZID DTZWXJQK FX DTZ QNAJ KWTR IFD YT RD IJFW QFXY. Provide only the decrypted text as your final answer.",
            "Isabella is trying to decide whether to do her taxes herself or hire an accountant. If she does it herself, she'll be able to do 10 fewer hours of contract work, losing £96/hour in missed income. The accountant charges £60. How much more money will she have if she hires the accountant? Give the result as your final answer. Do not include units.",
            "Solve the following problem. Provide you answer as a comma-separated list of words with a space after the comma. Reverse this list of words: collection, true, innumerable, on, Literary, firmly, opposite, may. Expected answer: may, opposite, firmly, Literary, on, innumerable, true, collection."
        ])
        expected_answer = generate_answer(task, env)
        answer = solve(task, env)
        report["score"] += (expected_answer == answer) / 10
        report["results"].append({"task": task, "expected": expected_answer, "got": answer, "correct": expected_answer == answer, "error": f"Expected {expected_answer}, got {answer}"})
    print("Trial report:")
    print(report)

if __name__ == "__main__":
    main()
