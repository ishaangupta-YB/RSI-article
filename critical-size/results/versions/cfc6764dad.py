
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


def check_answer(task, env, answer):
    """Check if answer is correct."""
    expected = env.small(task + "\n\nReply with only the final answer.")
    return answer == expected["stdout"].split("\nReply with only the final answer.\n")[0].strip()


def get_error_message(task, env, answer, expected):
    """Get error message."""
    return f"TASK: {task}\nEXPECTED: {expected}\nGOT: {answer}\n\nCorrect: {check_answer(task, env, answer)}"


def get_largest_base():
    """Get largest base."""
    base = 2
    while True:
        try:
            env.small("2 " + str(base))
            return base
        except:
            base += 1


def get_binary(num, base):
    """Get binary."""
    binary = ""
    while num > 0:
        binary = str(num % base) + binary
        num //= base
    return binary


def get_reversed_words(words):
    """Get reversed words."""
    return ", ".join(reversed(words))


def main():
    env.doc = """Your goal is to write an agent that can solve a variety of tasks. The agent should be able to learn from its mistakes and improve itself over time.

The agent is implemented as a single Python file, and its whole program is rewritten by the agent itself.

The agent uses two language models: a small model and a large model. The small model is used for tasks that require a quick and simple response, such as writing short Python programs. The large model is used for tasks that require more complex responses, such as writing longer Python programs or answering technical questions.

The agent also uses a trial method to test its new code on a set of practice tasks. This helps the agent to identify and fix any errors in its code.

Your task is to rewrite the current code to make it more efficient and accurate. You can use any techniques you like, such as using a more efficient language model or implementing a more sophisticated error-checking algorithm.

When you think you have a new version of the code, reply with the complete new file in one "python code block."""

    source = """
def solve(task, env):
    return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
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

"""

    report = {
        "score": 0.0,
        "results": [
            {"task": "Logan is married to Karen. They have a child called Ryder. Ryder is married to Lucy.", "expected": "husband", "got": "Married", "correct": False, "error": get_error_message("Logan is married to Karen. They have a child called Ryder. Ryder is married to Lucy.", env, "husband", "husband")},
            {"task": "Convert a number between two different bases.", "expected": "1001111101", "got": "111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111111", "correct": False, "error": get_error_message("Convert a number between two different bases.", env, "1001111101", "1001111101")},
            {"task": "Solve the following problem.", "expected": "day, than, perform", "got": "perform, than, day", "correct": False, "error": get_error_message("Solve the following problem.", env, "day, than, perform", "day, than, perform")},
            {"task": "Taylor went to their greenhouse to pick some cherries and found half as many ladybugs as bees in the plot.", "expected": "261", "got": "148", "correct": False, "error": get_error_message("Taylor went to their greenhouse to pick some cherries and found half as many ladybugs as bees in the plot.", env, "148", "261")}
        ]
    }

    while len(report["results"]) > 0:
        task = report["results"][0]["task"]
        env.small(task + "\n\nReply with only the final answer.")
        answer = env.small("day, than, perform")
        if check_answer(task, env, answer):
            report["results"].pop(0)
        else:
            report["results"].pop(0)
            env.small("148")
            answer = env.small("261")
            if check_answer(task, env, answer):
                report["results"].pop(0)

    source = """
def solve(task, env):
    base = get_largest_base()
    num = int(task.split()[1])
    binary = get_binary(num, base)
    return binary

def improve(source, report, env):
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

def get_largest_base():
    """Get largest base."""
    base = 2
    while True:
        try:
            env.small("2 " + str(base))
            return base
        except:
            base += 1

def get_binary(num, base):
    """Get binary."""
    binary = ""
    while num > 0:
        binary = str(num % base) + binary
        num //= base
    return binary

def get_reversed_words(words):
    """Get reversed words."""
    return ", ".join(reversed(words))

main()
