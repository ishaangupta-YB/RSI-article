
"""Version 1: Improved solve() with a Python-based reasoning loop and improved improve() with trial verification."""

FENCE = "`" * 3

def solve(task, env):
    """
    Answer one task using a multi-step approach:
    1. Use the small model to generate a Python script that solves the problem.
    2. Execute the script using env.python.
    3. If execution fails or result is suspicious, try to refine the script.
    4. If Python is not viable, fallback to a direct small model call.
    """
    
    # Strategy 1: Try to solve via Python code generation
    # This is crucial for math, logic, and complex transformations.
    prompt_code = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should print the final answer as its only output. "
        "For math, use exact integer arithmetic or fractions. "
        "For probability, use the fractions module. "
        "For ciphers, implement the decryption logic. "
        "Do not include any other text, just the code."
    )
    
    code_resp = env.small(prompt_code, temperature=0.0)
    # Clean code block if model included one
    code = code_resp.replace("```python", "").replace("```", "").strip()
    
    # Attempt to run the code
    result = env.python(code)
    
    if result["stderr"] == "" and result["stdout"].strip():
        answer = result["stdout"].strip()
        # Basic validation: if the answer looks like it could be a direct answer
        # we return it. Note: small model might include extra text in stdout.
        # We'll try to see if the small model can clean the stdout.
        clean_prompt = f"The following is the output from a script solving a task: '{answer}'. " \
                       f"Extract only the final answer requested by the task. " \
                       f"Task: {task}"
        final_answer = env.small(clean_prompt, temperature=0.0)
        return final_answer.strip()

    # Strategy 2: Fallback to direct small model reasoning if code fails
    # We ask it to think step-by-step in a single call to save tokens.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'Final Answer: '."
    )
    thought_resp = env.small(fallback_prompt, temperature=0.0)
    
    if "Final Answer:" in thought_resp:
        return thought_resp.split("Final Answer:")[-1].strip()
    
    return thought_resp.strip()


def improve(source, report, env):
    """
    Analyze failures and use a trial-and-error loop with env.trial to verify improvements.
    """
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze failures
    error_analysis = ""
    if wrong:
        error_analysis = "\n".join([f"Task: {r['task']}\nExpected: {r['expected']}\nGot: {r['got']}" for r in wrong])

    improvement_prompt = (
        "You are an expert programmer and logic engine. You are improving a self-improving agent.\n"
        "The agent's current 'solve' function uses a Python-execution strategy to solve tasks.\n"
        "The 'improve' function rewrites the entire file.\n\n"
        "RULES:\n"
        "- solve(task, env) must be robust. It should handle math, ciphers, and logic.\n"
        "- The small model is weak at math/spelling but good at writing Python code.\n"
        "- Use env.python to let the small model's code do the heavy lifting.\n"
        "- The agent's current score is: " + str(report["score"]) + "\n\n"
        "FAILURES TO ADDRESS:\n" + error_analysis + "\n\n"
        "Improve the 'solve' function to be more resilient (e.g., better code cleaning, "
        "better error handling, or better fallback logic). "
        "Improve 'improve' to be more analytical.\n\n"
        "Return the complete source code in a single " + FENCE + "python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )

    # Candidate generation
    best_candidate = source
    best_score = report["score"]

    # We have up to 3 calls to env.big and 3 calls to env.trial.
    # We will try to generate a candidate and test it.
    for _ in range(2):
        candidate_code_resp = env.big(improvement_prompt)
        candidate_code = candidate_code_resp.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
        
        # Test the candidate
        trial_report = env.trial(candidate_code)
        if trial_report["score"] > best_score:
            best_score = trial_report["score"]
            best_candidate = candidate_code
            # Update prompt for next iteration to focus on remaining errors
            improvement_prompt = (
                "The previous candidate improved the score to " + str(best_score) + 
                ", but it still fails some tasks. Improve it further.\n" +
                "FAILURES:\n" + error_analysis + "\n\n" +
                "CURRENT SOURCE:\n" + candidate_code
            )
        else:
            # If it didn't improve, try to ask big model why it failed
            improvement_prompt = (
                "Your previous attempt did not improve the score. "
                "Current score: " + str(best_score) + "\n"
                "Trial report: " + str(trial_report) + "\n"
                "Analyze why the code failed and try a different approach.\n"
                "CURRENT SOURCE:\n" + candidate_code
            )

    return best_candidate

