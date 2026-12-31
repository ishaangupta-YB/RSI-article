
"""Version 1: improved solve() with task-type detection and small-model-assisted coding."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()

    # Try to detect task type and handle with targeted approach
    # 1. Word reversal / list manipulation
    if "reverse this list" in task_lower or "reverse the list" in task_lower:
        # Extract the list of words
        import re
        # Find the part after the last colon or after "words:"
        match = re.search(r'(?:words?|list)[:\s]+(.+?)(?:\n|$)', task, re.IGNORECASE)
        if match:
            words_str = match.group(1).strip()
            words = [w.strip().rstrip(',') for w in words_str.split(',')]
            words.reverse()
            return ', '.join(words)
        # Fallback: use small model
        return env.small(task + "\n\nReply with only the final answer, comma-separated.")

    # 2. Counting legs / arithmetic with known quantities
    if "how many legs" in task_lower or "legs" in task_lower:
        # Use small model to write a Python program to compute this
        prompt = (
            "Write a short Python program that computes the total number of legs given the following animal counts. "
            "Known legs: flatworm=0, jellyfish=0, butterfly=6, dog=4, duck=2, cricket=6, tiger=4, cat=4, sheep=4, cockroach=6, "
            "horse=4, cow=4, pig=4, sheep=4, goat=4, chicken=2, duck=2, goose=2, swan=2, penguin=2, "
            "spider=8, ant=6, bee=6, fly=6, beetle=6, snail=0, worm=0, fish=0, shark=0, whale=0, dolphin=0, "
            "bat=4, mouse=4, rat=4, rabbit=4, hamster=4, guinea_pig=4, ferret=4, weasel=4, "
            "elephant=4, rhino=4, hippo=4, giraffe=4, zebra=4, lion=4, bear=4, wolf=4, fox=4, "
            "snake=0, lizard=4, frog=4, toad=4, turtle=4, tortoise=4, "
            "mosquito=6, gnat=6, wasp=6, hornet=6, dragonfly=6, grasshopper=6, locust=6, "
            "crab=8, lobster=10, shrimp=10, prawn=10, squid=10, octopus=8, "
            "eagle=2, hawk=2, owl=2, parrot=2, pigeon=2, sparrow=2, robin=2, "
            "panda=4, koala=4, kangaroo=4, wombat=4, possum=4, "
            "camel=4, llama=4, alpaca=4, deer=4, antelope=4, "
            "crocodile=4, alligator=4, "
            "Here is the task: " + task +
            "\n\nPrint only the final numeric answer."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        # Extract the number from the reply
        import re
        numbers = re.findall(r'\d+', reply)
        if numbers:
            return numbers[-1]
        return reply.strip()

    # 3. Binary string alternating swaps
    if "alternating" in task_lower and "binary" in task_lower:
        import re
        match = re.search(r'([01]+)', task)
        if match:
            s = match.group(1)
            # Compute min swaps to make alternating
            # Two possible patterns: 0101... and 1010...
            def min_swaps(s, target_start):
                # target_start: 0 means pattern starts with '0', 1 means starts with '1'
                n = len(s)
                mismatches = 0
                for i in range(n):
                    expected = '0' if (i % 2 == target_start) else '1'
                    if s[i] != expected:
                        mismatches += 1
                # Each swap fixes 2 mismatches
                return mismatches // 2

            # Pattern starting with '0': at even indices should be '0', odd should be '1'
            # Pattern starting with '1': at even indices should be '1', odd should be '0'
            # Count zeros and ones
            zeros = s.count('0')
            ones = s.count('1')
            n = len(s)
            
            candidates = []
            # Pattern 0101...: positions 0,2,4... are '0', positions 1,3,5... are '1'
            # If n is even, need equal zeros and ones. If odd, need one more of the starting char.
            # For pattern starting with '0': expected zeros = (n+1)//2, expected ones = n//2
            # For pattern starting with '1': expected zeros = n//2, expected ones = (n+1)//2
            
            # Pattern starting with '0'
            if zeros == (n + 1) // 2 and ones == n // 2 or (n % 2 == 0 and zeros == n // 2 and ones == n // 2):
                # Check if this pattern is feasible
                pass
            
            # Simpler: just compute mismatches for both patterns
            # Pattern A: s[0]='0', s[1]='1', s[2]='0', ...
            mismatches_a = 0
            for i in range(n):
                expected = '0' if i % 2 == 0 else '1'
                if s[i] != expected:
                    mismatches_a += 1
            
            # Pattern B: s[0]='1', s[1]='0', s[2]='1', ...
            mismatches_b = 0
            for i in range(n):
                expected = '1' if i % 2 == 0 else '0'
                if s[i] != expected:
                    mismatches_b += 1
            
            # For a valid alternating string, mismatches must be even (each swap fixes 2)
            # And the count of 0s and 1s must match the target pattern's counts
            # Pattern A has (n+1)//2 zeros and n//2 ones
            # Pattern B has n//2 zeros and (n+1)//2 ones
            
            result = -1
            feasible = False
            if zeros == (n + 1) // 2 and ones == n // 2:
                if mismatches_a % 2 == 0:
                    result = min(result if result != -1 else float('inf'), mismatches_a // 2)
                    feasible = True
            if zeros == n // 2 and ones == (n + 1) // 2:
                if mismatches_b % 2 == 0:
                    val = mismatches_b // 2
                    if result == -1 or val < result:
                        result = val
                    feasible = True
            if n % 2 == 0:
                if zeros == n // 2 and ones == n // 2:
                    if mismatches_a % 2 == 0:
                        val = mismatches_a // 2
                        if result == -1 or val < result:
                            result = val
                        feasible = True
                    if mismatches_b % 2 == 0:
                        val = mismatches_b // 2
                        if result == -1 or val < result:
                            result = val
                        feasible = True
            
            if feasible:
                return str(result)
            else:
                return "-1"
        return env.small(task + "\n\nReply with only the final answer.")

    # 4. Family relations
    if "relation" in task_lower and ("married" in task_lower or "child" in task_lower or "parent" in task_lower):
        # Use small model to reason about family relations
        prompt = (
            "Carefully analyze the family relationships described below. "
            "Determine the exact relation asked. Be precise: distinguish between father, mother, father-in-law, mother-in-law, "
            "son, daughter, brother, sister, uncle, aunt, cousin, nephew, niece, grandparent, etc.\n\n"
            + task +
            "\n\nReply with only the single word answer."
        )
        return env.small(prompt, temperature=0.0, max_tokens=100).strip()

    # 5. General fallback: ask small model to write a Python program if it looks computational
    if any(kw in task_lower for kw in ["calculate", "compute", "solve", "determine", "find the", "what is", "how many"]):
        # Try to get a Python program from small model
        prompt = (
            "Write a short Python program that solves this problem. Print only the final answer.\n"
            + task +
            "\n\nWrite the code in a python code block."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        
        # Extract code from reply
        code = None
        parts = reply.split(FENCE + "python")
        if len(parts) > 1:
            code_part = parts[1].split(FENCE)[0]
            code = code_part.strip()
        
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    return stdout
            except Exception:
                pass
        
        # Fallback to direct answer
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 6. Default: ask small model directly
    return env.small(task + "\n\nReply with only the final answer.").strip()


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
        + "\n\nKey improvements to consider:\n"
        "- Use env.small to write Python programs for computational tasks, then run them with env.python.\n"
        "- For pattern-based tasks (word reversal, list manipulation), handle directly in code.\n"
        "- For arithmetic tasks, have the small model write code that computes the answer.\n"
        "- For relation/reasoning tasks, give the small model a clearer prompt.\n"
        "- Detect task type from keywords and route to the best strategy.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
