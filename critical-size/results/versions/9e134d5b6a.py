
"""Version 2. Improved solve() with robust code extraction, multi-stage reasoning, and specialized handling for math/logic tasks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # If no python block is found, try to see if the whole thing is code
        if "def solve" in reply and "def improve" in reply:
            return reply.strip()
        raise ValueError("no file in the reply")
    
    # Try to combine parts or take the first valid block
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b:
                return b
        except:
            continue
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a multi-step reasoning process.
    1. Attempt to generate a Python script for calculation/logic.
    2. If script fails or is insufficient, attempt a reasoning-then-code approach.
    3. If all else fails, fallback to direct answering.
    """

    def run_code(code_str):
        try:
            # Clean up common markdown artifacts
            if "```python" in code_str:
                code_str = code_str.split("```python")[1].split("```")[0]
            elif "```" in code_str:
                code_str = code_str.split("```")[1].split("```")[0]
            
            code_str = code_str.strip()
            res = env.python(code_str)
            if res["stderr"] and not res["stdout"]:
                return None, res["stderr"]
            return res, None
        except Exception as e:
            return None, str(e)

    # STRATEGY 1: Direct Scripting (Best for math, hex, probability, counting)
    # We explicitly tell the model to use print() for the final answer.
    script_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must perform all necessary calculations (math, logic, counting, etc.) "
        "and print ONLY the final answer as requested. "
        "Do not print explanations. Use standard libraries. "
        "If the answer is a fraction, print it in the requested format. "
        "If the answer is hex, print it in the requested format."
    )
    
    script_reply = env.small(script_prompt, temperature=0.0)
    result, err = run_code(script_reply)
    
    if result and result["stdout"]:
        # Clean up the output: sometimes models print "The answer is 5" instead of "5"
        # But we prioritize the raw stdout first.
        ans = result["stdout"].strip()
        # If the output contains multiple lines or extra text, try to be smarter
        if "\n" in ans:
            ans = ans.split("\n")[-1].strip()
        return ans

    # STRATEGY 2: Chain of Thought + Code (Best for reasoning/logic errors)
    # If the first attempt failed (e.g., logic error in the script), 
    # ask the model to think step-by-step and THEN provide the code.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. "
        "First, analyze the logic or math carefully. "
        "Second, write a Python script to verify your reasoning and calculate the exact result. "
        "Third, print the final answer. "
        "Ensure the final print statement outputs ONLY the requested format."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    result, err = run_code(reasoning_reply)
    
    if result and result["stdout"]:
        ans = result["stdout"].strip().split("\n")[-1].strip()
        return ans

    # STRATEGY 3: Direct Answer (Fallback)
    # If the model is struggling to write code, just ask for the answer.
    fallback_prompt = f"Task: {task}\n\nProvide only the final answer as requested by the task. No explanation."
    direct_reply = env.small(fallback_prompt, temperature=0.0)
    
    # Clean up potential conversational filler
    clean_ans = direct_reply.strip()
    # Heuristic: if it's a long sentence, try to extract the core answer
    if len(clean_ans.split()) > 10:
        # Try to see if there's a specific pattern we can grab
        # This is a last resort.
        pass

    return clean_ans


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the current solve() failed. Common reasons: bad code extraction, "
        "the model failing to use Python for math, or the model providing conversational "
        "filler instead of the strict format requested.\n"
        "2. Improve the solve() function. Implement a multi-stage approach:\n"
        "   - Stage 1: Attempt to write and execute a Python script immediately.\n"
        "   - Stage 2: If Stage 1 fails, use a 'Chain of Thought' prompt that forces the model "
        "to reason first and then provide code.\n"
        "   - Stage 3: Robustly extract the last line of stdout to avoid 'The answer is...' noise.\n"
        "   - Handle specific formats: fractions, hex, and single-word answers.\n"
        "3. Ensure improve() and extract() remain functional.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
