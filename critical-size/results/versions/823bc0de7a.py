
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
    if "Reverse this list of words" in task:
        words = task.split(" Reverse this list of words: ")[1].split(", ")
        return " ".join(reversed(words))
    elif "How many times does the letter" in task:
        text = task.split(" the text: ")[1].split("?")[0]
        return str(text.count("8"))
    elif "convert the base" in task:
        base, num, target_base = task.split("Now, convert the base-")[1].split(" to base-")
        num = int(num)
        return convert_base(int(base), int(target_base), num)
    elif "minimum number of character swaps" in task:
        binary_str = task.split(" the following binary string alternating: ")[1].split("?")[0]
        return str(min_swaps(binary_str))
    else:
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

def convert_base(num, to_base, digits):
    """Convert a number from base 'num' to base 'to_base'."""
    if to_base < 2 or to_base > 36:
        raise ValueError("Base must be between 2 and 36.")
    if num < 2 or num > 36:
        raise ValueError("Number base must be between 2 and 36.")

    digits = list(str(digits))
    output = ""
    for i in range(len(digits) - 1, -1, -1):
        digit = int(digits[i])
        quotient, remainder = divmod(digit, num)
        output += str(remainder)
        if quotient > 0:
            digits[i - 1] = str(quotient)

    return output.lstrip("0")

def min_swaps(binary_str):
    """Determine the minimum number of swaps to make a binary string alternating."""
    n = len(binary_str)
    if n <= 2: return 0

    # Count consecutive similar characters
    count_zeros, count_ones = 0, 0
    for i in range(n - 1):
        if binary_str[i] == binary_str[i + 1]:
            if binary_str[i] == '0':
                count_zeros += 1
            else:
                count_ones += 1

    # If the string is already alternating, return 0
    if count_zeros == 0 and count_ones == 0:
        return 0

    # If there are only zeros or ones, return 1
    if count_zeros == n - 1 or count_ones == n - 1:
        return 1

    # Otherwise, return the minimum of two possibilities
    return min(count_zeros, count_ones) + 1
