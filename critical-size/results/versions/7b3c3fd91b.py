
"""Version 3. Improved solve() using error-correction loops, robust extraction, and specialized reasoning paths."""

import re

FENCE = "`" * 3

def extract(reply):
    """Robustly extract Python code from a markdown response."""
    # Try to find the most complete python block
    blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if blocks:
        # If multiple blocks exist, try to find one that looks like a full program
        for b in reversed(blocks):
            if "def " in b or "print(" in b or "import " in b:
                return b.strip()
        return blocks[-1].strip()
    
    # Fallback for non-standard fences
    if "```" in reply:
        parts = reply.split("```")
        for part in parts:
            if part.strip().startswith("python"):
                return part.strip()[6:].strip()
            if "def " in part or "print(" in part:
                return part.strip()
    return reply.strip()

def solve(task, env):
    """
    Multi-stage solver with:
    1. Code-first approach for math/logic.
    2. Error-driven self-correction loop.
    3. Direct reasoning fallback.
    4. Exact formatting cleanup.
    """

    def run_code(code):
        try:
            res = env.python(code)
            return res["stdout"].strip(), res["stderr"].strip()
        except Exception as e:
            return "", str(e)

    def clean_answer(text):
        """Standardize output: remove quotes, periods, and extra whitespace."""
        if not text: return ""
        # Remove surrounding quotes and extra whitespace
        text = text.strip().strip('"').strip("'")
        # Remove trailing period if it's not part of a fraction or decimal
        if len(text) > 1 and text.endswith('.'):
            if not re.search(r'\d\.$', text): # don't strip if it looks like a float
                text = text[:-1].strip()
        return text

    # --- STRATEGY 1: Code-Centric (Best for Math/Probability/Counting) ---
    # We attempt to write a script that simulates or calculates the answer.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to find the exact answer. "
        "1. For math/probability, use loops or combinatorics to find the exact result (e.g., fractions). "
        "2. For counting, use string methods or regex. "
        "3. For logic/riddles, model the relationships clearly. "
        "4. IMPORTANT: The script must print ONLY the final answer. "
        "5. If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "Write only the code inside a ```python block."
    )

    current_code_prompt = code_prompt
    for attempt in range(3):
        reply = env.small(current_code_prompt)
        code = extract(reply)
        
        # If extraction fails or no code found, break to next strategy
        if not code or "def " not in code and "print" not in code and "import" not in code:
            if attempt == 0: # Try one reasoning step if pure code failed
                current_code_prompt = (
                    f"Task: {task}\n\n"
                    "Solve this step-by-step. Explain your logic, then write a Python script "
                    "to verify your answer. The script must print ONLY the final answer. "
                    "Wrap the code in a ```python block."
                )
                continue
            else:
                break

        stdout, stderr = run_code(code)
        
        if stderr:
            # Self-Correction Loop: Feed error back to the model
            current_code_prompt = (
                f"The previous Python code failed.\n"
                f"Task: {task}\n"
                f"Code: {code}\n"
                f"Error: {stderr}\n\n"
                "Please fix the code and provide the corrected version. "
                "Ensure it prints ONLY the final answer."
            )
            continue
        
        if stdout:
            # Check if stdout contains multiple lines or extra text
            # We take the last line as the most likely answer
            lines = stdout.splitlines()
            ans = clean_answer(lines[-1])
            if ans:
                return ans

    # --- STRATEGY 2: Reasoning (Chain of Thought) ---
    # If code fails, use the small model's reasoning capability.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Think carefully about this step-by-step. "
        "Provide the final answer clearly at the end. "
        "The final answer should be just the value (e.g., '7', '1/60', or 'blue')."
    )
    reply = env.small(reasoning_prompt)
    
    # Try to extract a single line or the last part of the response
    lines = reply.splitlines()
    for line in reversed(lines):
        cleaned = clean_answer(line)
        if cleaned and len(cleaned) < 50: # Avoid returning long paragraphs
            return cleaned

    # --- STRATEGY 3: Last Resort ---
    # Direct answer attempt
    fallback = env.small(f"Task: {task}\nAnswer:")
    return clean_answer(fallback)


def improve(source, report, env):
    """Analyze failures and improve the agent's prompting and logic."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\n".join([
            f"- Task: {r['task']}\n  Expected: {r['expected']}\n  Got: {r['got']}" 
            for r in wrong[:10]
        ])

    prompt = (
        "You are an expert AI developer improving a self-improving agent.\n"
        "The agent uses a 'small' model (weak, unreliable at math/spelling) and a 'python' tool.\n"
        "The goal is to maximize the success rate of solve().\n\n"
        f"Current Score: {report['score']}\n"
        f"Failed Tasks:\n{error_analysis}\n\n"
        "STRATEGIES FOR IMPROVEMENT:\n"
        "1. IMPROVE CODE GENERATION: The small model often fails at math or counting. "
        "Tell it to use specific Python techniques (e.g., `fractions.Fraction` for math, `count()` for strings).\n"
        "2. IMPROVE ERROR HANDLING: The current code has a loop, but ensure the error messages "
        "passed back to the model are concise and helpful.\n"
        "3. IMPROVE EXTRACTION: Make `extract()` even more robust against messy markdown.\n"
        "4. IMPROVE CLEANING: The `clean_answer()` function needs to handle various formats "
        "(fractions, decimals, numbers) without accidentally stripping necessary characters.\n"
        "5. LOGIC ERRORS: If the model gets logic puzzles wrong (like the 'sisters/brothers' one), "
        "encourage it to explicitly define variables for each person in the code.\n\n"
        "YOUR CURRENT SOURCE CODE:\n"
        f"{source}\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    improved_code = env.big(prompt)
    return extract(improved_code)
