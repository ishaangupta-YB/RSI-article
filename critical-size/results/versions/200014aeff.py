
"""Version 1, auto-improved."""
import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    idx = reply.find(f"{FENCE}python")
    if idx == -1:
        # Try to find just one backtick block if format is loose
        first_backtick = reply.find("`")
        if first_backtick != -1:
            end_backtick = reply.rfind("`\n", first_backtick)
            if end_backtick != -1:
                return reply[first_backtick:end_backtick+1]
        raise ValueError("no code block found")
    
    # Standard extraction from the first ```python block
    start = idx + len(f"{FENCE}python")
    end = reply.find(f"{FENCE}\n", start)
    if end == -1:
        end = reply.find(f"{FENCE}\n", start + 1) # Catch if newline is missing in trigger
        if end == -1: end = len(reply)
    
    code = reply[start:end].strip()
    
    # Fallback: try to find ANY python block if the specific one fails parsing
    if "def solve" not in code or "def improve" not in code:
        blocks = [p for p in reply.split(f"{FENCE}python") if p.strip()]
        if blocks:
            code = blocks[0].split(f"{FENCE}\n")[0].strip()
    
    if "def solve" not in code or "def improve" not in code:
        raise ValueError("no valid functions found")
    return code


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Try to detect and handle math/arithmetic tasks using Python's arbitrary precision
    if "base" in task.lower() or "convert" in task.lower() or "times" in task.lower() or "((\d" in task or "hex" in task.lower():
        try:
            # Attempt to extract an expression or conversion logic
            # Pattern for "base X number ... to base Y"
            m = re.search(r'base-(\d+)\s+(\d+)\s+to?\s+base-(\d+)', task, re.IGNORECASE)
            if m:
                b_in, n, b_out = map(int, m.groups())
                # Convert to decimal, then to target base
                dec_val = int(n, b_in)
                if b_out > 10:
                    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
                else:
                    digits = "0123456789"
                if dec_val == 0:
                    res = "0"
                else:
                    res = ""
                    while dec_val > 0:
                        res = digits[dec_val % b_out] + res
                        dec_val //= b_out
                return res
            
            # Pattern for arithmetic expression like ((...))
            m = re.search(r'\(\(([^)]+)\)\)', task)
            if m:
                expr = m.group(1)
                # Clean up spaces and ensure 0x is handled if needed, though python handles 0x
                # Evaluate safely? Only standard lib. We assume inputs are valid for eval in this context
                # But to be safer against "signed integers" requirement in prompt:
                # The prompt specifically asked for negative reply as negative value, not two's comp.
                # Python's eval handles this naturally for standard representation.
                # However, if the result is huge, we just return it.
                # If the task implies hex output (e.g., "Reply only with the final hexadecimal value"), we need to format.
                if "hex" in task.lower():
                    res = eval(expr)
                    if isinstance(res, int):
                        if res < 0:
                            # Format negative hex: -0x...
                            return f"-0x{abs(res):x}"
                        return f"0x{res:x}"
                    return str(res)
                
                # If no specific format requested, just eval
                return str(eval(expr))

            # Pattern for "How many times does the letter ... appear"
            m = re.search(r'How many times does the letter "([^"]+)" appear in the text: "(.+)"', task, re.IGNORECASE)
            if m:
                char, text = m.groups()
                return str(text.lower().count(char.lower()))
            
            # Pattern for Caesar cipher
            if "caesar" in task.lower() or "decrypt" in task.lower() or "cipher" in task.lower():
                # Simple heuristic: shift until readable. 
                # Since we can't call big model here, we try common shifts or use a small model to check intelligibility?
                # Actually, let's use the small model to decrypt if regex fails, but we have 3 calls.
                # Let's try to extract the text first.
                m = re.search(r'Decrypt this\s+(Caesar\s+cipher\s+text)?:(.+)', task, re.IGNORECASE)
                if m:
                    text = m.group(2)
                    # Try all 26 shifts
                    best_shift = 0
                    best_text = text
                    for shift in range(1, 27):
                        dec = ""
                        for c in text:
                            if c.isalpha():
                                base = ord('A') if c.isupper() else ord('a')
                                dec += chr((ord(c) - base - shift) % 26 + base)
                            else:
                                dec += c
                        # Heuristic: count spaces and common letters? Too complex for small model without prompt.
                        # Let's use the small model to verify if "best_text" makes sense.
                        # Actually, the small model is unreliable at spelling but decent at logic.
                        # Let's just try the most likely shift based on word length consistency?
                        # Fallback: Use small model to decrypt.
                        prompt_dec = f"Decrypt this Caesar cipher: {text}. Return only the text."
                        try:
                            dec_ans = env.small(prompt_dec, max_tokens=200)
                            # Extract text from answer if possible
                            if text in dec_ans:
                                # Maybe shift was wrong
                                pass
                            
                            # If we can't be sure, let's try a specific shift that usually works for these puzzles (often A->E or similar)
                            # Or just return the result of the most likely shift (A->T is common in examples, but unknown here).
                            # Let's try shift 0 to 26 and pick the one with most words of length >= 4?
                            words = [w for w in dec.split() if len(w) > 1]
                            score = len(words)
                            if score > best_shift_score:
                                best_shift_score = score
                                best_text = dec
                        except:
                            pass
                    
                    # If heuristic failed, try small model
                    if best_text == text:
                        return env.small(f"Decrypt: {text}")
                    return best_text
            elif "decrypt" in task.lower():
                 # Generic fallback
                 return env.small(f"Decrypt: {task}")

        except Exception:
            pass

    # 2. Fallback to small model for general reasoning
    prompt = task + "\n\nReply with only the final answer."
    return env.small(prompt, max_tokens=350)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Analyze report to understand failure modes
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct prompt for the big model to help us improve
    cases_str = ""
    for r in wrong:
        cases_str += f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n---\n"
    
    prompt = f"""
You are an AI agent that rewrites its own source code to solve tasks better.
Your current code is:

{source}

Here are the tasks you got wrong:
{cases_str}

Analyze these failures and the rules of the environment.
The environment has:
- env.small: Fast, weak model. Unreliable at math/spelling. Decent at writing short code.
- env.python: Runs Python code. Standard lib only.
- env.big: Strong model, expensive, use sparingly inside improve().
- env.trial: Tests code on practice tasks.

Current failures:
1. Base conversion (66 base 8 to 5): Expected 204, Got 1111. (Logic: 66_8 = 54_10. 54/5=10 rem 4, 10/5=2 rem 0, 2/5=0 rem 2 -> 204). Small model failed mental math.
2. Count letters: Expected 3, Got 1. (Small model likely miscounted).
3. Big integer arithmetic: Expected 0x..., Got -0x3. (Small model failed huge math).
4. Caesar cipher: Decryption failed.

Your goal: Rewrite the code so solve() handles these specific types (arithmetic, base conversion, counting, simple decryption) using Python's capabilities via env.python(), rather than relying on env.small() for calculation.

Requirements for the new code:
1. Keep 'extract', 'solve', and 'improve' functions with same signatures.
2. In solve():
   - Detect if the task is a math/arithmetic problem (look for 'times', 'base', 'convert', 'hex', or mathematical notation).
   - If so, use env.python() to evaluate string expressions or perform conversions manually with a Python script.
   - For base conversion: Write a small Python script to convert base N to base M.
   - For counting: Use Python's string methods.
   - For Caesar cipher: Try to detect shift or use a naive brute force of 26 shifts in Python, checking for common English words (length > 3).
   - Only use env.small() as a last resort or for very simple text extraction.
3. In improve():
   - Use env.big() to reason about the mistakes and write robust logic.
   - Use env.trial() if necessary to test your new logic on the specific failure cases before returning.

Return ONLY the new Python code inside a ```python code block.
"""

    response = env.big(prompt)
    
    # Extract code from response
    code_block_start = response.find("```python")
    code_block_end = response.rfind("```")
    
    if code_block_start == -1:
        # Try generic backtick
        code_block_start = response.find("```")
        code_block_end = response.rfind("```", code_block_start + 3)
    
    if code_block_start != -1 and code_block_end != -1:
        new_source = response[code_block_start+3:code_block_end].strip()
    else:
        new_source = response.strip()
    
    # Basic validation
    if "def solve" not in new_source or "def improve" not in new_source:
        # If extraction failed, try to just return the raw response hoping the model formatted it differently
        # But we need functions. Let's assume the model will try again or we just return what we got.
        # For safety, let's try to run a trial if we have budget, but we don't have env.trial outside improve loop logic really.
        # We'll just return the extracted part.
        pass

    return new_source
