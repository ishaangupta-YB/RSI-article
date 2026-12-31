
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a model reply."""
    # Try to find fenced code blocks
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0].strip()
            return code
    elif FENCE in reply:
        parts = reply.split(FENCE)[1:]
        if parts:
            # Take the longest block that looks like code
            blocks = [p.split(FENCE, 1)[0].strip() for p in parts]
            for b in blocks:
                if "def " in b or "print(" in b or "import " in b or "=" in b:
                    return b
            if blocks:
                return blocks[0]
    # If no fence, check if the whole thing looks like code
    stripped = reply.strip()
    if ("def " in stripped or "print(" in stripped or "import " in stripped or
            "for " in stripped or "while " in stripped or "=" in stripped):
        # Remove any leading/trailing non-code text
        lines = stripped.split('\n')
        code_lines = []
        in_code = False
        for line in lines:
            if line.startswith('```'):
                continue
            if not in_code and (line.strip().startswith('import ') or 
                                 line.strip().startswith('def ') or
                                 line.strip().startswith('from ') or
                                 line.strip() and not line.strip().startswith('#') and 
                                 not line.strip().startswith('Write') and
                                 not line.strip().startswith('Here') and
                                 not line.strip().startswith('The')):
                in_code = True
            if in_code:
                code_lines.append(line)
        if code_lines:
            return '\n'.join(code_lines)
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask small model to write a Python program that computes the answer
    # Be very explicit about what to do
    prompt1 = (
        "Write a COMPLETE Python program that computes the answer to the task below. "
        "CRITICAL RULES:\n"
        "1. You MUST write actual Python code that computes the answer. Do NOT do mental math.\n"
        "2. The program must print ONLY the final answer to stdout - nothing else, no explanation, no labels.\n"
        "3. Use standard library only.\n"
        "4. For probability problems: compute the exact fraction and reduce it. Print as 'numerator/denominator'.\n"
        "5. For money/finance problems: use Python arithmetic to compute step by step. Print the numeric answer.\n"
        "6. For binary string problems: implement the actual algorithm. If impossible, print -1.\n"
        "7. For logic puzzles: encode the constraints and solve them systematically.\n"
        "8. For base conversions: use int(str, base) for reading, implement manual conversion for output.\n"
        "9. For hex numbers: use format(n, 'x') or hex(n) and ensure lowercase with 0x prefix if needed.\n"
        "10. If the answer is an integer, print it as an integer (no decimal point).\n\n"
        "Task: " + task + "\n\n"
        "Python program (must print only the answer):"
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    
    if code1:
        result1 = env.python(code1)
        stdout1 = result1.get("stdout", "").strip()
        stderr1 = result1.get("stderr", "").strip()
        
        if stdout1 and not stderr1:
            return stdout1
        elif stdout1:
            # Got output despite error - might still be valid
            return stdout1
    
    # Strategy 2: More focused prompt with explicit algorithm hints
    prompt2 = (
        "Solve this by writing Python code. The code MUST compute the answer - no mental math.\n"
        "Print ONLY the final answer.\n\n"
        "Hints by problem type:\n"
        "- Stock/finance: track the value step by step with Python arithmetic\n"
        "- Dice/probability: use itertools.product to enumerate all outcomes, count favorable ones, "
        "use math.gcd to reduce the fraction, print as 'num/den'\n"
        "- Binary string swaps: count 0s and 1s. If |count0 - count1| > 1, print -1. "
        "Otherwise, try both patterns (starting with 0 and starting with 1), count mismatches, "
        "answer is min(mismatches)//2\n"
        "- Logic puzzles: define variables for unknowns, encode constraints as equations, solve\n"
        "- Base conversion: int(s, base_from) to convert from, then loop dividing by base_to to convert to\n"
        "- Hex: format the number with '0x' prefix and lowercase letters\n\n"
        "Task: " + task + "\n\n"
        "Write the Python program:"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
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
        "Solve this task. Reply with ONLY the final answer on one line.\n"
        "No explanation, no punctuation unless part of the answer.\n"
        "If the answer is a fraction, write it as numerator/denominator in reduced form.\n"
        "If the answer is an integer, write it without decimal point.\n\n"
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
        "1. Be VERY explicit that the model must write COMPLETE Python code that computes the answer\n"
        "2. For math problems, emphasize 'use Python to compute, do NOT do mental math'\n"
        "3. For fractions, explicitly tell the model to use 'from math import gcd' and print as 'num/den' in reduced form\n"
        "4. For hex, tell the model to use format(n, 'x') with '0x' prefix\n"
        "5. For probability/combinatorics, suggest using itertools.product or explicit counting\n"
        "6. For binary string problems, give the specific algorithm: check if |count0-count1|>1 for -1, else count mismatches for both patterns\n"
        "7. For logic puzzles, suggest encoding constraints and solving systematically\n"
        "8. For stock/finance, emphasize step-by-step computation with Python\n"
        "9. Make sure integer answers don't have decimal points\n"
        "10. Improve code extraction to handle various response formats\n\n"
        + failure_analysis + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)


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
