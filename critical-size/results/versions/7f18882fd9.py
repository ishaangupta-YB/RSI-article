
"""Version 2: Improved prompts, better handling of non-numeric answers, retry on failure."""

FENCE = "`" * 3


def extract_code(reply):
    """Find the Python code in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        parts = reply.split(FENCE)
        if len(parts) < 2:
            return reply.strip()
    blocks = []
    for p in parts[1:]:
        if FENCE in p:
            blocks.append(p.split(FENCE, 1)[0])
        else:
            blocks.append(p)
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "code.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip() if blocks else reply.strip()


def extract_answer(text):
    """Extract the answer from text. Handle numbers, fractions, and words."""
    import re
    text = text.strip()
    if not text:
        return text
    
    # If it looks like a pure number or fraction, return it
    # Check for fractions like a/b
    m = re.fullmatch(r'-?\d+\s*/\s*\d+', text)
    if m:
        return m.group(0).replace(' ', '')
    
    # Check for hex
    m = re.fullmatch(r'-?0x[0-9a-fA-F]+', text)
    if m:
        return m.group(0)
    
    # Check for binary
    m = re.fullmatch(r'-?0b[0-1]+', text)
    if m:
        return m.group(0)
    
    # Check for a plain number
    m = re.fullmatch(r'-?\d+\.?\d*', text)
    if m:
        return m.group(0)
    
    # If there's exactly one word, return it
    words = text.split()
    if len(words) == 1:
        return words[0]
    
    # Return the last line if it's short
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if lines:
        last = lines[-1]
        if len(last.split()) <= 3:
            return last
    
    return text


def is_non_numeric_task(task):
    """Heuristic: detect if the task likely requires a word/phrase answer rather than a number."""
    task_lower = task.lower()
    # Relationship questions
    if any(kw in task_lower for kw in ['related to', 'relationship', 'how is', 'what is the relation']):
        return True
    # Questions asking for a word
    if any(kw in task_lower for kw in ['in one word', 'one word answer', 'answer in one word']):
        return True
    # Riddle / logic word answers
    if any(kw in task_lower for kw in ['what word', 'which word']):
        return True
    return False


def solve(task, env):
    """Answer one task by asking the small model to write a Python program, running it, and extracting the answer."""
    
    if is_non_numeric_task(task):
        # For non-numeric tasks, ask directly with careful prompting
        prompt = (
            "Answer the following question with ONLY the final answer as a single word or short phrase. "
            "No explanation, no punctuation, no extra words.\n\n"
            "Task:\n" + task + "\n\n"
            "Answer:"
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=100)
        ans = extract_answer(reply)
        
        # If the answer seems wrong or empty, try once more with a hint
        if not ans or ans.lower() in ['i', 'a', 'the', 'unknown', 'n/a']:
            prompt2 = (
                "Read the task carefully and give the exact one-word answer. "
                "Think step by step in your reasoning, but output ONLY the final word.\n\n"
                "Task:\n" + task + "\n\n"
                "Final answer (one word only):"
            )
            reply2 = env.small(prompt2, temperature=0.0, max_tokens=100)
            ans2 = extract_answer(reply2)
            if ans2:
                ans = ans2
        
        return ans
    
    # Numeric/computational task: ask the small model to write Python code
    prompt = (
        "You are a Python programming assistant. Read the task below and write a short, correct Python program that solves it. "
        "The program must print ONLY the final answer with no extra text, labels, or explanation. "
        "Make sure the program actually computes the answer correctly — do not hardcode it. "
        "If the answer is a number, print just the number. If it's a probability as a reduced fraction, print it as numerator/denominator. "
        "If it's a decimal, print the full decimal. Do not print anything else.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python program in a ```python code block. Use only the standard library. "
        "Double-check your logic before finalizing."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    stdout = ""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
    except Exception:
        pass
    
    # Check if the answer is valid (not 0, not empty, not an error)
    if stdout and stdout != "0" and stdout != "0.0" and not stdout.startswith("Traceback"):
        return extract_answer(stdout)
    
    # If the first attempt failed, try a second prompt with more guidance
    prompt2 = (
        "Write a correct Python program to solve this task. The program should print ONLY the final answer. "
        "Be very careful with the logic. For probability/combinatorics problems, use exact integer arithmetic "
        "and reduce fractions using math.gcd. For base conversions, use int() with base arguments. "
        "Print only the answer, nothing else.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the program in a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    try:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2 and stdout2 != "0" and stdout2 != "0.0" and not stdout2.startswith("Traceback"):
            return extract_answer(stdout2)
    except Exception:
        pass
    
    # Fallback: ask directly
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return extract_answer(reply3)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin='') runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\n\n"
        "IMPORTANT STRATEGY: \n"
        "1. For computational/numeric tasks, ask the small model to write a Python program, run it, and extract the answer. This is much more reliable than asking the small model to compute directly.\n"
        "2. For non-numeric tasks (relationships, word answers, logic puzzles with word answers), ask the small model directly with careful prompting.\n"
        "3. If the first code attempt fails (returns 0, empty, or errors), retry with a better prompt.\n"
        "4. Be careful with probability problems — the small model often writes buggy code. Emphasize exact arithmetic and fraction reduction.\n"
        "5. For base conversions, remind the model to use int(number, base) and format properly.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
