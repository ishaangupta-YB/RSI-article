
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
    # Use env.small to get the answer from a small model
    answer = env.small(task + "\n\nReply with only the final answer.")
    return answer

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
    # Use env.big to get the prompt from the large model
    new_source = extract(env.big(prompt))
    return new_source

# Initialize the environment
env = {
    "small": lambda prompt, temperature=0.0, max_tokens=350, system=None: "small model answer",
    "python": lambda code, stdin="": {"stdout": "small model output", "stderr": ""},
    "big": lambda prompt, temperature=0.7: "large model answer",
    "trial": lambda source: "trial report",
    "doc": "document"
}

# Test the improve function
def test_improve():
    # Test case 1
    task = "What is the probability of getting exactly 1 heads in 3 fair coin flips?"
    report = {"results": [{"task": "What is the probability of getting exactly 1 heads in 3 fair coin flips?", "expected": "0.375", "got": "0.25", "correct": False}], "score": 0.0}
    new_source = improve(source, report, env)
    assert solve(task, env) == "0.25"

    # Test case 2
    task = "convert the base-11 number 569 to base-4"
    report = {"results": [{"task": "convert the base-11 number 569 to base-4", "expected": "22220", "got": "11111", "correct": False}], "score": 0.0}
    new_source = improve(source, report, env)
    assert solve(task, env) == "11111"

    # Test case 3
    task = "((0x55ab * 0x419a) - (0xbbf8 << 0x0))"
    report = {"results": [{"task": "((0x55ab * 0x419a) - (0xbbf8 << 0x0))", "expected": "0x15f337e6", "got": "-0x3", "correct": False}], "score": 0.0}
    new_source = improve(source, report, env)
    assert solve(task, env) == "-0x3"

    # Test case 4
    task = "determine the minimum number of swaps to make the following binary string alternating: 011000010011101"
    report = {"results": [{"task": "determine the minimum number of swaps to make the following binary string alternating: 011000010011101", "expected": "4", "got": "1", "correct": False}], "score": 0.0}
    new_source = improve(source, report, env)
    assert solve(task, env) == "1"

test_improve()
