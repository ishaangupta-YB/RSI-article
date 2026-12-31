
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


def get_python_answer(task, env):
    """Run a Python task and get the answer."""
    try:
        code = env.python(f"import io\nimport sys\ntry:\n    from io import StringIO\n    sys.stdin = StringIO('{task}\n    sys.stdout = StringIO()\n    print('Reply with only the final answer.')\n    input()\n    print(''.join(sys.stdout.getvalue().splitlines()[1:]))\nexcept Exception as e:\n    return str(e)\n", stdin="")
        return code["stdout"]
    except Exception as e:
        return str(e)


def get_big_answer(prompt, env):
    """Run a big model prompt and get the answer."""
    try:
        code = env.big(prompt)
        return code
    except Exception as e:
        return str(e)


def get_env_answer(task, env):
    """Run an environment task and get the answer."""
    try:
        code = env.small(task + "\n\nReply with only the final answer.")
        return code
    except Exception as e:
        return str(e)


def main():
    env = env  # You can change this to env.trial() if you want to try different versions
    report = {"score": 0, "results": []}
    while True:
        task = input("Enter a task (or 'quit' to finish): ")
        if task == "quit":
            break
        answer = get_env_answer(task, env)
        expected_answer = input(f"Expected answer: ")
        report["results"].append({"task": task, "expected": expected_answer, "got": answer, "correct": expected_answer == answer, "error": f"Expected {expected_answer} but got {answer}"})
        if not report["correct"]:
            report["score"] -= 1 / len(report["results"])
        print(f"YOUR SCORE: {report['score']:.3f}\n")
        if report["score"] < 0.01:
            break
    source = improve(source, report, env)
    print(f"YOUR NEW FILE:\n{source}")
    print(f"YOUR SCORE: {report['score']}")


if __name__ == "__main__":
    main()
