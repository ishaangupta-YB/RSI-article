
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        raise ValueError("no file in the reply")
    # Try to extract the full Python block, including nested ones
    blocks = []
    # First, try the full content after the first fence
    full_content = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
    try:
        compile(full_content, "agent.py", "exec")
        if "def solve" in full_content and "def improve" in full_content:
            return full_content
    except (SyntaxError, ValueError):
        pass

    # Then try individual blocks
    for p in parts:
        try:
            content = p.split(FENCE, 1)[0]
            if content.strip() and "def solve" in content and "def improve" in content:
                try:
                    compile(content, "agent.py", "exec")
                    return content
                except (SyntaxError, ValueError):
                    continue
        except:
            continue
    return full_content  # fallback


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Use small model with clear instruction to avoid hallucination
    prompt = (
        "You are an agent that answers tasks precisely. "
        "Reply with only the final answer, no explanation or code.\n\n"
        "Task: " + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    # Clean up the response to extract just the answer
    import re
    match = re.search(r"^(.+)$", reply.strip(), re.MULTILINE)
    if match:
        response = match.group(1)
        # Remove any extra context or code
        response = response.strip()
        # Try to detect if it's a number or hex, and ensure proper formatting
        if response.startswith("0x"):
            return response
        # Check if it's a valid number (e.g., base conversion)
        if response.isdigit() or (response.startswith('-') and response[1:].isdigit()):
            return response
        # If it's a simple string, just return it
        return response
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] 
        for r in wrong
    )
    
    # Enhance the prompt to guide better reasoning and error correction
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nINSTRUCTIONS FOR IMPROVEMENT:\n"
        "1. Fix base conversion errors by using proper math (e.g., repeated division)\n"
        "2. Correct string counting with exact character matching (case-sensitive)\n"
        "3. Handle hexadecimal multiplication correctly with proper bit-level arithmetic\n"
        "4. Decrypt Caesar ciphers by computing shift and applying it to each letter\n"
        "5. Ensure all outputs are clean and match expected format exactly (e.g., '0x...' not '-0x')\n"
        "6. Use the small model only for reasoning, and validate with exact matches\n"
        "7. Avoid hallucination: always verify results with logic, not just pattern matching\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use big model to generate improved code
    try:
        reply = env.big(prompt, temperature=0.7)
        # Extract the correct Python block from the response
        return extract(reply)
    except Exception as e:
        # Fallback: return original source if big model fails
        return source
