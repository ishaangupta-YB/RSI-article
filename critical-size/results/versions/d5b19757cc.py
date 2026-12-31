
"""Version 8. Enhanced multi-stage solver with improved reasoning, verification, and extraction."""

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
        # Remove potential markdown or leading text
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
        
        # Remove common conversational noise
        text = text.strip()
        
        # 1. Look for explicit markers
        markers = [
            r"(?i)ANSWER:\s*(.*)",
            r"(?i)the answer is\s*(.*)",
            r"(?i)result is\s*(.*)",
            r"(?i)output:\s*(.*)",
            r"(?i)final answer:\s*(.*)",
        ]
        for p in markers:
            match = re.search(p, text)
            if match:
                text = match.group(1).strip()
                break

        # 2. Specific formats via regex
        # Hex: -0x... or 0x...
        hex_match = re.search(r'(-?0x[0-9a-fA-F]+)', text)
        if hex_match:
            return hex_match.group(1)

        # Fraction: a/b
        frac_match = re.search(r'\b\d+/\d+\b', text)
        if frac_match:
            return frac_match.group(0)

        # Decimal/Float: 0.123...
        float_match = re.search(r'\b\d+\.\d+\b', text)
        if float_match:
            return float_match.group(0)

        # Integer: 123
        int_match = re.search(r'\b\d+\b', text)
        
        # 3. List handling (comma separated)
        # If the text contains multiple commas, it's likely a list
        if text.count(',') >= 1:
            parts = [p.strip() for p in text.split(',')]
            # If it's not a long sentence, return it
            if len(parts) > 0 and len(parts[0].split()) <= 4:
                return ", ".join(parts)

        # 4. Fallback logic
        if int_match:
            # If it's a sentence, the number might be at the end
            nums = re.findall(r'\b\d+\b', text)
            if nums:
                return nums[-1]
        
        # If it's a single word (like 'father')
        if " " not in text:
            return text

        # If it's a sentence, try to find a single word or short phrase
        # This helps with "The answer is son" -> "son"
        words = text.split()
        if len(words) > 0:
            # If there's a clear single word at the end
            last_word = words[-1].strip(".,?!")
            if len(last_word.split()) == 1:
                return last_word

        return text

    # --- Stage 1: Python-First (The Heavy Lifter) ---
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. Follow these rules strictly:\n"
        "1. Use 'fractions.Fraction' for any probability or exact math.\n"
        "2. If the answer is a decimal, print the full float.\n"
        "3. If the answer is hex, print it as '0x...' or '-0x...' (no two's complement unless asked).\n"
        "4. If the answer is a list, print elements as a comma-separated string: print(', '.join(map(str, result))).\n"
        "5. If the answer is a single word, print it exactly (case-sensitive if needed).\n"
        "6. If the answer is a number, print only the number.\n"
        "7. IMPORTANT: Print ONLY the final answer. No explanation, no 'The answer is', no extra text.\n"
        "Use only the standard library."
    )
    
    script_resp = env.small(python_prompt, temperature=0.0)
    stdout, stderr = run_python(script_resp)
    
    if stderr == "" and stdout:
        lines = [l.strip() for l in stdout.splitlines() if l.strip()]
        if lines:
            candidate = lines[-1]
            # If it's a single word or a number/fraction/hex, it's likely correct
            # We avoid returning long sentences from python
            if len(candidate.split()) <= 5 or any(c in candidate for c in "0123456789/x"):
                return candidate

    # --- Stage 2: Reasoning + Extraction ---
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Think very carefully about math, logic, and spelling.\n"
        "Identify the exact required format (e.g., 'a single word', 'a fraction', 'a hex value').\n"
        "Finally, write 'ANSWER: <answer>'.\n"
        "The <answer> must be the exact value requested. Do not include units like 'minutes' or 'bits'."
    )
    
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_resp:
        ans = reasoning_resp.split("ANSWER:")[-1].strip()
        # Double check if the answer is actually a sentence
        if " " in ans and not any(c in ans for c in ",/0123456789x"):
            # If it's a sentence, try to extract the last meaningful word
            words = ans.split()
            if words:
                ans = words[-1].strip(".,?!")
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
        "- Enhance the 'clean_answer' function with more robust regex patterns.\n"
        "- Improve the Stage 1 Python prompt to be even more explicit about edge cases and output formats.\n"
        "- Ensure Python code handles the specific constraints of the task (e.g., 'use fractions.Fraction').\n"
        "- Add logic to handle negative hex values correctly.\n"
        "- Improve the way we handle sentence-like outputs by looking for the last word or phrase.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
