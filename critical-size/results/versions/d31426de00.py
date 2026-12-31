
"""Version 2: Improved agent with better solve() strategy."""

import re
import string
import sys

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a model reply."""
    if not reply:
        return None
    # Try to find code blocks
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0].strip()
            return code
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            code = parts[i].strip()
            # Remove language tag if present
            if code.startswith("python"):
                code = code[len("python"):].strip()
            if code:
                return code
    # If no fences, maybe the whole thing is code
    if "def " in reply or "print(" in reply or "import " in reply or "for " in reply:
        # Try to find a block of code
        lines = reply.strip().split('\n')
        code_lines = []
        in_code = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith('#') and not in_code:
                continue
            if any(stripped.startswith(kw) for kw in ['import ', 'from ', 'def ', 'for ', 'if ', 'while ', 'print(', 'x =', 'y =', 'result', 'ans', 'total', 'count']):
                in_code = True
            if in_code:
                code_lines.append(line)
        if code_lines:
            return '\n'.join(code_lines)
        return reply.strip()
    return None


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
    if blocks:
        return blocks[0]
    raise ValueError("no valid file in reply")


def is_english_like(text):
    """Heuristic: does this text look like English?"""
    if not text:
        return 0.0
    text = text.lower()
    common_words = set(['the', 'and', 'his', 'her', 'was', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'had', 'her', 'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his', 'how', 'man', 'new', 'now', 'old', 'see', 'two', 'way', 'who', 'boy', 'did', 'its', 'let', 'put', 'say', 'she', 'too', 'use'])
    words = re.findall(r'[a-z]+', text)
    if not words:
        return 0.0
    matches = sum(1 for w in words if w in common_words)
    return matches / len(words)


def try_caesar_cipher(text):
    """Try all Caesar cipher shifts and return the most English-like result."""
    best_score = -1
    best_result = ""
    for shift in range(26):
        result = []
        for c in text:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                result.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                result.append(c)
        candidate = ''.join(result)
        score = is_english_like(candidate)
        if score > best_score:
            best_score = score
            best_result = candidate
    return best_result


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Special case: Caesar cipher detection
    if 'caesar' in task.lower() or 'decrypt' in task.lower() and 'cipher' in task.lower():
        # Extract the cipher text
        # Look for the text to decrypt
        lines = task.split('\n')
        cipher_text = ""
        for line in lines:
            if 'decrypt' in line.lower() or 'cipher' in line.lower():
                # The text is usually after a colon or in quotes
                match = re.search(r'[:\s]+([A-Z\s]+)', line)
                if match:
                    cipher_text = match.group(1).strip()
                    break
        if not cipher_text:
            # Try to find all-caps text
            for line in lines:
                if line.strip() and all(c.isalpha() or c.isspace() for c in line.strip()) and len(line.strip()) > 10:
                    cipher_text = line.strip()
                    break
        if cipher_text:
            result = try_caesar_cipher(cipher_text)
            if result and is_english_like(result) > 0.1:
                return result
            # Also try forward shift
            for shift in range(26):
                result2 = []
                for c in cipher_text:
                    if c.isalpha():
                        base = ord('A') if c.isupper() else ord('a')
                        result2.append(chr((ord(c) - base + shift) % 26 + base))
                    else:
                        result2.append(c)
                candidate = ''.join(result2)
                if is_english_like(candidate) > 0.15:
                    return candidate
            return result if result else ""
    
    # Strategy: ask the small model to write a Python program to solve the task
    prompt = (
        "Write a short, correct Python program that solves the following task. "
        "The program must print ONLY the final answer to stdout, nothing else. "
        "Do not print any explanation, labels, or extra text. "
        "Make sure all arithmetic is done in code, not by reasoning.\n\n"
        "Task: " + task + "\n\n"
        "Write just the Python code, no explanation, no markdown."
    )
    
    attempts = []
    
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            attempts.append(code)
    except Exception:
        pass
    
    # If first attempt failed or produced empty, try again with a more explicit prompt
    if not attempts:
        prompt2 = (
            "Write Python code to compute the answer. "
            "Print only the final answer. No explanation.\n\n"
            "Task: " + task
        )
        try:
            reply = env.small(prompt2, temperature=0.0, max_tokens=350)
            code = extract_code(reply)
            if code:
                attempts.append(code)
        except Exception:
            pass
    
    # Try running each attempt
    for code in attempts:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                # Verify the answer looks reasonable
                return stdout
        except Exception:
            continue
    
    # Fallback: ask directly for the answer
    try:
        answer = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=100)
        if answer and answer.strip():
            return answer.strip()
    except Exception:
        pass
    
    # Last resort: try to extract any number or hex from the task
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    # Analyze what went wrong to guide improvement
    analysis_prompt = (
        "I'm an agent that solves tasks. Here are some tasks I got wrong:\n\n" + cases + "\n\n"
        "What general strategies should my solve() function use to handle these types of tasks better? "
        "Be specific about what kind of Python code to generate for each type."
    )
    
    try:
        analysis = env.big(analysis_prompt, temperature=0.7)
    except Exception:
        analysis = ""
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n" + analysis
        + "\n\nKey improvements to make:\n"
        "1. In solve(), always try to write and run a Python program to compute the answer rather than relying on the small model to reason directly.\n"
        "2. Make the prompt for the small model very explicit about writing executable Python code that does the arithmetic.\n"
        "3. Handle edge cases in code extraction.\n"
        "4. If the first code attempt fails, try a different approach before falling back.\n"
        "5. For cipher tasks, try all shifts and pick the most English-like result.\n"
        "6. For base conversion, explicitly use int() and a conversion function.\n"
        "7. For hex/bitwise operations, make sure the code actually performs the operations.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract(reply)
