
"""Version 2: more robust task-type detection, better handling of common patterns."""

import re
import string

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without 'python' tag
        parts = reply.split(FENCE)
        if len(parts) >= 2:
            blocks = [p.strip() for p in parts[1::2]]
        else:
            raise ValueError("no file in the reply")
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    # Fallback: return first block that compiles
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip() if blocks else reply


def reverse_word(word):
    return word[::-1]


def caesar_decrypt(text, shift):
    result = []
    for c in text:
        if c.isupper():
            result.append(chr((ord(c) - ord('A') - shift) % 26 + ord('A')))
        elif c.islower():
            result.append(chr((ord(c) - ord('a') - shift) % 26 + ord('a')))
        else:
            result.append(c)
    return ''.join(result)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()

    # 1. Word reversal / spell backward
    if any(kw in task_lower for kw in ["spell this word backward", "reverse this word", "backward (example", "spell backwards", "reverse the word", "spell the word backward"]):
        # Extract the word - usually the last word or after a colon
        # Look for a single word at the end
        lines = task.strip().split('\n')
        # Try to find the word to reverse - usually the last standalone word
        # Remove the instruction part
        # Common patterns: "Spell this word backward (example: sun -> nus): metacoele"
        match = re.search(r'[:\-]\s*([a-zA-Z]+)\s*$', task.strip())
        if match:
            return reverse_word(match.group(1))
        # Try last word
        words = task.strip().split()
        if words:
            last = words[-1].strip('.,;:')
            if last.isalpha() and len(last) > 1:
                return reverse_word(last)
        return env.small(task + "\n\nReply with only the reversed word.").strip()

    # 2. Caesar cipher
    if "caesar" in task_lower or "decrypt this" in task_lower and "cipher" in task_lower:
        # Extract the cipher text
        # Usually after a colon or "text:"
        match = re.search(r'(?:text|cipher)[:\s]+([A-Z][A-Z\s]+)', task, re.IGNORECASE)
        if match:
            cipher = match.group(1).strip()
        else:
            # Try to find a block of uppercase letters
            match = re.search(r'([A-Z][A-Z\s]+(?:\.\s*)?)', task)
            if match:
                cipher = match.group(1).strip()
            else:
                # Last line or last part
                cipher = task.strip().split('\n')[-1].strip()
        
        # Try all 25 shifts and pick the one that looks most like English
        # Simple heuristic: count common English words
        best_shift = 0
        best_score = -1
        common_words = set("the of and to in is that it was for not by with as from at be this on have or an were but had are which their will one all would there been they when your can said each she did some could other should these us now no how what its about who than into them were just did also did".split())
        for shift in range(1, 26):
            decrypted = caesar_decrypt(cipher, shift)
            words = decrypted.lower().split()
            score = sum(1 for w in words if w in common_words)
            if score > best_score:
                best_score = score
                best_shift = shift
        return caesar_decrypt(cipher, best_shift)

    # 3. Base conversion
    if "base-" in task_lower or "base " in task_lower and "convert" in task_lower:
        # Extract source number, source base, target base
        match = re.search(r'base[-\s](\d+)\s+number\s+(\w+)\s+to\s+base[-\s](\d+)', task, re.IGNORECASE)
        if not match:
            match = re.search(r'base[-\s](\d+)\s+(\w+)\s+to\s+base[-\s](\d+)', task, re.IGNORECASE)
        if not match:
            # Try another pattern
            match = re.search(r'convert\s+(?:the\s+)?base[-\s]?(\d+)\s+number\s+(\w+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
        if match:
            src_base = int(match.group(1))
            num_str = match.group(2)
            tgt_base = int(match.group(3))
            
            # Convert to decimal
            try:
                dec_val = int(num_str, src_base)
            except ValueError:
                # Maybe it uses letters
                dec_val = int(num_str.lower(), src_base)
            
            # Convert to target base
            if tgt_base == 10:
                return str(dec_val)
            
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            if dec_val == 0:
                return "0"
            
            negative = dec_val < 0
            dec_val = abs(dec_val)
            result = []
            while dec_val > 0:
                result.append(digits[dec_val % tgt_base])
                dec_val //= tgt_base
            result.reverse()
            answer = ''.join(result)
            if negative:
                answer = '-' + answer
            return answer
        
        # Fallback: ask small model to write code
        prompt = (
            "Write a short Python program that solves this base conversion problem. "
            "Use int(number, base) to convert to decimal, then manually convert to target base using digits '0123456789abcdefghijklmnopqrstuvwxyz'. "
            "Print only the final answer.\n"
            + task
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    return stdout
            except Exception:
                pass
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 4. Hexadecimal arithmetic
    if "hexidecimal" in task_lower or "hexadecimal" in task_lower or "0x" in task:
        # Extract the expression
        match = re.search(r'((?:0x[0-9a-fA-F]+\s*\*\s*)+0x[0-9a-fA-F]+)', task)
        if not match:
            match = re.search(r'\((.+?)\)', task)
        
        # Try to extract and compute
        # Look for hex numbers and operators
        hex_nums = re.findall(r'0x[0-9a-fA-F]+', task)
        if hex_nums:
            # Reconstruct expression from the task
            # Find the expression part
            expr_match = re.search(r'\((.+)\)', task)
            if expr_match:
                expr = expr_match.group(1)
                # Replace 0x hex numbers with int() calls
                # Actually, Python handles 0x natively
                code = f"print(hex(eval('{expr}')))"
                try:
                    result = env.python(code)
                    stdout = result.get("stdout", "").strip()
                    if stdout:
                        # Ensure 0x prefix
                        if not stdout.startswith("0x"):
                            stdout = "0x" + stdout
                        return stdout
                except Exception:
                    pass
            
            # Fallback: ask small model
            prompt = (
                "Write a Python program that evaluates this hex expression and prints the result with 0x prefix using hex(). "
                + task +
                "\n\nPrint only the final hex answer with 0x prefix."
            )
            reply = env.small(prompt, temperature=0.0, max_tokens=350)
            code = extract_code(reply)
            if code:
                try:
                    result = env.python(code)
                    stdout = result.get("stdout", "").strip()
                    if stdout:
                        if not stdout.startswith("0x"):
                            stdout = "0x" + stdout
                        return stdout
                except Exception:
                    pass
            return env.small(task + "\n\nReply with only the final hex answer with 0x prefix.").strip()

    # 5. Counting legs / arithmetic with known quantities
    if "legs" in task_lower or "how many legs" in task_lower:
        prompt = (
            "Write a short Python program that computes the total number of legs. "
            "Known legs: butterfly=6, dog=4, duck=2, cricket=6, tiger=4, cat=4, sheep=4, cockroach=6, "
            "horse=4, cow=4, pig=4, goat=4, chicken=2, goose=2, swan=2, penguin=2, "
            "spider=8, ant=6, bee=6, fly=6, beetle=6, mosquito=6, gnat=6, wasp=6, hornet=6, dragonfly=6, grasshopper=6, locust=6, "
            "crab=8, lobster=10, shrimp=10, prawn=10, squid=10, octopus=8, "
            "eagle=2, hawk=2, owl=2, parrot=2, pigeon=2, sparrow=2, robin=2, "
            "elephant=4, rhino=4, hippo=4, giraffe=4, zebra=4, lion=4, bear=4, wolf=4, fox=4, "
            "lizard=4, frog=4, toad=4, turtle=4, tortoise=4, "
            "bat=4, mouse=4, rat=4, rabbit=4, hamster=4, "
            "panda=4, koala=4, kangaroo=4, wombat=4, possum=4, "
            "camel=4, llama=4, alpaca=4, deer=4, antelope=4, "
            "crocodile=4, alligator=4, "
            "flatworm=0, jellyfish=0, snail=0, worm=0, fish=0, shark=0, whale=0, dolphin=0, snake=0.\n"
            "Here is the task: " + task +
            "\n\nPrint only the final numeric answer as an integer."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    # Extract just the number
                    nums = re.findall(r'\d+', stdout)
                    if nums:
                        return nums[-1]
                    return stdout
            except Exception:
                pass
        numbers = re.findall(r'\d+', reply)
        if numbers:
            return numbers[-1]
        return reply.strip()

    # 6. Binary string alternating swaps
    if "alternating" in task_lower and "binary" in task_lower:
        match = re.search(r'([01]{2,})', task)
        if match:
            s = match.group(1)
            n = len(s)
            zeros = s.count('0')
            ones = s.count('1')
            
            # Pattern A: 010101... (even indices are 0)
            mismatches_a = 0
            for i in range(n):
                expected = '0' if i % 2 == 0 else '1'
                if s[i] != expected:
                    mismatches_a += 1
            
            # Pattern B: 101010... (even indices are 1)
            mismatches_b = 0
            for i in range(n):
                expected = '1' if i % 2 == 0 else '0'
                if s[i] != expected:
                    mismatches_b += 1
            
            result = -1
            # Pattern A feasible if zeros == (n+1)//2 and ones == n//2
            if zeros == (n + 1) // 2 and ones == n // 2:
                if mismatches_a % 2 == 0:
                    val = mismatches_a // 2
                    if result == -1 or val < result:
                        result = val
            # Pattern B feasible if ones == (n+1)//2 and zeros == n//2
            if ones == (n + 1) // 2 and zeros == n // 2:
                if mismatches_b % 2 == 0:
                    val = mismatches_b // 2
                    if result == -1 or val < result:
                        result = val
            # If n is even, both patterns need equal zeros and ones
            if n % 2 == 0 and zeros == n // 2 and ones == n // 2:
                if mismatches_a % 2 == 0:
                    val = mismatches_a // 2
                    if result == -1 or val < result:
                        result = val
                if mismatches_b % 2 == 0:
                    val = mismatches_b // 2
                    if result == -1 or val < result:
                        result = val
            
            return str(result)
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 7. Family relations
    if "relation" in task_lower and any(kw in task_lower for kw in ["married", "child", "parent", "father", "mother", "brother", "sister", "uncle", "aunt"]):
        prompt = (
            "Carefully analyze the family relationships described below. "
            "Determine the exact relation asked. Be precise.\n\n"
            + task +
            "\n\nReply with only the single word answer (e.g., father, mother, uncle, etc.)."
        )
        return env.small(prompt, temperature=0.0, max_tokens=100).strip()

    # 8. General computational tasks - try to write Python code
    if any(kw in task_lower for kw in ["calculate", "compute", "solve", "determine", "find the", "what is", "how many", "evaluate", "expression"]):
        prompt = (
            "Write a short Python program that solves this problem. "
            "Print only the final answer on the last line.\n"
            + task +
            "\n\nWrite the code in a python code block."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    # Take the last line as the answer
                    lines = stdout.split('\n')
                    return lines[-1].strip()
            except Exception:
                pass
        
        # Fallback: direct answer
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 9. Default: ask small model directly
    return env.small(task + "\n\nReply with only the final answer.").strip()


def extract_code(reply):
    """Extract Python code from a model reply."""
    # Try fenced code block
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        code_part = parts[1].split(FENCE)[0].strip()
        if code_part:
            return code_part
    
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        code_part = parts[1].strip()
        if code_part and ('print' in code_part or 'import' in code_part):
            return code_part
    
    # Try to find a block that looks like Python
    lines = reply.strip().split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        if line.strip().startswith(FENCE):
            if in_code:
                break
            in_code = True
            continue
        if in_code:
            code_lines.append(line)
    if code_lines:
        return '\n'.join(code_lines).strip()
    
    return None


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
        + "\n\nKey improvements to consider:\n"
        "- Handle word reversal, base conversion, Caesar cipher, hex arithmetic directly in code where possible.\n"
        "- For arithmetic, write Python code yourself rather than relying on the small model's math.\n"
        "- Make sure hex answers include the 0x prefix.\n"
        "- For pattern-based tasks, extract the input carefully with regex.\n"
        "- Use env.small to write Python programs for complex computational tasks, then run them with env.python.\n"
        "- Add more task-type handlers for common patterns you see in the wrong answers.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
