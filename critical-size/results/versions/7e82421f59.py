
"""Version 4. Improved code extraction, robust output parsing, and enhanced fallback logic."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Look for ```python ... ```
    python_blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if python_blocks:
        # If multiple, try to find the one containing both solve and improve
        for block in python_blocks:
            if "def solve" in block and "def improve" in block:
                return block.strip()
        return python_blocks[0].strip()
    
    # Fallback to any ``` ... ```
    generic_blocks = re.findall(r"```\s*(.*?)\s*```", reply, re.DOTALL)
    if generic_blocks:
        return generic_blocks[0].strip()
        
    return reply.strip()

def get_code_from_response(resp):
    """Robustly extract a python block."""
    # 1. Try ```python ... ```
    match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # 2. Try ``` ... ```
    match = re.search(r"```\s*(.*?)\s*```", resp, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # 3. Try to find a block that starts with imports or defs
    lines = resp.split('\n')
    code_start = -1
    for i, line in enumerate(lines):
        if any(line.strip().startswith(x) for x in ["import ", "from ", "def ", "class "]):
            code_start = i
            break
    
    if code_start != -1:
        return "\n".join(lines[code_start:]).strip()
        
    return None

def solve(task, env):
    """Answer one task using a Plan-Code-Verify loop with strict output control."""
    
    def clean_output(text):
        """Remove common conversational filler and extract the core answer."""
        text = text.strip()
        if not text:
            return ""
        
        # Remove common prefixes like "The answer is ", "Result: ", etc.
        prefixes = [
            r"^The answer is\s*", 
            r"^The result is\s*", 
            r"^Answer:\s*", 
            r"^Result:\s*",
            r"^Probability is\s*",
            r"^The probability is\s*",
            r"^The number of\s*.*is\s*",
            r"^It is\s*"
        ]
        for p in prefixes:
            text = re.sub(p, "", text, flags=re.IGNORECASE)
        
        # If the text contains a period at the end of a sentence, remove it if it's not part of a float/hex
        if len(text) > 1 and text.endswith('.') and not re.search(r'\d\.$', text):
            # Check if it's a sentence like "The answer is 5." -> "5"
            # We only strip if the remaining part looks like a single value
            text = text[:-1].strip()

        # If there's a colon, take the part after it
        if ":" in text:
            parts = text.split(":", 1)
            # If the part before the colon is a label (short, no numbers), take the part after
            if len(parts[0].strip()) < 20 and not any(c.isdigit() for c in parts[0]):
                text = parts[1].strip()

        return text.strip()

    # Step 1: Planning & Coding
    plan_prompt = (
        f"Task: {task}\n\n"
        "You are a precise Python programmer. Solve the task using a script.\n"
        "RULES:\n"
        "1. Use 'fractions.Fraction' for probability/math to avoid float errors.\n"
        "2. Use 'decimal.Decimal' for precision if needed.\n"
        "3. For string tasks, ensure case sensitivity and exact spacing.\n"
        "4. The script MUST print ONLY the final answer, nothing else.\n"
        "5. For hex, include the '0x' prefix if requested.\n"
        "6. Do NOT print any explanations, headers, or 'The answer is'.\n\n"
        "Format your response as:\n"
        "PLAN: <your step-by-step reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    response = env.small(plan_prompt, temperature=0.0)
    code = get_code_from_response(response)
    
    # Step 2: Execution and Verification Loop
    for attempt in range(3):
        if not code:
            response = env.small(f"Please provide a Python script to solve: {task}. Output only the code in a ```python block.", temperature=0.0)
            code = get_code_from_response(response)
            if not code: break

        result = env.python(code)
        
        if result["stderr"]:
            error_prompt = (
                f"The Python code failed.\n"
                f"Task: {task}\n"
                f"Code:\n{code}\n"
                f"Error: {result['stderr']}\n"
                "Please provide a corrected Python script in a ```python block. "
                "Ensure it prints ONLY the final answer."
            )
            response = env.small(error_prompt, temperature=0.0)
            code = get_code_from_response(response)
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean the stdout in case the model printed "The answer is 5"
            cleaned = clean_output(stdout)
            # If cleaning results in something that looks like the original but shorter, it's good.
            # If it's empty, we fallback.
            if cleaned:
                return cleaned

    # Step 3: Final Fallback - Direct Answer
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide ONLY the final answer. No explanation, no 'The answer is', no extra text. "
        "Just the raw value (e.g., '13', '0x3365e', 'wife', '1/60')."
    )
    final_attempt = env.small(fallback_prompt, temperature=0.0).strip()
    return clean_output(final_attempt)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The next version of you will be tested on tasks you have not seen.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nIMPROVEMENT STRATEGY:\n"
        "1. The model often returns 'The answer is X' or 'Result: X'. Implement a robust 'clean_output' function that uses regex to strip these patterns.\n"
        "2. If the code execution returns a sentence, the 'clean_output' must be able to extract the core value.\n"
        "3. The 'get_code_from_response' must be extremely aggressive in finding the Python block.\n"
        "4. Ensure 'solve' handles cases where the model prints things like 'Probability: 1/2' by stripping the label.\n"
        "5. For math, remind the model to use 'fractions' or 'decimal' in the prompt.\n"
        "6. If 'stdout' is empty or contains only errors, use the fallback mechanism.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
