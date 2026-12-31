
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
    if "probability" in task or "coin flips" in task:
        # Use combinatorics to solve probability tasks
        num_flips, num_heads = map(int, task.split()[-2:])
        return str(binomial(num_flips, num_heads) * (0.5 ** num_heads) * (0.5 ** (num_flips - num_heads)))

    elif "convert" in task or "bases" in task:
        # Use built-in functions to convert between bases
        number, from_base, to_base = task.split()[-3:]
        return oct(int(number, int(from_base)))[2:]

    elif "binary string" in task or "alternating" in task:
        # Use greedy algorithm to find minimum swaps for alternating binary strings
        binary_str = task.split()[-1]
        swaps = 0
        prev_char = binary_str[0]
        for char in binary_str:
            if char != prev_char:
                swaps += 1
            prev_char = char
        return str(swaps)

    else:
        # Default to using the small model for other tasks
        return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    # Generate diverse prompts for self-improvement
    prompts = [
        (
            f"You got the following tasks wrong:\n\n{cases}\n\n"
            f"Improve your solution for the tasks above by considering different approaches, such as using built-in functions, "
            f"applying algorithms, or breaking down the problem into smaller parts. Keep both `solve()` and `improve()` functions "
            f"and their arguments. Your current file:\n\n{source}\n\nReply with the complete new file in one {FENCE}python code block."
        ),
        (
            f"Revise your strategy for handling tasks that involve probability, base conversions, and binary strings. You "
            f"failed to address these tasks correctly:\n\n{cases}\n\nUpdate your `solve()` function to better handle these types "
            f"of problems while keeping your existing code intact. Your current file:\n\n{source}\n\nReply with the complete new file "
            f"in one {FENCE}python code block."
        ),
        (
            f"Evaluate your performance on the given tasks and identify areas for improvement. You struggled with the following "
            f"tasks:\n\n{cases}\n\nRefactor your code to enhance your problem-solving capabilities and maintain both `solve()` and "
            f"`improve()` functions. Your current file:\n\n{source}\n\nReply with the complete new file in one {FENCE}python code block."
        ),
    ]

    # Use the large model to generate an improved version of the agent
    for i, prompt in enumerate(prompts):
        try:
            return extract(env.big(prompt))
        except ValueError:
            if i == len(prompts) - 1:
                raise
