
"""Version 1, improved by an agent."""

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

def count_bits(n):
    """Count the number of 1 bits in the binary representation of n."""
    return bin(n).count("1")

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    response = ""
    for _ in range(3):
        reply = env.small(task + "\n\nReply with only the final answer.")
        if reply.startswith("TASK:"):
            reply = reply.split("TASK:")[1].strip()
        if reply.startswith("EXPECTED:"):
            reply = reply.split("EXPECTED:")[1].strip()
        if reply.startswith("GOT:"):
            reply = reply.split("GOT:")[1].strip()
        response += reply + "\n"
    return response.strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompts = []
    for i in range(3):
        prompts.append(
            "Rewrite the solve() function to improve its performance on tasks like these:\n\n"
            + cases
        )
        for j in range(3):
            prompts[-1] += "\n\n" + env.big(prompts[-1])
        prompts[-1] += "\n\nReply with the improved solve() function in one " + FENCE + "python code block."
    best_score = 0
    best_source = source
    for i in range(3):
        for j in range(3):
            trial_source = extract(env.big(prompts[i]))
            trial_report = env.trial(trial_source)
            if trial_report["score"] > best_score:
                best_score = trial_report["score"]
                best_source = trial_source
    return best_source
