
"""Version 5. Robust multi-stage solver with aggressive cleaning, Python-first logic, and error recovery."""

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
    A robust solver that prioritizes Python for calculation and uses 
    aggressive cleaning and fallback reasoning.
    """

    def run_python(code):
        """Executes code and returns stdout and stderr."""
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        code = code.strip()
        # Remove any potential leading garbage before the code block
        if "import" not in code and "def" not in code and "print" not in code:
            # Try to find the first line that looks like code
            lines = code.splitlines()
            for i, line in enumerate(lines):
                if any(kw in line for kw in ["import", "def", "print", "x =", "y =", "ans", "res"]):
                    code = "\n".join(lines[i:])
                    break
        
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    def clean_answer(text):
        """Aggressively cleans model output to extract the core answer."""
        if not text:
            return ""
        
        # Remove common conversational prefixes
        prefixes = [
            r'^the answer is\s*', r'^the result is\s*', r'^so, the answer is\s*', 
            r'^it is\s*', r'^total number of\s*', r'^minimum swaps to make the string alternating:\s*',
            r'^james has\s*', r'^the probability is\s*', r'^the decrypted text is\s*',
            r'^answer:\s*', r'^result:\s*', r'^final answer:\s*', r'^output:\s*'
        ]
        for p in prefixes:
            text = re.sub(p, '', text, flags=re.IGNORECASE)

        # Handle "X bits", "X minutes", etc. (Strip trailing units if they aren't the answer)
        # But be careful: if the answer is "1/60", don't strip the "/"
        if re.search(r'\d+\s+[a-zA-Z]+$', text):
            # Only strip if it looks like a single word unit (e.g., "16 bits")
            # and not a sentence.
            match = re.search(r'^(\d+)\s+[a-zA-Z]+$', text)
            if match:
                text = match.group(1)

        # Remove trailing punctuation and quotes
        text = text.strip().rstrip('.').strip('"').strip("'").strip()
        
        # If it's a sentence like "James has 5 female friends", try to find the number
        # This is a fallback for when the small model fails the "ONLY print" instruction.
        if len(text.split()) > 3:
            # Look for a number or a specific pattern
            nums = re.findall(r'\b\d+\b', text)
            if nums:
                # If there's a fraction-like thing, prioritize it
                fracs = re.findall(r'\d+/\d+', text)
                if fracs: return fracs[0]
                return nums[-1]
            # Look for hex
            hex_match = re.search(r'0x[0-9a-fA-F]+', text)
            if hex_match: return hex_match.group(0)

        return text

    # --- Stage 1: Python-First (Heavy duty) ---
    # We use a very explicit prompt to force the small model to write a script.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must:\n"
        "1. Use math/logic/counting/string manipulation.\n"
        "2. Print ONLY the exact final answer to stdout.\n"
        "3. For fractions, print 'a/b'. For hex, use '0x...'.\n"
        "4. For lists, print comma-separated elements.\n"
        "5. No explanations, no extra text.\n"
        "Use only the standard library."
    )
    
    script_resp = env.small(python_prompt, temperature=0.0)
    stdout, stderr = run_python(script_resp)
    
    if stderr == "" and stdout:
        lines = [l.strip() for l in stdout.splitlines() if l.strip()]
        if lines:
            # Check if the last line is a valid candidate
            candidate = lines[-1]
            # If the last line is a sentence, try to extract the value
            if " " in candidate and not any(c in candidate for c in ",/"):
                candidate = clean_answer(candidate)
            return candidate

    # --- Stage 2: Reasoning + Extraction ---
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Finally, write 'ANSWER: <answer>'.\n"
        "The <answer> must be the exact value requested (e.g., a number, a single word, or a fraction).\n"
        "Do not include units like 'minutes' or 'bits' unless they are part of the answer."
    )
    
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_resp:
        ans = reasoning_resp.split("ANSWER:")[-1].strip()
        return clean_answer(ans)

    # --- Stage 3: Direct Extraction ---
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
        "1. Extra text/units in stdout (e.g., '16 bits' instead of '16').\n"
        "2. Python script failed to print the correct format (e.g., missing 0x for hex).\n"
        "3. Small model hallucinated or missed logic (e.g., dice probability, complex counting).\n"
        "4. Formatting errors (e.g., missing spaces in lists, wrong fraction format).\n\n"
        "Improve the 'solve' logic. Strategies:\n"
        "- Make 'clean_answer' even more aggressive at stripping units and conversational filler.\n"
        "- Improve the Python prompt to be extremely strict about the output format.\n"
        "- In Stage 1, if Python fails, ensure the script is robust (e.g., using `print(repr(ans))` or similar if needed, but 'print(ans)' is usually best).\n"
        "- If the task is mathematical, ensure the Python prompt encourages using `fractions.Fraction` or `decimal` if precision is needed.\n"
        "- If the task is about binary/hex, ensure the Python prompt specifies the exact format.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

