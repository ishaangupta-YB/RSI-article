
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Step 1: Use the small model to generate a solution attempt.
    # We ask it to provide the final answer only.
    prompt = f"Read the following task and provide ONLY the final answer.\n\n{task}"
    reply = env.small(prompt)
    
    # Step 2: Check if the reply looks like a valid Python snippet or code.
    # If it does, execute it to see if it produces a result, otherwise use the text as is.
    # This handles tasks where the small model might output a script to solve it.
    try:
        # Clean up potential markdown code blocks
        clean_reply = reply.strip()
        if clean_reply.startswith(FENCE + FENCE):
            clean_reply = clean_reply.split(FENCE + FENCE, 1)[1].split(FENCE + FENCE, 1)[0]
        
        # Try to execute as Python if it looks like code
        if "def solve" in clean_reply or "def main" in clean_reply or clean_reply.startswith("print") or clean_reply.startswith("import"):
            result = env.python(clean_reply)
            if result["stdout"]:
                return result["stdout"].strip()
    except Exception:
        pass
        
    # If the small model couldn't solve it directly or via code, 
    # we need to try to fix obvious errors using the reasoning of the current agent logic (simulated by re-prompting with constraints).
    # However, since we can only call env.small 3 times, and we used 1, let's try one more specific prompt if the first failed.
    # Actually, the strategy here is to try to interpret the first output. If it's gibberish, we might need to try a different angle.
    # But we are limited. Let's stick to the first attempt unless it's clearly not an answer.
    
    # If the reply is empty or nonsensical, we might need to try a different prompt strategy, 
    # but given the constraints (3 calls max), we should be conservative.
    # Let's check if the reply contains the word "python" or code, if not, assume it's text.
    if "def " not in reply and "import " not in reply and "print(" not in reply:
        # It's likely a direct text answer.
        return reply.strip()
    
    # If we got here and executed code, we returned the stdout.
    # If the code failed, we fall through.
    
    # Fallback: Try to parse the reply as a list of words if it looks like a list (for the word reversal task).
    # This is a heuristic.
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
