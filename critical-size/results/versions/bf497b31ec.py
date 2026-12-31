"""Version 3: fixed Caesar extraction, binary swap logic, dice probability, better legs."""

import re
import string
from math import comb, gcd

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        blocks = [p.split(FENCE)[0].strip() for p in parts[1:]]
    else:
        parts = reply.split(FENCE)
        blocks = [p.strip() for p in parts[1::2]] if len(parts) >= 2 else []
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    for b in blocks:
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


def caesar_score(text):
    """Score how English-like a text is."""
    text_lower = text.lower()
    words = re.findall(r'[a-z]+', text_lower)
    common = set("the of and to in is that it was for not by with as from at be this on have or an were but had are which their will one all would there been they when your can said each she did some could other should these us now no how what its about who than into them were just did also did you he her his his her hers them theirs his his".split())
    score = 0
    for w in words:
        if w in common:
            score += 2
    # Penalize unusual letter combinations
    for w in words:
        if len(w) > 1 and not any(c in 'aeiou' for c in w):
            score -= 1
    return score


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()

    # 1. Word reversal / spell backward
    if any(kw in task_lower for kw in ["spell this word backward", "reverse this word", "spell backwards", "reverse the word", "spell the word backward", "spell it backward", "reverse the spelling"]):
        match = re.search(r'[:\-]\s*([a-zA-Z]+)\s*$', task.strip())
        if match:
            return reverse_word(match.group(1))
        words = task.strip().split()
        if words:
            last = words[-1].strip('.,;:')
            if last.isalpha() and len(last) > 1:
                return reverse_word(last)
        return env.small(task + "\n\nReply with only the reversed word.").strip()

    # 2. Caesar cipher - extract the cipher text more carefully
    if "caesar" in task_lower or ("decrypt" in task_lower and "cipher" in task_lower):
        # The cipher text is usually a block of uppercase words, possibly with periods
        # Try to find the longest sequence of uppercase letters and spaces
        # Remove the instruction part
        # Look for text after "text:" or "cipher:" or just the main content
        lines = task.strip().split('\n')
        cipher = None
        
        # Try: text after "cipher text:" or "text:"
        match = re.search(r'(?:cipher\s+)?text\s*:\s*(.+?)(?:\s*\.\s*(?:provide|reply|give|answer|final)|$)', task, re.IGNORECASE | re.DOTALL)
        if match:
            cipher = match.group(1).strip().rstrip('.')
        
        if not cipher:
            # Find the longest block of uppercase letters with spaces
            # The cipher is typically all caps
            matches = re.findall(r'[A-Z][A-Z\s\.\']{10,}', task)
            if matches:
                # Pick the longest
                cipher = max(matches, key=len).strip().rstrip('.')
        
        if not cipher:
            # Try last line
            for line in reversed(lines):
                line = line.strip()
                if len(line) > 5 and any(c.isupper() for c in line):
                    # Remove instruction words
                    cleaned = re.sub(r'^(please\s+)?(provide|give|reply|answer)\s+.*$', '', line, flags=re.IGNORECASE).strip()
                    if cleaned:
                        cipher = cleaned.rstrip('.')
                    break
        
        if not cipher:
            cipher = task.strip().split('\n')[-1].strip()
        
        # Try all 25 shifts
        best_shift = 0
        best_score = -999
        for shift in range(1, 26):
            decrypted = caesar_decrypt(cipher, shift)
            score = caesar_score(decrypted)
            if score > best_score:
                best_score = score
                best_shift = shift
        return caesar_decrypt(cipher, best_shift)

    # 3. Base conversion
    if "base-" in task_lower or ("base" in task_lower and "convert" in task_lower):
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
        prompt = "Write a short Python program to solve this base conversion. Use int(number, base) then convert to target base. Print only the answer.\n" + task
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
        hex_nums = re.findall(r'0x[0-9a-fA-F]+', task)
        if hex_nums:
            expr_match = re.search(r'\((.+)\)', task)
            if expr_match:
                expr = expr_match.group(1)
                code = f"print(hex(eval('{expr}')))"
                try:
                    result = env.python(code)
                    stdout = result.get("stdout", "").strip()
                    if stdout:
                        if not stdout.startswith("0x"):
                            stdout = "0x" + stdout
                        return stdout
                except Exception:
                    pass
            prompt = "Write a Python program that evaluates this hex expression and prints the result with 0x prefix using hex().\n" + task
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

    # 5. Dice probability
    if "dice" in task_lower and ("odds" in task_lower or "probability" in task_lower or "chance" in task_lower):
        # Extract dice like 1d20, 2d6, etc.
        dice_list = re.findall(r'(\d+)d(\d+)', task)
        if dice_list:
            # Compute probability of rolling >= threshold
            threshold_match = re.search(r'(?:rolling|roll|sum|total)\s+(\d+)\s+or\s+(?:higher|more|above)', task, re.IGNORECASE)
            if not threshold_match:
                threshold_match = re.search(r'(\d+)\s+or\s+(?:higher|more|above)', task, re.IGNORECASE)
            if not threshold_match:
                threshold_match = re.search(r'(?:rolling|roll|sum|total)\s+(\d+)', task, re.IGNORECASE)
            
            if threshold_match:
                threshold = int(threshold_match.group(1))
                
                # Generate all possible sums using itertools
                dice = [(int(count), int(sides)) for count, sides in dice_list]
                
                # Build distribution
                # Start with {0: 1}
                dist = {0: 1}
                for count, sides in dice:
                    new_dist = {}
                    for roll, cnt in dist.items():
                        for r in range(1, sides + 1):
                            for _ in range(count):
                                pass
                        # For count dice of 'sides' sides, add each die
                        # Actually let's do it properly
                    # Redo: for each existing sum, add each possible roll of this group
                    # But 'count' dice of 'sides' sides - we need to handle multiple dice
                    # Let's process die by die
                    pass
                
                # Simpler: process each die individually
                dist = {0: 1}
                for count, sides in dice_list:
                    for _ in range(count):
                        new_dist = {}
                        for roll, cnt in dist.items():
                            for r in range(1, sides + 1):
                                new_dist[roll + r] = new_dist.get(roll + r, 0) + cnt
                        dist = new_dist
                
                total = sum(dist.values())
                favorable = sum(cnt for roll, cnt in dist.items() if roll >= threshold)
                
                g = gcd(favorable, total)
                return f"{favorable // g}/{total // g}"
        
        # Fallback
        prompt = "Write a Python program that computes the probability of rolling at least the threshold with the given dice. Use itertools.product or dynamic programming. Print the result as a reduced fraction.\n" + task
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
        return env.small(task + "\n\nReply with only the final answer as a reduced fraction.").strip()

    # 6. Counting legs
    if "legs" in task_lower or "how many legs" in task_lower:
        legs_map = {
            'butterfly': 6, 'dog': 4, 'duck': 2, 'cricket': 6, 'tiger': 4, 'cat': 4,
            'sheep': 4, 'cockroach': 6, 'horse': 4, 'cow': 4, 'pig': 4, 'goat': 4,
            'chicken': 2, 'goose': 2, 'swan': 2, 'penguin': 2, 'spider': 8,
            'ant': 6, 'bee': 6, 'fly': 6, 'beetle': 6, 'mosquito': 6, 'gnat': 6,
            'wasp': 6, 'hornet': 6, 'dragonfly': 6, 'grasshopper': 6, 'locust': 6,
            'crab': 8, 'lobster': 10, 'shrimp': 10, 'prawn': 10, 'squid': 10,
            'octopus': 8, 'eagle': 2, 'hawk': 2, 'owl': 2, 'parrot': 2,
            'pigeon': 2, 'sparrow': 2, 'robin': 2, 'elephant': 4, 'rhino': 4,
            'hippo': 4, 'giraffe': 4, 'zebra': 4, 'lion': 4, 'bear': 4,
            'wolf': 4, 'fox': 4, 'lizard': 4, 'frog': 4, 'toad': 4,
            'turtle': 4, 'tortoise': 4, 'bat': 4, 'mouse': 4, 'rat': 4,
            'rabbit': 4, 'hamster': 4, 'panda': 4, 'koala': 4, 'kangaroo': 4,
            'wombat': 4, 'possum': 4, 'camel': 4, 'llama': 4, 'alpaca': 4,
            'deer': 4, 'antelope': 4, 'crocodile': 4, 'alligator': 4,
            'leech': 0, 'flatworm': 0, 'jellyfish': 0, 'snail': 0, 'worm': 0,
            'fish': 0, 'shark': 0, 'whale': 0, 'dolphin': 0, 'snake': 0,
            'caterpillar': 0, 'slug': 0, 'earthworm': 0, 'centipede': 100,
            'millipede': 200, 'scorpion': 8, 'tarantula': 8, 'mantis': 6,
            'firefly': 6, 'aphid': 6, 'termite': 6, 'silverfish': 6,
            'crane': 2, 'flamingo': 2, 'pelican': 2, 'seagull': 2,
            'tern': 2, 'gull': 2, 'albatross': 2, 'condor': 2,
        }
        
        # Extract "N animal" pairs
        # Pattern: number followed by animal name (possibly pluralized)
        pairs = re.findall(r'(\d+)\s+([a-zA-Z]+)', task)
        
        total = 0
        found_any = False
        for count_str, animal in pairs:
            count = int(count_str)
            # Normalize animal name
            animal_lower = animal.lower()
            # Try to find in legs_map
            legs = None
            if animal_lower in legs_map:
                legs = legs_map[animal_lower]
            else:
                # Try singular form
                singular = animal_lower
                if singular.endswith('s'):
                    singular = singular[:-1]
                    if singular in legs_map:
                        legs = legs_map[singular]
                if legs is None:
                    # Try removing common plurals
                    if singular.endswith('es'):
                        s2 = singular[:-2]
                        if s2 in legs_map:
                            legs = legs_map[s2]
                    elif singular.endswith('ch'):
                        s2 = singular[:-2]
                        if s2 in legs_map:
                            legs = legs_map[s2]
                if legs is None:
                    # Default: if it's an animal we don't know, guess
                    # Insects: 6, mammals: 4, birds: 2, others: 0
                    # But we can't be sure. Let's use a heuristic
                    # If it looks like an insect (ends in -fly, -bug, etc.)
                    if any(x in animal_lower for x in ['fly', 'bug', 'mite', 'tick']):
                        legs = 6
                    elif any(x in animal_lower for x in ['bird', 'chick', 'hen', 'rooster']):
                        legs = 2
                    elif any(x in animal_lower for x in ['fish', 'snake', 'worm', 'leech', 'slug']):
                        legs = 0
                    else:
                        legs = 4  # default for mammals
            total += count * legs
            found_any = True
        
        if found_any:
            return str(total)
        
        # Fallback to small model
        prompt = (
            "Count the total legs. Known: butterfly=6,dog=4,duck=2,cricket=6,tiger=4,cat=4,sheep=4,cockroach=6,"
            "horse=4,cow=4,pig=4,goat=4,chicken=2,goose=2,swan=2,penguin=2,spider=8,ant=6,bee=6,fly=6,beetle=6,"
            "mosquito=6,gnat=6,wasp=6,hornet=6,dragonfly=6,grasshopper=6,locust=6,crab=8,lobster=10,shrimp=10,"
            "prawn=10,squid=10,octopus=8,eagle=2,hawk=2,owl=2,parrot=2,pigeon=2,sparrow=2,robin=2,elephant=4,"
            "rhino=4,hippo=4,giraffe=4,zebra=4,lion=4,bear=4,wolf=4,fox=4,lizard=4,frog=4,toad=4,turtle=4,"
            "tortoise=4,bat=4,mouse=4,rat=4,rabbit=4,hamster=4,panda=4,koala=4,kangaroo=4,wombat=4,possum=4,"
            "camel=4,llama=4,alpaca=4,deer=4,antelope=4,crocodile=4,alligator=4,leech=0,flatworm=0,jellyfish=0,"
            "snail=0,worm=0,fish=0,shark=0,whale=0,dolphin=0,snake=0,caterpillar=0,slug=0,earthworm=0,"
            "centipede=100,millipede=200,scorpion=8,tarantula=8,mantis=6,firefly=6,aphid=6,termite=6,silverfish=6,"
            "crane=2,flamingo=2,pelican=2,seagull=2,tern=2,gull=2,albatross=2,condor=2.\n"
            + task + "\n\nPrint only the final numeric answer."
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

    # 7. Binary string alternating swaps
    if "alternating" in task_lower and "binary" in task_lower:
        match = re.search(r'([01]{2,})', task)
        if match:
            s = match.group(1)
            n = len(s)
            zeros = s.count('0')
            ones = s.count('1')
            
            result = -1
            
            # Pattern A: 010101... (even indices are 0, odd are 1)
            # For this to be possible: zeros should be >= ones (zeros at even positions)
            # Even positions: (n+1)//2, Odd positions: n//2
            even_count = (n + 1) // 2
            odd_count = n // 2
            
            # Pattern A: 0 at even, 1 at odd
            # Need zeros >= even_count and ones >= odd_count
            # Actually: we need to place zeros at even positions. 
            # Number of zeros at even positions currently + number of ones at even positions that need swapping
            # Mismatches for pattern A: count positions where s[i] != expected
            # If i is even, expected is '0'; if odd, expected is '1'
            mismatches_a = 0
            for i in range(n):
                expected = '0' if i % 2 == 0 else '1'
                if s[i] != expected:
                    mismatches_a += 1
            
            # For pattern A to be feasible: zeros must equal even_count OR we need to check
            # Actually, the number of 0s that should be at even positions is even_count
            # The number of 0s currently at even positions = even_count - (number of 1s at even positions)
            # The number of 0s at odd positions = zeros - (even_count - ones_at_even)
            # Swaps needed = number of 1s at even positions = number of 0s at odd positions
            # So swaps = mismatches_a / 2 (each swap fixes 2 mismatches)
            # Feasible if mismatches_a is even AND zeros == even_count (for pattern A)
            # Wait, no. For pattern A, we need exactly even_count zeros and odd_count ones.
            # If zeros != even_count, pattern A is not directly feasible, but we could still...
            # No, the final string must have exactly even_count zeros (at even positions) and odd_count ones.
            # So zeros must equal even_count for pattern A.
            
            if zeros == even_count and ones == odd_count:
                if mismatches_a % 2 == 0:
                    val = mismatches_a // 2
                    if result == -1 or val < result:
                        result = val
            
            # Pattern B: 101010... (even indices are 1, odd are 0)
            mismatches_b = 0
            for i in range(n):
                expected = '1' if i % 2 == 0 else '0'
                if s[i] != expected:
                    mismatches_b += 1
            
            if zeros == odd_count and ones == even_count:
                if mismatches_b % 2 == 0:
                    val = mismatches_b // 2
                    if result == -1 or val < result:
                        result = val
            
            # If n is even, even_count == odd_count == n//2
            # Both patterns are feasible if zeros == ones == n//2
            # This is already covered above
            
            return str(result)
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 8. Family relations
    if "relation" in task_lower and any(kw in task_lower for kw in ["married", "child", "parent", "father", "mother", "brother", "sister", "uncle", "aunt"]):
        prompt = (
            "Carefully analyze the family relationships described below. "
            "Determine the exact relation asked. Be precise.\n\n"
            + task +
            "\n\nReply with only the single word answer (e.g., father, mother, uncle, etc.)."
        )
        return env.small(prompt, temperature=0.0, max_tokens=100).strip()

    # 9. General computational tasks
    if any(kw in task_lower for kw in ["calculate", "compute", "solve", "determine", "find the", "what is", "how many", "evaluate", "expression", "probability", "odds", "chance"]):
        prompt = (
            "Write a short Python program that solves this problem. "
            "Print only the final answer on the last line. "
            "If the answer is a fraction, print it in reduced form like a/b.\n"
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
        
        # Try again with different prompt
        prompt2 = (
            "Solve this step by step using Python. Write complete code.\n"
            + task +
            "\n\nCode:"
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        if code2:
            try:
                result = env.python(code2)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    lines = stdout.split('\n')
                    return lines[-1].strip()
            except Exception:
                pass
        
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 10. Default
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
    
    # If the whole thing looks like code
    if 'print' in reply and ('=' in reply or 'import' in reply or 'def ' in reply):
        return reply.strip()
    
    return None


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Rewrite solve() to get more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve() and improve() with their arguments.\n\n"
        + env.doc
        + "\n\nCURRENT FILE:\n" + source
        + "\n\nSCORE: " + str(report["score"]) + "\n\nWRONG TASKS:\n" + cases
        + "\n\nTips:\n"
        "- Handle dice probability with DP over sum distributions.\n"
        "- For Caesar cipher, extract the cipher text as the longest all-caps block.\n"
        "- For binary alternating swaps: pattern A needs zeros==(n+1)//2, pattern B needs zeros==n//2. Swaps = mismatches/2.\n"
        "- For legs, include leech=0, and handle plurals.\n"
        "- Use env.small to write Python, then env.python to run it.\n"
        "Reply with the complete new file in one " + FENCE + "python block."
    )
    return extract(env.big(prompt))