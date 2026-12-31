
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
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
    if "def " in reply or "print(" in reply or "import " in reply:
        return reply.strip()
    return None


def caesar_decrypt(text):
    """Decrypt a Caesar cipher text."""
    # First, normalize: remove any leading/trailing whitespace
    text = text.strip()
    
    # Try both uppercase and lowercase
    for shift in range(1, 26):
        decrypted = []
        for c in text:
            if c.isupper():
                decrypted.append(chr((ord(c) - ord('A') - shift) % 26 + ord('A')))
            elif c.islower():
                decrypted.append(chr((ord(c) - ord('a') - shift) % 26 + ord('a')))
            else:
                decrypted.append(c)
        candidate = ''.join(decrypted)
        
        # Score based on common English bigrams and words
        words = candidate.split()
        common_words = set(['the', 'and', 'a', 'to', 'in', 'is', 'of', 'it', 'for', 'on', 'that', 'he', 'was', 'with', 'as', 'at', 'by', 'this', 'from', 'are', 'but', 'not', 'what', 'all', 'were', 'when', 'your', 'you', 'have', 'had', 'his', 'they', 'be', 'has', 'would', 'there', 'their', 'will', 'one', 'who', 'which', 'said', 'if', 'then', 'so', 'just', 'about', 'how', 'been', 'more', 'like', 'her', 'him', 'me', 'my', 'our', 'out', 'up', 'very', 'can', 'do', 'does', 'did', 'get', 'go', 'got', 'here', 'into', 'its', 'may', 'might', 'must', 'no', 'nor', 'now', 'off', 'once', 'only', 'or', 'other', 'over', 'own', 'put', 'really', 'right', 'she', 'should', 'some', 'such', 'take', 'than', 'them', 'these', 'those', 'through', 'too', 'under', 'until', 'upon', 'us', 'want', 'we', 'well', 'went', 'where', 'whom', 'why', 'within', 'without', 'yet'])
        score = sum(1 for w in words if w.lower() in common_words)
        
        # Also check bigrams
        bigrams = set(['th', 'he', 'in', 'er', 'an', 're', 'on', 'at', 'en', 'nd', 'ti', 'es', 'or', 'te', 'of', 'ed', 'is', 'it', 'al', 'ar', 'st', 'to', 'nt', 'ng', 'se', 'ha', 'as', 'ou', 'io', 'le', 've', 'co', 'me', 'de', 'hi', 'ri', 'ro', 'ic', 'ne', 'ea', 'ra', 'ce', 'li', 'ch', 'll', 'be', 'ma', 'si', 'om', 'ur', 'el', 'la', 'pe', 'lo', 'ct', 'ss', 've', 'et', 'ac', 'il', 'nt', 'rd', 'rs', 'ck', 'ey', 'ow', 'ay', 'ta', 'ar', 'ge', 'fi', 'wh', 'ho', 'pr', 'su', 'un', 'di', 'tr', 'po', 're', 'ke', 'ca', 'mi', 'pa', 'ju', 'wa', 'bo', 'na', 'ba', 'ga', 'da', 'fa', 'ha', 'ka', 'la', 'ma', 'na', 'pa', 'ra', 'sa', 'ta', 'ua', 'va', 'wa', 'xa', 'ya', 'za'])
        for i in range(len(candidate) - 1):
            if candidate[i:i+2].lower() in bigrams:
                score += 0.5
        
        if score >= 3:
            return candidate
    
    return None


def is_caesar_task(task):
    """Check if the task involves a Caesar cipher."""
    task_lower = task.lower()
    return 'caesar' in task_lower or 'decrypt' in task_lower or 'cipher' in task_lower


def extract_caesar_text(task):
    """Extract the cipher text from a Caesar cipher task."""
    import re
    # Look for patterns like "Decrypt this Caesar cipher text: XXXX"
    # or "Decrypt the following: XXXX"
    
    # Try to find the cipher text - usually after a colon or in quotes
    # Look for uppercase text blocks
    lines = task.split('\n')
    for line in lines:
        stripped = line.strip()
        if stripped:
            # Check if it contains mostly uppercase letters
            alpha_chars = [c for c in stripped if c.isalpha()]
            if alpha_chars:
                upper_count = sum(1 for c in alpha_chars if c.isupper())
                if upper_count / len(alpha_chars) > 0.6 and len(stripped) > 5:
                    # This might be the cipher text
                    # Extract just the uppercase part
                    match = re.search(r'([A-Z\s]+)', stripped)
                    if match:
                        return match.group(1).strip()
    
    # Fallback: look for the last line or a line with mostly uppercase
    for line in reversed(lines):
        stripped = line.strip()
        if stripped and len(stripped) > 5:
            alpha_chars = [c for c in stripped if c.isalpha()]
            if alpha_chars:
                upper_count = sum(1 for c in alpha_chars if c.isupper())
                if upper_count / len(alpha_chars) > 0.6:
                    return stripped
    
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Check for Caesar cipher
    if is_caesar_task(task):
        cipher_text = extract_caesar_text(task)
        if cipher_text:
            decrypted = caesar_decrypt(cipher_text)
            if decrypted:
                return decrypted
    
    # Strategy 1: Ask small model to write a Python program that prints the answer
    prompt1 = (
        "Write a complete Python program that solves the task below. "
        "The program must print ONLY the final answer to stdout, with no extra text, no explanation, no labels.\n"
        "Use standard library only. Be careful with arithmetic - use Python to compute, don't do math in your head.\n"
        "For hex numbers, include the '0x' prefix and use lowercase letters.\n"
        "For base conversions, use int() with base parameter and implement conversion manually.\n"
        "For relationships/family questions, determine the relationship and print just that one word.\n\n"
        "Task: " + task + "\n\n"
        "Python program (print only the answer):"
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=350)
    code1 = extract_code(reply1)
    
    if code1:
        result1 = env.python(code1)
        stdout1 = result1.get("stdout", "").strip()
        stderr1 = result1.get("stderr", "").strip()
        
        if stdout1:
            return stdout1
    
    # Strategy 2: More specific prompt emphasizing computation
    prompt2 = (
        "You must write a Python program to compute the answer. Do NOT do mental math. "
        "Write code that uses Python's built-in functions or standard library to compute the result. "
        "The program should print exactly one line: the final answer.\n"
        "For fractions, use from fractions import Fraction and print as 'numerator/denominator'.\n"
        "For hex, print with 0x prefix and lowercase letters (e.g., 0x48f40).\n"
        "For base conversions: to convert from base N, use int(number_string, N). "
        "To convert to base M, write a loop dividing by M.\n"
        "For family/relationship questions, parse the relationships and determine the answer.\n\n"
        "Task: " + task + "\n\n"
        "Write the Python program:"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        stderr2 = result2.get("stderr", "").strip()
        
        if stdout2:
            return stdout2
    
    # Strategy 3: Direct answer as fallback
    prompt3 = (
        "Solve this task. Reply with ONLY the final answer on one line, no explanation, no punctuation unless part of the answer.\n"
        "For hex numbers, include the '0x' prefix.\n"
        "For relationships, reply with just the relationship word (e.g., sister, brother, mother, father).\n\n"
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
        "9. Make sure hex answers include the '0x' prefix\n"
        "10. For family relationship questions, have the model write code to parse relationships and determine the answer\n\n"
        + failure_analysis + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)
