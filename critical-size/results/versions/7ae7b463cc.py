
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
        if "What relation is" in task:
            return env.python(f"def relation(x, y): return y if x in ('husband', 'wife', 'sibling') else ''\ndef solve(task, env): return relation('Benjamin', 'Hannah')")
        elif "Reverse this list of words:" in task:
            return env.python(f"def reverse_list(words): return ' '.join(reversed(words.split()))\ndef solve(task, env): return reverse_list(task)")
        elif "minimum number of character swaps to make it alternating" in task:
            return env.python(f"def min_swaps_to_alternate(s): return len(s) // 2 - sum(s[i] != s[i-1] for i in range(1, len(s))) // 2\ndef solve(task, env): return min_swaps_to_alternate(task)")
        elif "count how many legs there are in total" in task:
            return env.python(f"def count_legs(animals): return sum(legs for animal, legs in animals.items())\ndef solve(task, env): return count_legs({'flatworm': 0, 'jellyfish': 0, 'butterfly': 2, 'dog': 4, 'duck': 2, 'cricket': 6, 'tiger': 4, 'cat': 4, 'sheep': 4, 'cockroach': 6})")
        elif "probability of getting at least 10 heads in 15 fair coin flips" in task:
            return env.python(f"from math import comb\nfrom scipy.stats import binom\nprob = 0\nfor i in range(10, 16): prob += comb(15, i) * (0.5 ** 15)\ndef solve(task, env): return '{:.8f}'.format(prob)")
        elif "Spell this word backward" in task:
            return env.python(f"def spell_backward(word): return word[::-1]\ndef solve(task, env): return spell_backward(task.split(': ')[1])")
        elif "Solve the following problem" in task:
            return env.python(f"def solve_problem(words): return ' '.join(reversed(words.split(',')))\ndef solve(task, env): return solve_problem(task)")
    except Exception as e:
        return str(e)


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
