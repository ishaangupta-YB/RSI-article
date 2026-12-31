
"""Version 6. Multi-strategy solver with improved Python execution, 
robust pattern matching, and fallback reasoning."""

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
    A multi-stage solver:
    1. Python-first: Write a script to compute the answer.
    2. Reasoning: If Python fails or gives a weird result, use reasoning.
    3. Clean: Aggressively extract the answer from results.
    """

    def run_python(code):
        """Executes code and returns stdout and stderr."""
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        code = code.strip()
        # Basic cleanup of common LLM artifacts in code blocks
        code = re.sub(r'^#.*$', '', code, flags=re.MULTILINE)
        
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    def clean_answer(text):
        """Aggressively cleans model output to extract the core answer."""
        if not text:
            return ""
        
        # 1. Remove common conversational filler
        text = text.strip()
        # Remove leading "The answer is", "Result: ", etc.
        text = re.sub(r'^(the answer is|the result is|so, the answer is|it is|answer:|result:|final answer:|output:)\s*', '', text, flags=re.IGNORECASE)
        
        # 2. Handle specific formats
        # If it's a hex string (0x...), keep it
        if re.match(r'^0x[0-9a-fA-F]+$', text):
            return text
        
        # If it's a fraction (a/b)
        frac_match = re.search(r'\b\d+/\d+\b', text)
        if frac_match:
            return frac_match.group(0)

        # 3. Strip trailing units (e.g., "16 bits" -> "16")
        # But only if the text is short or looks like a single value
        text = re.sub(r'\s+[a-zA-Z]+$', '', text)
        
        # 4. Remove trailing punctuation
        text = text.rstrip('.').strip('"').strip("'").strip()

        # 5. Fallback: If the text is a sentence, try to find the "meat"
        # For "The son is Owen", return "son"
        # For "The total is 723", return "723"
        if len(text.split()) > 3:
            # Check for a single word (relationship/name)
            # Check for a number
            nums = re.findall(r'\b\d+\b', text)
            if nums:
                # If there's a fraction, it's more likely the answer
                fracs = re.findall(r'\d+/\d+', text)
                if fracs: return fracs[0]
                return nums[-1]
            
            # If it's a simple sentence, maybe the last word is the answer
            words = text.split()
            if len(words) > 0:
                # Check if the last word is a common answer type
                return words[-1]

        return text

    # --- Stage 1: Python-First ---
    # We provide a very strong system prompt for the small model.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must:\n"
        "1. Use math, logic, or counting.\n"
        "2. For probability, use the 'fractions' module and print the result as 'a/b'.\n"
        "3. For hex, use '0x...' format.\n"
        "4. For lists, print elements separated by ', '.\n"
        "5. IMPORTANT: Print ONLY the final answer to stdout. No explanations.\n"
        "6. If the answer is -1, print -1.\n"
        "Use only the standard library."
    )
    
    script_resp = env.small(python_prompt, temperature=0.0)
    stdout, stderr = run_python(script_resp)
    
    # If Python worked and produced a non-empty output
    if stderr == "" and stdout:
        # Try to pick the most likely line (the last one)
        lines = [l.strip() for l in stdout.splitlines() if l.strip()]
        if lines:
            candidate = lines[-1]
            # Validation: if it's a number/fraction/hex/word, it's likely correct
            return clean_answer(candidate)

    # --- Stage 2: Reasoning + Extraction ---
    # If Python failed or was empty, use the small model's reasoning.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. After your reasoning, provide the final answer "
        "on a new line starting with 'ANSWER: '. "
        "The answer must be exactly what is requested (e.g., a number, a fraction like 1/2, "
        "a hex value like 0x1a, or a single word). "
        "Do not include units."
    )
    
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_resp:
        ans = reasoning_resp.split("ANSWER:")[-1].strip()
        return clean_answer(ans)

    # --- Stage 3: Final Fallback ---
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
        "1. Logic errors: The small model fails at math or counting (e.g., dice, legs, probability).\n"
        "2. Formatting errors: Python output or reasoning output didn't match expected format (e.g., hex, fractions, lists).\n"
        "3. Extraction errors: 'clean_answer' failed to strip units or extra words.\n"
        "4. Logic/Context errors: Missing the 'impossible' case (-1) or misinterpreting relationships.\n\n"
        "Improve the 'solve' logic. Strategies:\n"
        "- Refine the Python prompt to be even more explicit about math modules (fractions, math).\n"
        "- Improve 'clean_answer' to handle more edge cases (like the 'son' vs 'Sky' error).\n"
        "- Add a 'Stage 0' or 'Stage 1.5' if needed to verify Python output.\n"
        "- For counting/logic tasks, ensure the Python script is suggested as the primary method.\n"
        "- If the task involves text manipulation (like counting 'g'), ensure the Python script uses string methods.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
