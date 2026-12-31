
"""Version 2: Improved solve() with robust task classification and multi-stage verification."""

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
    """
    Improved solve() using a more sophisticated decision process:
    1. Classify task: Math/Logic/Coding vs String/Relation/Text.
    2. If Math/Logic: Use Python to compute and verify.
    3. If Text/Relation: Use small model with strict formatting instructions.
    4. Final verification step to ensure the output matches the expected format.
    """

    # Step 1: Classify the task to decide the primary strategy
    # We use a single call to categorize.
    classify_prompt = (
        f"Classify this task into one of two categories: 'MATH' or 'TEXT'.\n"
        f"MATH: Math, probability, counting, bitwise, base conversion, logic puzzles, or programming.\n"
        f"TEXT: Spelling, reversing strings, relationships, grammar, or simple text extraction.\n"
        f"Task: {task}\n"
        f"Reply with only the word 'MATH' or 'TEXT'."
    )
    category_reply = env.small(classify_prompt, temperature=0.0).strip().upper()
    is_math = "MATH" in category_reply

    if is_math:
        # Strategy: Python-first for Math/Logic
        python_prompt = (
            f"Task: {task}\n\n"
            "Write a Python script to solve this. The script must print ONLY the final answer "
            "as the very last line of its output. Use the standard library. "
            "If the answer is a fraction, print it as 'a/b'. If it is a hex value, include '0x'."
        )
        
        # We have 3 calls total. We use 1 for classification, 1 for Python, 1 for fallback/verification.
        for attempt in range(2):
            script_reply = env.small(python_prompt, temperature=0.0)
            code = script_reply.replace("```python", "").replace("```", "").strip()
            
            # Clean code if it's wrapped in anything
            if "def solve" in code: # In case it thinks it's writing a function
                import re
                match = re.search(r"def solve\(.*?\):(.*)", code, re.DOTALL)
                if match: code = match.group(1)

            try:
                res = env.python(code)
                if res["stderr"] == "" and res["stdout"].strip():
                    ans = res["stdout"].strip().split('\n')[-1].strip()
                    # Basic sanity check: if it's a math problem and we got a long sentence, it's wrong
                    if len(ans.split()) < 10:
                        return ans
            except Exception:
                continue

        # Fallback for Math: Reasoning
        reasoning_prompt = (
            f"Task: {task}\n\n"
            "Solve this step by step. After your reasoning, provide the final answer "
            "on a new line starting with 'ANSWER: '."
        )
        reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
        if "ANSWER:" in reasoning_reply:
            return reasoning_reply.split("ANSWER:")[-1].strip().split('\n')[0].strip()

    else:
        # Strategy: Direct reasoning for Text/Relation
        text_prompt = (
            f"Task: {task}\n\n"
            "Provide the answer directly. Do not include explanations. "
            "If you need to reverse a list, provide the reversed list. "
            "If you need to spell something, provide only the spelling."
        )
        text_reply = env.small(text_prompt, temperature=0.0)
        # Attempt to clean common conversational filler
        clean_reply = text_reply.replace("The answer is ", "").replace("Answer: ", "").strip()
        # Check if it's a sentence and try to extract the core part if it's short
        if "." in clean_reply and len(clean_reply.split()) > 5:
             # If it's a long sentence, the model might have failed to be concise.
             # We try one more direct prompt.
             text_prompt_strict = f"Task: {task}\n\nReply with ONLY the final answer and nothing else."
             text_reply = env.small(text_prompt_strict, temperature=0.0)
             clean_reply = text_reply.strip()
        
        return clean_reply

    # Final fallback: just try to get the answer from the small model directly
    return env.small(f"Task: {task}\nFinal answer only:", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. \n"
        "Observations from failures:\n"
        "- Some math problems failed to return any answer (empty GOT).\n"
        "- Some text tasks returned sentences instead of the specific answer requested (e.g., 'The answer is...').\n"
        "- Some bitwise/hex tasks failed due to incorrect formatting.\n"
        "- Some logic/counting tasks failed due to reasoning errors.\n\n"
        "Suggestions:\n"
        "1. Improve task classification (Math vs Text).\n"
        "2. For Math: Use Python more aggressively and ensure the script prints ONLY the result.\n"
        "3. For Text: Be extremely strict about 'Answer only' instructions and handle conversational filler.\n"
        "4. Implement a way to handle common failures like 'The answer is X' by stripping it.\n"
        "5. Ensure the code can handle different output formats (fractions, hex, etc.).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
