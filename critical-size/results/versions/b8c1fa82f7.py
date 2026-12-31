"""Version 3. Improved solve() with Chain-of-Thought prompting, robust regex extraction, and multi-pass verification."""

import re

FENCE = "`" * 3

def extract_code(text):
    """Extracts python code from markdown blocks."""
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    # Fallback to any code block
    pattern = r"```\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()

def extract_answer(text):
    """Attempts to find a clean answer in the text, prioritizing code-like or single-word outputs."""
    text = text.strip()
    # If it's a single line, return it
    if "\n" not in text:
        return text
    # Try to find the last line that looks like an answer
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if lines:
        return lines[-1]
    return text

def solve(task, env):
    """
    Enhanced solve strategy:
    1. Use Chain-of-Thought prompting to guide the small model to reason before coding.
    2. Use a robust Python execution loop with error feedback.
    3. If code fails, attempt a direct reasoning-only approach.
    4. Final fallback is a strict 'answer-only' prompt.
    """

    def run_python(code):
        # Ensure we only run the code, stripping any markdown
        code = extract_code(code)
        try:
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Strategy 1: Thoughtful Code Generation
    # We ask the model to think step-by-step and then provide code.
    # This helps with logic-heavy tasks like the binary swap or dice probability.
    thought_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Analyze the task and write out your reasoning steps (Chain-of-Thought).\n"
        "Step 2: Write a Python script to solve the task. The script must print ONLY the final answer.\n"
        "If the answer is a fraction, print it as 'a/b'. If it's a hex value, print it as '0x...'.\n"
        "Provide your response in this format:\n"
        "REASONING:\n<your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    response = env.small(thought_prompt, temperature=0.0)
    
    # Try to extract code from the response
    code_match = re.search(r"CODE:\s*```python\s*(.*?)\s*```", response, re.DOTALL)
    if not code_match:
        # Fallback to general code extraction if the specific tag isn't found
        code_match = re.search(r"```python\s*(.*?)\s*```", response, re.DOTALL)
    
    if code_match:
        code = code_match.group(1).strip()
        output, error = run_python(code)
        if output:
            return output
        
        # If code failed, try one correction attempt
        retry_prompt = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Code: {code}\n"
            f"Error: {error}\n\n"
            "Please provide the corrected Python code in a ```python block. "
            "The code must print only the final answer."
        )
        response = env.small(retry_prompt, temperature=0.0)
        code_match = re.search(r"```python\s*(.*?)\s*```", response, re.DOTALL)
        if code_match:
            code = code_match.group(1).strip()
            output, error = run_python(code)
            if output:
                return output

    # Strategy 2: Direct Reasoning (if code fails or is not found)
    # Useful for logic/relationship tasks where code might be overkill or too complex for the small model.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. After your reasoning, provide the final answer "
        "on a new line starting with 'ANSWER: '."
    )
    response = env.small(reasoning_prompt, temperature=0.0)
    answer_match = re.search(r"ANSWER:\s*(.*)", response, re.IGNORECASE)
    if answer_match:
        return answer_match.group(1).strip()

    # Strategy 3: Final Fallback - Extreme strictness
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation. No extra text. Just the result."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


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
        + "\n\nAnalyze the failures. Note that the small model often struggles with:\n"
        "- Complex logic (binary swaps, dice probability).\n"
        "- Extracting the answer from conversational text.\n"
        "- Following strict formatting (hex, fractions, comma-separated lists).\n"
        "- Multi-step reasoning (family trees, counting legs).\n\n"
        "Improve the prompting strategy. Consider using Chain-of-Thought explicitly. "
        "Improve how you extract code and answers. Ensure the code is robust. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code(env.big(prompt))