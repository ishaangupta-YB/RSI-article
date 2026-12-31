
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without language tag
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Extract Python code from a model reply."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0].strip()
            return code
    elif FENCE in reply:
        parts = reply.split(FENCE)[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0].strip()
            return code
    # If no fence, check if the whole thing looks like code
    if "def " in reply or "print(" in reply or "import " in reply:
        return reply.strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask small model to write a Python program that prints the answer
    prompt1 = (
        "Write a Python program that solves the task below. "
        "The program must print ONLY the final answer to stdout, with no extra text, no explanation, no labels.\n"
        "Use standard library only. Be careful with arithmetic - use Python to compute, don't do math in your head.\n\n"
        "Task: " + task + "\n\n"
        "Python program (print only the answer):"
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=350)
    code1 = extract_code(reply1)
    
    if code1:
        result1 = env.python(code1)
        stdout1 = result1.get("stdout", "").strip()
        stderr1 = result1.get("stderr", "").strip()
        
        if stdout1 and not stderr1:
            return stdout1
        elif stdout1:
            # Got output despite error - might still be valid, but let's try again
            pass
    
    # Strategy 2: More specific prompt emphasizing computation
    prompt2 = (
        "You must write a Python program to compute the answer. Do NOT do mental math. "
        "Write code that uses Python's built-in functions or standard library to compute the result. "
        "The program should print exactly one line: the final answer.\n"
        "For fractions, use from fractions import Fraction and print as 'numerator/denominator'.\n"
        "For hex, print with 0x prefix and lowercase.\n\n"
        "Task: " + task + "\n\n"
        "Write the Python program:"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        stderr2 = result2.get("stderr", "").strip()
        
        if stdout2 and not stderr2:
            return stdout2
        elif stdout2:
            return stdout2
    
    # Strategy 3: Direct answer as fallback
    prompt3 = (
        "Solve this task. Reply with ONLY the final answer on one line, no explanation, no punctuation unless part of the answer.\n\n"
        "Task: " + task
    )
    answer3 = env.small(prompt3, temperature=0.0, max_tokens=100)
    return answer3.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    failure_analysis = ""
    if wrong:
        failure_analysis = "Analyze these failures and improve the solve() method to handle them better:\n" + cases
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin=\"\") runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version. report has \"score\" (0 to 1), \"results\" (a list of {\"task\", \"expected\", \"got\", \"correct\", \"error\"}) and \"history\" (earlier attempts, each with \"accepted\").\n"
        "- Only the Python standard library is available. There is no network. Nothing is remembered between tasks.\n\n"
        "KEY STRATEGY: The small model is weak at mental arithmetic but decent at writing Python. "
        "The best approach is to have the small model write a Python program that computes the answer, "
        "then execute it with env.python(). This handles math, base conversion, bit operations, fractions, etc. reliably.\n\n"
        "IMPORTANT IMPROVEMENTS TO MAKE:\n"
        "1. Be very explicit in prompts that the model must write a COMPLETE Python program that prints the answer\n"
        "2. For math problems, emphasize 'use Python to compute, do NOT do mental math'\n"
        "3. For fractions, explicitly tell the model to use 'from fractions import Fraction' and print as 'num/den'\n"
        "4. For hex, tell the model to use hex() or format with '0x' prefix and lowercase\n"
        "5. For word/relationship answers, the direct answer approach may work better - try code first, fall back to direct\n"
        "6. If code execution produces output, trust it even if there's a minor stderr warning\n\n"
        + failure_analysis + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)
