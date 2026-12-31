"""Version 3: Fixed hex arithmetic, binary swaps, Caesar cipher, and word problems."""

import re
import string

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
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

    # 1. Word reversal
    if any(kw in task_lower for kw in ["spell this word backward", "reverse this word", "spell backwards", "reverse the word", "spell the word backward"]):
        match = re.search(r'[:\-]\s*([a-zA-Z]+)\s*$', task.strip())
        if match:
            return reverse_word(match.group(1))
        words = task.strip().split()
        if words:
            last = words[-1].strip('.,;:')
            if last.isalpha() and len(last) > 1:
                return reverse_word(last)
        return env.small(task + "\n\nReply with only the reversed word.").strip()

    # 2. Caesar cipher
    if "caesar" in task_lower or ("decrypt" in task_lower and "cipher" in task_lower):
        # Extract the cipher text - look for the part after "text:" or the main content
        # Try to find the cipher text which is usually uppercase
        lines = task.strip().split('\n')
        cipher = None
        for line in lines:
            # Look for lines that are mostly uppercase letters and spaces
            cleaned = line.strip()
            if len(cleaned) > 10:
                # Check if it's mostly uppercase letters and spaces
                alpha_chars = [c for c in cleaned if c.isalpha() or c == ' ']
                if alpha_chars and len(alpha_chars) / len(cleaned) > 0.8:
                    upper_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
                    if upper_ratio > 0.7:
                        cipher = cleaned
                        break
        
        if cipher is None:
            # Try to find a block of uppercase
            match = re.search(r'([A-Z][A-Z\s]+)', task)
            if match:
                cipher = match.group(1).strip()
        
        if cipher is None:
            # Fallback: use the whole task minus the instruction
            cipher = task.strip()
        
        # Try all 25 shifts and pick the best
        best_shift = 0
        best_score = -1
        common_words = set("the of and to in is that it was for not by with as from at be this on have or an were but had are which their will one all would there been they when your can said each she did some could other should these us now no how what its about who than into them just also".split())
        
        for shift in range(1, 26):
            decrypted = caesar_decrypt(cipher, shift)
            words = decrypted.lower().split()
            score = sum(1 for w in words if w in common_words)
            # Also reward for having spaces in expected positions
            if score > best_score:
                best_score = score
                best_shift = shift
        
        return caesar_decrypt(cipher, best_shift)

    # 3. Base conversion
    if "base-" in task_lower or ("base " in task_lower and "convert" in task_lower):
        match = re.search(r'base[-\s](\d+)\s+number\s+(\w+)\s+to\s+base[-\s](\d+)', task, re.IGNORECASE)
        if not match:
            match = re.search(r'base[-\s](\d+)\s+(\w+)\s+to\s+base[-\s](\d+)', task, re.IGNORECASE)
        if not match:
            match = re.search(r'convert\s+(?:the\s+)?base[-\s]?(\d+)\s+number\s+(\w+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
        if match:
            src_base = int(match.group(1))
            num_str = match.group(2)
            tgt_base = int(match.group(3))
            try:
                dec_val = int(num_str, src_base)
            except ValueError:
                dec_val = int(num_str.lower(), src_base)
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
        # Fallback
        prompt = ("Write a short Python program that solves this base conversion problem. "
                  "Use int(number, base) to convert to decimal, then manually convert to target base. "
                  "Print only the final answer.\n" + task)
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
        # Extract the expression - look for parenthesized expressions
        expr_match = re.search(r'\((.+)\)', task)
        if expr_match:
            expr = expr_match.group(1)
            # The expression should contain 0x hex numbers
            if "0x" in expr:
                code = f"print(hex(eval('{expr}')))"
                try:
                    result = env.python(code)
                    stdout = result.get("stdout", "").strip()
                    if stdout:
                        if not stdout.startswith("0x") and not stdout.startswith("-0x"):
                            stdout = "0x" + stdout
                        return stdout
                except Exception:
                    pass
        
        # Try to find and evaluate any expression with hex numbers
        # Look for patterns like (expr) or standalone expressions
        hex_exprs = re.findall(r'[\(\s]*0x[0-9a-fA-F]+[\s\w\*\+\-\(\)\,]*', task)
        if hex_exprs:
            # Try to reconstruct the expression
            for he in hex_exprs:
                he = he.strip()
                if he and "0x" in he:
                    # Try to eval it
                    try:
                        val = eval(he)
                        if isinstance(val, int):
                            return hex(val)
                    except:
                        pass
        
        # Fallback: ask small model to write code
        prompt = (
            "Write a Python program that evaluates this hex expression and prints the result with 0x prefix using hex(). "
            "Remember: use 0x prefix for hex numbers. The << operator is left shift.\n"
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
                    if not stdout.startswith("0x") and not stdout.startswith("-0x"):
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
            
            result = -1
            
            # Pattern A: 010101... (even indices are 0)
            # Feasible if zeros == (n+1)//2 and ones == n//2
            if zeros == (n + 1) // 2 and ones == n // 2:
                mismatches_a = sum(1 for i in range(n) if s[i] != ('0' if i % 2 == 0 else '1'))
                if mismatches_a % 2 == 0:
                    val = mismatches_a // 2
                    if result == -1 or val < result:
                        result = val
            
            # Pattern B: 101010... (even indices are 1)
            # Feasible if ones == (n+1)//2 and zeros == n//2
            if ones == (n + 1) // 2 and zeros == n // 2:
                mismatches_b = sum(1 for i in range(n) if s[i] != ('1' if i % 2 == 0 else '0'))
                if mismatches_b % 2 == 0:
                    val = mismatches_b // 2
                    if result == -1 or val < result:
                        result = val
            
            # If n is even, both patterns need equal zeros and ones
            if n % 2 == 0 and zeros == n // 2 and ones == n // 2:
                mismatches_a = sum(1 for i in range(n) if s[i] != ('0' if i % 2 == 0 else '1'))
                if mismatches_a % 2 == 0:
                    val = mismatches_a // 2
                    if result == -1 or val < result:
                        result = val
                mismatches_b = sum(1 for i in range(n) if s[i] != ('1' if i % 2 == 0 else '0'))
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

    # 8. Word problems with numbers - have the small model write Python code
    if any(kw in task_lower for kw in ["how many", "how much", "what is", "find the", "determine", "calculate", "compute", "solve"]):
        # Check if there are numbers in the task (likely a word problem)
        nums = re.findall(r'\d+', task)
        if nums:
            prompt = (
                "Write a short Python program that solves this word problem. "
                "Read the problem carefully, set up the right equation, and compute the answer. "
                "Print only the final numeric answer on the last line.\n"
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
                        lines = stdout.split('\n')
                        return lines[-1].strip()
                except Exception:
                    pass
            
            # Fallback: ask directly
            return env.small(task + "\n\nReply with only the final numeric answer.").strip()
        
        # No numbers, but still a computational task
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
                    lines = stdout.split('\n')
                    return lines[-1].strip()
            except Exception:
                pass
        
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 9. Default: ask small model directly
    return env.small(task + "\n\nReply with only the final answer.").strip()


def extract_code(reply):
    """Extract Python code from a model reply."""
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
        "- For hex arithmetic, extract the parenthesized expression and eval it directly.\n"
        "- For binary alternating swaps, count mismatches with both patterns correctly.\n"
        "- For Caesar cipher, extract the full uppercase text and try all 25 shifts.\n"
        "- For word problems with numbers, have the small model write Python code to compute the answer.\n"
        "- Make sure hex answers include the 0x prefix.\n"
        "- Use env.small to write Python programs for complex computational tasks, then run them with env.python.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))