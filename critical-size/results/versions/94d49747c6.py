
"""Version 3. Improved solve() with robust Python-first execution, regex-based extraction, and error recovery."""

import re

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
    A robust solver that prioritizes Python for math/logic/coding and 
    uses the small model for reasoning, with heavy post-processing.
    """

    def run_python(code):
        """Executes code and returns stdout and stderr."""
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        # Remove leading/trailing whitespace and common markdown artifacts
        code = code.strip()
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    def clean_answer(text):
        """Cleans the model output to extract a likely answer."""
        # 1. Try to find text after 'ANSWER:' or 'Result:'
        for marker in ["ANSWER:", "Result:", "Final Answer:"]:
            if marker in text:
                text = text.split(marker)[-1].strip()
                break
        
        # 2. Remove common conversational filler at the start
        text = re.sub(r'^(The answer is|The result is|So, the answer is|It is)\s*', '', text, flags=re.IGNORECASE)
        
        # 3. Strip punctuation and quotes
        text = text.strip().rstrip('.').strip('"').strip("'").strip()
        return text

    # --- Strategy 1: Python-Centric Approach ---
    # We prompt the small model to write a script that handles the logic.
    # This is the most reliable for math, counting, and programming.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must:\n"
        "1. Calculate the answer exactly.\n"
        "2. Print ONLY the final answer to stdout.\n"
        "3. For probability, use a fraction like '1/2' if possible, or a decimal.\n"
        "4. For hex, include '0x' prefix.\n"
        "5. For lists, use the exact requested format.\n"
        "Use only the standard library."
    )
    
    script_resp = env.small(python_prompt, temperature=0.0)
    stdout, stderr = run_python(script_resp)
    
    if stderr == "" and stdout:
        # If Python worked, we return the stdout. 
        # Sometimes stdout contains extra text if the model was bad; 
        # but usually, if it's a script, stdout is the intended answer.
        # We'll try to be smart: if there's a single line, return it.
        lines = [l for l in stdout.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()

    # --- Strategy 2: Reasoning + Extraction ---
    # If Python failed (syntax error or logic error), we ask for reasoning.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "After your reasoning, write 'ANSWER: <answer>' where <answer> is the final result. "
        "Be extremely careful with the exact format (e.g., comma-separated lists, hex prefixes, fractions)."
    )
    
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    # Try to extract via 'ANSWER:' marker
    if "ANSWER:" in reasoning_resp:
        ans = reasoning_resp.split("ANSWER:")[-1].strip()
        # Clean up common trailing characters
        ans = ans.rstrip('.').strip('"').strip("'")
        return ans

    # --- Strategy 3: Direct Extraction/Fallback ---
    # If all else fails, we try to clean the raw response.
    # This handles cases where the model just gave the answer without a marker.
    fallback_resp = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    return clean_answer(fallback_resp)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failures. Common failure modes:\n"
        "1. The small model outputted extra text (e.g., 'The answer is 5' instead of '5').\n"
        "2. The small model failed at math/logic (Python script needed).\n"
        "3. The small model failed at formatting (e.g., hex without 0x, or comma-separated lists missing spaces).\n"
        "4. The small model hallucinated when asked for reasoning.\n\n"
        "Improve the 'solve' logic to be more robust. Consider using Python to parse the small model's response "
        "or to clean up the output. Ensure the final return is as clean as possible."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

