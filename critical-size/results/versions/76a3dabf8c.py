
"""Version 3. Improved solve() with multi-stage reasoning, strict formatting enforcement, and robust extraction."""

import re

def extract_code(text):
    """Extracts the first Python code block from a string."""
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    # Fallback to any code block
    pattern_fallback = r"```\s*(.*?)\s*```"
    match = re.search(pattern_fallback, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return None

def solve(task, env):
    """
    A robust solver using a three-stage strategy:
    1. Python execution (for math, logic, and precise computation).
    2. Direct small-model reasoning (for linguistic or simple tasks).
    3. Formatting refinement (to ensure the output matches the expected strict style).
    """

    # STAGE 1: Python-First Approach
    # We force the model to think step-by-step (CoT) and then write code.
    # We explicitly ask for the final answer to be printed.
    python_prompt = (
        "Task: " + task + "\n\n"
        "Follow these steps:\n"
        "1. Analyze the task and think step-by-step about the logic or calculation required.\n"
        "2. Write a Python script to solve it. Use the standard library.\n"
        "3. The script MUST print ONLY the final answer to stdout. No explanations in stdout.\n"
        "   - If the answer is a fraction, print as 'a/b'.\n"
        "   - If it is a hex value, print with '0x' prefix.\n"
        "   - If it is a single word or a list, print it exactly as requested.\n\n"
        "Format your response:\n"
        "THOUGHT: <your reasoning>\n"
        "```python\n<your code>\n```"
    )

    for attempt in range(2):
        response = env.small(python_prompt, temperature=0.0)
        code = extract_code(response)
        
        if code:
            try:
                result = env.python(code)
                if result["stderr"] == "":
                    stdout = result["stdout"].strip()
                    if stdout:
                        # Check if the output is a sentence and try to clean it
                        # (Small models sometimes print "The answer is 5" instead of "5")
                        if len(stdout.split()) > 1 and not any(c.isdigit() or c in '0123456789x' for c in stdout.split()[-1]):
                             # If stdout is too wordy, we'll let the refinement stage handle it
                             pass
                        else:
                            return stdout
                else:
                    # Error in code, feed back to model
                    python_prompt = (
                        "Your previous Python code failed.\n"
                        "Error: " + result["stderr"] + "\n"
                        "Task: " + task + "\n"
                        "Please fix the code and provide the corrected version in a ```python block."
                    )
            except Exception as e:
                python_prompt = f"Python error: {str(e)}. Task: {task}. Fix the code."
        else:
            # No code found, break to Stage 2
            break

    # STAGE 2: Direct Reasoning
    # For linguistic tasks (e.g., "How is Ryder related to Lucy?") or if Python failed.
    direct_prompt = (
        "Task: " + task + "\n\n"
        "Provide the answer directly. Follow all formatting constraints strictly.\n"
        "If the task asks for a single word, provide ONLY that word.\n"
        "If the task asks for a specific format (like a list or a fraction), follow it exactly.\n"
        "Do not include conversational filler like 'The answer is...' or 'Sure!'"
    )
    
    direct_response = env.small(direct_prompt, temperature=0.0)

    # STAGE 3: Refinement / Formatting
    # This is crucial. Many failures were due to "The answer is X" instead of "X".
    # We use the small model one last time to "clean" the answer.
    refine_prompt = (
        "You are a formatting assistant. Your job is to extract the exact answer from a response.\n"
        "The user's task is: " + task + "\n"
        "The model's response was: " + direct_response + "\n\n"
        "Instructions:\n"
        "1. Extract only the final answer.\n"
        "2. If the task requires a single word, output only that word.\n"
        "3. If the task requires a specific format (e.g., 'a/b', '0x...', or a comma-separated list), ensure the output matches that format exactly.\n"
        "4. Remove all conversational filler (e.g., 'The answer is', 'Result:').\n"
        "5. Output ONLY the cleaned answer.\n\n"
        "Cleaned Answer:"
    )
    
    final_answer = env.small(refine_prompt, temperature=0.0).strip()
    
    # Final safety check: if the refinement produced nothing or is too long, 
    # fallback to the direct response.
    if not final_answer or len(final_answer) > 200:
        return direct_response.strip()
        
    return final_answer

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer. You are improving an autonomous agent.\n"
        "The agent uses a small model to solve tasks by either writing Python code or answering directly.\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n"
        "FAILURES:\n" + cases + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Mathematical errors: Small model failed to use code or wrote wrong code.\n"
        "2. Formatting errors: Answer was correct but included extra text (e.g., 'The answer is 5' instead of '5').\n"
        "3. Logic/Reasoning: Small model failed logic.\n"
        "4. Extraction: Code extraction failed.\n\n"
        "INSTRUCTIONS:\n"
        "Rewrite the 'solve' function to be more robust. \n"
        "Key improvements to implement:\n"
        "- Use a dedicated 'refinement' stage to strip conversational filler.\n"
        "- Use a more robust code extraction regex.\n"
        "- Ensure the Python prompt explicitly demands ONLY the answer in stdout.\n"
        "- Implement a cleaner fallback loop.\n\n"
        "The full environment documentation is below:\n" + env.doc + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Return the full improved code in a single ```python block."
    )
    
    return extract_code(env.big(prompt))
