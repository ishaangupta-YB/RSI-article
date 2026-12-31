
"""Version 6. Advanced reasoning, multi-step Python verification, and robust formatting."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply."""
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
    A multi-stage solver that uses Python for calculation, 
    verifies logic, and employs aggressive cleaning.
    """

    def run_python(code):
        """Executes code and returns stdout and stderr."""
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        code = code.strip()
        # Clean up potential leading text before the code block
        if "import" not in code and "def" not in code and "print" not in code:
            lines = code.splitlines()
            for i, line in enumerate(lines):
                if any(kw in line for kw in ["import", "def", "print", "x =", "y =", "ans", "res", "from"]):
                    code = "\n".join(lines[i:])
                    break
        
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    def clean_answer(text):
        """Aggressively cleans model output to extract the core answer."""
        if not text:
            return ""
        
        # Standardize whitespace
        text = " ".join(text.split())
        
        # 1. Try to find patterns like 'ANSWER: XXX' or 'The answer is XXX'
        patterns = [
            r"(?i)ANSWER:\s*(.*)",
            r"(?i)the answer is\s*(.*)",
            r"(?i)result is\s*(.*)",
            r"(?i)is\s*(.*)",
        ]
        for p in patterns:
            match = re.search(p, text)
            if match:
                text = match.group(1).strip()
                break

        # 2. Specific format handling
        # Hex: 0x...
        hex_match = re.search(r'0x[0-9a-fA-F]+', text)
        if hex_match:
            # If there's a hex match, check if the text is mostly just that
            return hex_match.group(0)

        # Fraction: a/b
        frac_match = re.search(r'\b\d+/\d+\b', text)
        if frac_match:
            return frac_match.group(0)

        # Decimal/Float: 0.123
        float_match = re.search(r'\b\d+\.\d+\b', text)
        if float_match:
            return float_match.group(0)

        # Integer: 123
        int_match = re.search(r'\b\d+\b', text)
        
        # 3. Handle list-like answers (comma separated)
        if "," in text and len(text.split(",")) > 1:
            # Check if it's a list of words or numbers
            items = [i.strip() for i in text.split(",")]
            # If it looks like a sentence, this might be a false positive
            if len(items) > 1 and len(items[0].split()) <= 3:
                return ", ".join(items)

        # Fallback to the most likely number if it's a sentence
        if int_match:
            # If it's a sentence, we want the last number or the only number
            nums = re.findall(r'\b\d+\b', text)
            if nums:
                return nums[-1]
        
        # Final cleanup: remove trailing punctuation
        text = text.strip().rstrip('.').strip('"').strip("'").strip()
        return text

    # --- Stage 1: Python-First (The heavy lifter) ---
    # We prompt for a script that is very careful about types and formats.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. Follow these rules strictly:\n"
        "1. For math/probability: Use 'fractions.Fraction' for exact results or 'decimal' for precision.\n"
        "2. For hex: If the answer is hex, print it starting with '0x' (e.g., print(f'0x{val:x})').\n"
        "3. For lists: Print elements as a comma-separated string: print(', '.join(map(str, result))).\n"
        "4. For probability: If requested as a fraction, print 'a/b'. If a decimal, print the decimal.\n"
        "5. For logic/counting: Verify your logic with code (e.g., simulate or iterate).\n"
        "6. Output: Print ONLY the final answer. No explanation. No extra text.\n"
        "Use only the standard library."
    )
    
    script_resp = env.small(python_prompt, temperature=0.0)
    stdout, stderr = run_python(script_resp)
    
    if stderr == "" and stdout:
        # Try to get the last non-empty line
        lines = [l.strip() for l in stdout.splitlines() if l.strip()]
        if lines:
            candidate = lines[-1]
            # If Python output is a sentence, try to clean it
            if " " in candidate and not any(c in candidate for c in ",/"):
                candidate = clean_answer(candidate)
            return candidate

    # --- Stage 2: Reasoning + Extraction (Fallback) ---
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Think carefully about the logic, especially for math, counting, or relationships.\n"
        "Finally, write 'ANSWER: <answer>'.\n"
        "The <answer> must be the exact value requested (e.g., a number, a single word, a fraction, or a hex value).\n"
        "Do not include units like 'minutes' or 'bits'."
    )
    
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_resp:
        ans = reasoning_resp.split("ANSWER:")[-1].strip()
        return clean_answer(ans)

    # --- Stage 3: Direct Extraction (Last Resort) ---
    fallback_resp = env.small(f"Task: {task}\nProvide ONLY the final answer.", temperature=0.0)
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
        "1. Python code failed to handle edge cases (e.g., alternating strings, base conversion).\n"
        "2. Math errors (e.g., probability, total sums).\n"
        "3. Formatting mismatches (e.g., 0x prefix missing, comma-space in lists missing).\n"
        "4. Extraction errors (e.g., getting a name instead of a relationship).\n\n"
        "Improve the 'solve' logic. Strategies:\n"
        "- Enhance the 'clean_answer' function with more regex patterns for hex, fractions, and lists.\n"
        "- Improve the Stage 1 Python prompt to be even more explicit about edge cases (e.g., 'If impossible, print -1').\n"
        "- Ensure Python code handles the specific constraints of the task (e.g., 'use fractions.Fraction').\n"
        "- Add a verification step: if Python output looks like a sentence, try to re-run or re-parse.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
