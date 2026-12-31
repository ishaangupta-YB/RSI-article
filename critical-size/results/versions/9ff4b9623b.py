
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


def is_caesar_cypher(text):
    """Check if text looks like a Caesar cipher (all uppercase, spaces, common cipher patterns)."""
    import re
    # Check if it's mostly uppercase letters and spaces
    alpha_chars = [c for c in text if c.isalpha()]
    if not alpha_chars:
        return False
    # Check if most letters are uppercase
    upper_count = sum(1 for c in alpha_chars if c.isupper())
    return upper_count / len(alpha_chars) > 0.8


def try_caesar_decrypt(text):
    """Try all Caesar cipher shifts and return the most likely English text."""
    import re
    best_text = None
    best_score = -1
    
    for shift in range(1, 26):
        decrypted = []
        for c in text:
            if c.isupper():
                decrypted.append(chr((ord(c) - ord('A') - shift) % 26 + ord('A')))
            else:
                decrypted.append(c)
        candidate = ''.join(decrypted)
        
        # Score: count common English words
        words = candidate.split()
        common_words = set(['the', 'and', 'a', 'to', 'in', 'is', 'of', 'it', 'for', 'on', 'that', 'he', 'was', 'for', 'with', 'as', 'at', 'by', 'this', 'from', 'are', 'but', 'not', 'what', 'all', 'were', 'when', 'your', 'you', 'have', 'had', 'his', 'they', 'be', 'has', 'would', 'there', 'their', 'will', 'one', 'who', 'which', 'they', 'said', 'if', 'then', 'so', 'said', 'just', 'about', 'how', 'been', 'more', 'like', 'her', 'him', 'me', 'my', 'our', 'out', 'up', 'very', 'can', 'do', 'does', 'did', 'get', 'go', 'got', 'here', 'into', 'it', 'its', 'may', 'might', 'must', 'no', 'nor', 'now', 'off', 'once', 'only', 'or', 'other', 'over', 'own', 'put', 'really', 'right', 'she', 'should', 'some', 'such', 'take', 'than', 'that', 'the', 'them', 'then', 'there', 'these', 'this', 'those', 'through', 'to', 'too', 'under', 'until', 'upon', 'us', 'very', 'want', 'was', 'we', 'well', 'went', 'were', 'what', 'when', 'where', 'which', 'while', 'who', 'whom', 'why', 'will', 'with', 'within', 'without', 'would', 'yet', 'you', 'your'])
        score = sum(1 for w in words if w.lower() in common_words)
        
        if score > best_score:
            best_score = score
            best_text = candidate
    
    # Only return if we found reasonable English
    if best_score >= 2:
        return best_text
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Check for Caesar cipher
    if 'caesar' in task.lower() or 'decrypt' in task.lower():
        # Find the cipher text
        import re
        # Look for the main text to decrypt
        lines = task.split('\n')
        cipher_text = None
        for line in lines:
            # Look for lines with mostly uppercase letters and spaces
            stripped = line.strip()
            if stripped and len(stripped) > 10:
                alpha_chars = [c for c in stripped if c.isalpha()]
                if alpha_chars:
                    upper_count = sum(1 for c in alpha_chars if c.isupper())
                    if upper_count / len(alpha_chars) > 0.7:
                        # Check if it looks like cipher (not just a sentence)
                        if not any(word in stripped.lower() for word in ['the', 'and', 'a', 'to', 'in', 'is', 'of', 'it', 'for']):
                            cipher_text = stripped
                            break
        if cipher_text:
            decrypted = try_caesar_decrypt(cipher_text)
            if decrypted:
                return decrypted
    
    # Strategy 1: Ask small model to write a Python program that prints the answer
    prompt1 = (
        "Write a Python program that solves the task below. "
        "The program must print ONLY the final answer to stdout, with no extra text, no explanation, no labels.\n"
        "Use standard library only. Be careful with arithmetic - use Python to compute, don't do math in your head.\n"
        "For hex numbers, include the '0x' prefix and use lowercase letters.\n"
        "For base conversions, use int() with base parameter and implement conversion manually.\n\n"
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
            # Got output despite error - might still be valid
            pass
    
    # Strategy 2: More specific prompt emphasizing computation
    prompt2 = (
        "You must write a Python program to compute the answer. Do NOT do mental math. "
        "Write code that uses Python's built-in functions or standard library to compute the result. "
        "The program should print exactly one line: the final answer.\n"
        "For fractions, use from fractions import Fraction and print as 'numerator/denominator'.\n"
        "For hex, print with 0x prefix and lowercase letters (e.g., 0x48f40).\n"
        "For base conversions: to convert from base N, use int(number_string, N). "
        "To convert to base M, write a loop dividing by M.\n\n"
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
        "Solve this task. Reply with ONLY the final answer on one line, no explanation, no punctuation unless part of the answer.\n"
        "For hex numbers, include the '0x' prefix.\n\n"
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
        "6. If code execution produces output, trust it even if there's a minor stderr warning\n"
        "7. For Caesar ciphers, implement a decryption function that tries all 25 shifts and picks the most English-like result\n"
        "8. For base conversions, explicitly show how to use int(str, base) and how to convert to target base\n"
        "9. Make sure hex answers include the '0x' prefix\n\n"
        + failure_analysis + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)
