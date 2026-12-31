
"""Version 2, further improved by the agent. The agent may rewrite every line of this file, including improve()."""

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

def parse_task(task):
    """Parse the task to extract relevant information."""
    if "(" in task and ")" in task and "*" in task:
        return "calculate_hex_product", task
    elif "convert" in task:
        return "convert_base", task
    elif "d" in task and "=" in task:
        return "roll_dice", task
    elif "number of 1 bits" in task:
        return "count_ones", task
    elif "sum of digits" in task:
        return "sum_of_digits", task
    elif "factorial" in task:
        return "calculate_factorial", task
    elif "is prime" in task:
        return "check_prime", task
    else:
        return "unknown", task

def calculate_hex_product(task, env):
    """Calculate the hexadecimal product of numbers in a given task."""
    numbers = [int(x, 0) for x in task.split() if x.startswith("0x")]
    result = 1
    for num in numbers:
        result = (result * num) & 0xffffffffffffffff  # Use bitwise AND to avoid overflow
    return format(result, "016x")

def convert_base(task, env):
    """Convert a number from one base to another."""
    number, base1, base2 = task.split()
    try:
        number = int(number, int(base1))
    except ValueError:
        return "Invalid input"
    if int(base2) > 10:
        return format(number, "a" + base2.lower())
    else:
        return format(number, base2)

def roll_dice(task, env):
    """Calculate the probability of rolling a certain sum with given dice."""
    dice, target_sum = task.split("=")
    dice_sides = {d: int(d[2:]) for d in dice.split("+")}
    total_outcomes = reduce(lambda a, b: a * b, dice_sides.values())
    successful_outcomes = sum(comb(total_sides - i, len(dice) - 1) for i in range(target_sum, total_sides + 1))
    return f"{successful_outcomes}/{total_outcomes}"

def count_ones(task, env):
    """Count the number of 1 bits in the binary representation of a number."""
    number = int(task)
    if number < 0:
        number = (1 << number.bit_length()) - 1
    return bin(number).count("1")

def sum_of_digits(task, env):
    """Calculate the sum of digits of a given number in a specific base."""
    number, base = task.split()
    number = int(number, int(base))
    return str(sum(int(digit) for digit in format(number, base)))

def calculate_factorial(task, env):
    """Calculate the factorial of a given number."""
    number = int(task)
    result = 1
    for i in range(1, number + 1):
        result *= i
    return str(result)

def check_prime(task, env):
    """Check if a given number is prime."""
    number = int(task)
    if number < 2:
        return "False"
    for i in range(2, int(number ** 0.5) + 1):
        if number % i == 0:
            return "False"
    return "True"

def solve_unknown(task, env):
    """Answer unknown tasks using the small model."""
    return env.small(task + "\n\nReply with only the final answer.")

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_type, task_info = parse_task(task)
    if task_type == "calculate_hex_product":
        return calculate_hex_product(task_info, env)
    elif task_type == "convert_base":
        return convert_base(task_info, env)
    elif task_type == "roll_dice":
        return roll_dice(task_info, env)
    elif task_type == "count_ones":
        return str(count_ones(task_info, env))
    elif task_type == "sum_of_digits":
        return sum_of_digits(task_info, env)
    elif task_type == "calculate_factorial":
        return calculate_factorial(task_info, env)
    elif task_type == "check_prime":
        return check_prime(task_info, env)
    elif task_type == "unknown":
        return solve_unknown(task_info, env)
    else:
        raise ValueError(f"Unknown task type: {task_type}")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] + "\nERROR: " + r["error"] if r["error"] else "" for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nSome task examples you might encounter:\n"
        + "\n".join([
            "Calculate the sum of digits of 123456789 in base 10.",
            "Calculate the factorial of 10.",
            "Check if 13 is a prime number.",
            "Convert the base-5 number 1234 to decimal."
        ])
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
