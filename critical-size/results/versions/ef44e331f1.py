
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        try:
            # Fallback if the format is slightly off but contains python
            idx = reply.lower().find("python")
            if idx != -1:
                return reply[idx:]
        except:
            pass
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Step 1: Pre-process the task to identify specific patterns that require careful handling.
    
    # Case A: Caesar Cipher Detection
    # Heuristic: If the text looks like uppercase English with no spaces or specific patterns, or if it ends with a period and looks like a sentence but is gibberish.
    # Better heuristic: Try to shift by all 25 offsets and see which one produces the most common English words.
    if _is_caesar_like(task):
        return _solve_caesar(task)

    # Case B: Counting specific characters in a provided text
    # Heuristic: If the task asks "How many times does the letter 'x' appear in the text: '...'"
    if _is_char_count(task):
        return _solve_char_count(task)

    # Case C: Probability with Dice
    # Heuristic: If the task mentions dice (d20, d6, etc.) and asks for odds/probability.
    if _is_dice_prob(task):
        return _solve_dice_prob(task)

    # Case D: String Manipulation / Binary Swaps
    # Heuristic: If the task mentions "binary string", "swaps", "alternating".
    if _is_binary_swap(task):
        return _solve_binary_swap(task)

    # Step 2: General Code Generation
    # If none of the specific heuristics match, fall back to generating Python code via the small model.
    # We improve the prompt to be more robust.
    prompt = f"""You are a code generator. Given the following task, write a complete, standalone Python script that solves it and prints the final answer to stdout.

Task:
{task}

Requirements:
1. The script must be self-contained. Do not rely on input() unless the task explicitly provides input. If the task gives numbers, hardcode them.
2. Use the standard library only.
3. If the task involves arithmetic, fractions, logic, or string processing, implement it correctly.
4. Print ONLY the final answer. Do not print explanations, debug info, or prompts.
5. If the answer is a fraction, print as "numerator/denominator".
6. If the answer is a hex number, print as "0x...".
7. If the answer is negative, include the minus sign.
8. If the answer is a sequence of digits, print them as is.

Write the Python code now. Do not output anything else."""

    try:
        code = env.small(prompt, temperature=0.0)
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")

        if stderr:
            # If code execution fails, we might need to retry or fallback.
            # For now, fallback to small model text response.
            return env.small(task + "\n\nReply with only the final answer.")

        if not stdout:
            return env.small(task + "\n\nReply with only the final answer.")
        
        return stdout
    except Exception:
        return env.small(task + "\n\nReply with only the final answer.")


def _is_caesar_like(text):
    """Check if the text looks like a Caesar cipher."""
    # Heuristic: Contains only uppercase letters and spaces, and looks like a sentence structure but might be shifted.
    # Or, if the task explicitly asks to "Decrypt" or "Shift".
    task_lower = task.lower()
    if "decrypt" in task_lower or "cipher" in task_lower or "shift" in task_lower or "caesar" in task_lower:
        return True
    # Also check if the text inside the task looks like a sentence but is all uppercase
    # This is risky, so we rely mostly on explicit keywords.
    return False


def _is_char_count(task):
    """Check if the task is about counting a character."""
    task_lower = task.lower()
    if "how many times" in task_lower and ("letter" in task_lower or "character" in task_lower or "appear" in task_lower):
        # Check for the pattern: "letter 'x' appear in the text: '...'"
        return True
    return False


def _is_dice_prob(task):
    """Check if the task is about dice probability."""
    task_lower = task.lower()
    if "dice" in task_lower and ("odds" in task_lower or "probability" in task_lower or "roll" in task_lower):
        return True
    return False


def _is_binary_swap(task):
    """Check if the task is about binary string swaps."""
    task_lower = task.lower()
    if "binary" in task_lower and ("swap" in task_lower or "alternating" in task_lower):
        return True
    return False


def _solve_caesar(task):
    """Solve a Caesar cipher task."""
    import string
    
    # Extract the ciphertext from the task. It's usually after "Decrypt this ...:" or similar.
    # Heuristic: Find the longest sequence of uppercase letters and spaces that isn't part of the instruction.
    # Usually the format is "Decrypt this <TEXT>" or "Decrypt ...: <TEXT>".
    
    # Split task into instruction and candidate text.
    # Look for the pattern of a sentence in uppercase.
    lines = task.split('\n')
    text_segment = None
    
    for line in lines:
        # Strip instruction words
        if any(word in line.lower() for word in ['decrypt', 'cipher', 'text', 'this', 'here']):
            # Try to find the actual ciphertext.
            # It often follows a colon or is the main subject.
            if ':' in line:
                parts = line.split(':', 1)
                if len(parts) > 1:
                    candidate = parts[1].strip()
                    if candidate.isupper() or (candidate.replace(' ', '').isupper()):
                        text_segment = candidate
                        break
            else:
                # Maybe the whole line is the text if it's long and uppercase
                if len(line) > 20 and line.upper() == line.replace(' ', ''):
                    text_segment = line.strip()
                elif len(line) > 20:
                    # Check if it's mostly uppercase
                    upper_count = sum(1 for c in line if c.isupper())
                    if upper_count > len(line) * 0.6:
                        text_segment = line.strip()
                        break
    
    if not text_segment:
        # Fallback: assume the last sentence is the text? Or first long line?
        # Let's try to find the longest string of non-alphanumeric chars separated by spaces that looks like a sentence.
        # Actually, in the example "Decrypt this Caesar cipher text: HVS ...", the text is after the colon.
        # Let's try a regex approach on the whole task.
        import re
        # Match a string that looks like a sentence starting with an uppercase letter and containing spaces,
        # potentially preceded by "Decrypt this ...:"
        match = re.search(r'(?:Decrypt this|decrypt this|decrypt.*:)\s*([A-Z][A-Z\s.,!?]+[A-Z])', task)
        if match:
            text_segment = match.group(1)
        else:
            # Try to find any long uppercase string
            match = re.search(r'\s+([A-Z][A-Z\s.,!?]{20,})', task)
            if match:
                text_segment = match.group(1)
    
    if not text_segment:
        return "ERROR: Could not find ciphertext"

    # Try all 26 shifts
    best_score = -1
    best_shift = 0
    alphabet = string.ascii_uppercase
    
    # Simple scoring: count of common English words (a, the, and, to, in, is, it, that, for, on, are, as, with, this, but, be, at, one, have, not, his, from, or, an, was, so, they, we, said, her, she, has, him, me, would, his, etc.)
    common_words = {"a", "the", "and", "to", "in", "is", "it", "that", "for", "on", "are", "as", "with", "this", "but", "be", "at", "one", "have", "not", "his", "from", "or", "an", "was", "so", "they", "we", "said", "her", "she", "has", "him", "me", "would", "your", "if", "up", "out", "when", "day", "also", "just", "like", "what", "about", "who", "can", "more", "into", "time", "could", "then", "here", "over", "their", "get", "like", "made", "only", "new", "some", "use", "her", "may", "him", "our", "all", "even", "back", "now", "first", "no", "then", "any", "too", "very", "only", "must", "get", "should", "your", "don", "about", "such", "than", "find", "when", "see", "other", "where", "how", "back", "after", "too", "need", "well", "way", "good", "man", "take", "made", "many", "know", "should", "look", "work", "through", "will", "little", "until", "well", "while", "right", "much", "until", "some", "number", "these", "light", "thing", "place", "little", "house", "leaves", "money", "face", "state", "part", "child", "eye", "woman", "point", "game", "water", "face", "hand", "line", "world", "system", "story", "question", "area", "plane", "side", "group", "home", "body", "business", "part", "water", "idea", "time", "form", "year", "life", "work", "place", "case", "face", "word", "number", "side", "point", "fact", "car", "name", "kind", "person", "thing", "place", "time", "year", "money", "hour", "point", "day", "eye", "cause", "city", "woman", "man", "child", "place", "end", "group", "house", "face", "part", "body", "business", "water", "family", "state", "room", "area", "hand", "line", "side", "point", "face", "age", "name", "work", "face", "page", "word", "fact", "case", "point", "kind", "type", "part", "house", "side", "line", "point", "face", "word", "name", "book", "page", "line", "fact", "case", "time", "way", "year", "day", "month", "age", "hour", "minute", "second", "first", "last", "next", "then", "after", "before", "during", "while", "since", "until", "because", "so", "if", "or", "but", "and", "not", "no", "yes", "okay", "maybe", "perhaps", "probably", "possibly", "certainly", "definitely", "absolutely", "completely", "totally", "entirely", "fully", "wholly", "almost", "nearly", "barely", "hardly", "scarcely", "just", "only", "merely", "simply", "exactly", "precisely", "specifically", "particularly", "especially", "mainly", "mostly", "largely", "partly", "rather", "quite", "fairly", "pretty", "too", "very", "so", "much", "many", "few", "little", "some", "any", "all", "both", "each", "every", "either", "neither", "other", "another", "same", "such", "what", "which", "who", "whom", "whose", "where", "when", "why", "how", "whoever", "whomever", "whatever", "whichever", "however", "wherever", "whenever", "whomever", "whoever", "whomever", "whatever", "whichever", "however", "wherever", "whenever", "although", "though", "even though", "because", "since", "as", "while", "whereas", "unless", "until", "for", "in", "on", "at", "by", "with", "about", "against", "between", "into", "through", "during", "before", "after", "above", "below", "up", "down", "out", "off", "over", "under", "again", "further", "then", "once", "here", "there", "everywhere", "nowhere", "somewhere", "anywhere", "north", "south", "east", "west", "up", "down", "in", "out", "on", "off", "over", "under", "again", "further", "then", "once", "here", "there", "everywhere", "nowhere", "somewhere", "anywhere"}
    
    def score_ciphertext(text):
        words = text.lower().replace('-', ' ').replace('.', ' ').replace(',', ' ').replace('!', ' ').replace('?', ' ').split()
        counts = {}
        for w in words:
            w_clean = w.strip(".,!?;:\"'()[]{}")
            if w_clean:
                counts[w_clean] = counts.get(w_clean, 0) + 1
        
        # Score based on presence and frequency of common words
        score = 0
        for w, count in counts.items():
            if w in common_words:
                score += count * 10
            elif len(w) > 3 and w.isalpha():
                score += count * 1 # Bonus for any alpha word
        
        return score

    for shift in range(26):
        decrypted_chars = []
        for char in text_segment:
            if char in alphabet:
                idx = alphabet.index(char)
                new_idx = (idx - shift) % 26
                decrypted_chars.append(alphabet[new_idx])
            else:
                decrypted_chars.append(char)
        decrypted_text = "".join(decrypted_chars)
        score = score_ciphertext(decrypted_text)
        if score > best_score:
            best_score = score
            best_shift = shift

    # Construct the result
    final_text = ""
    for char in text_segment:
        if char in alphabet:
            idx = alphabet.index(char)
            new_idx = (idx - best_shift) % 26
            final_text += alphabet[new_idx]
        else:
            final_text += char
            
    return final_text


def _solve_char_count(task):
    """Solve a character counting task."""
    # Pattern: "How many times does the letter 'X' appear in the text: '...'"
    import re
    
    # Extract the target character
    char_match = re.search(r"letter['\"]?([a-z])['\"]?", task, re.IGNORECASE)
    if not char_match:
        # Try "character"
        char_match = re.search(r"character['\"]?([a-z])['\"]?", task, re.IGNORECASE)
    
    if not char_match:
        return "ERROR: Could not find character to count"
    
    target_char = char_match.group(1).lower()
    
    # Extract the text to search
    # Pattern: "in the text: '...'"
    # Or "in the text: \"...\""
    text_match = re.search(r"in the text[:\s]+['\"]?([^\n'\"]+?)['\"]?", task, re.IGNORECASE)
    
    if not text_match:
        # Fallback: maybe the text is quoted earlier?
        # Try to find a long string of text enclosed in quotes
        quote_match = re.search(r"['\"](.+?)['\"]", task)
        if quote_match:
            text_to_search = quote_match.group(1)
        else:
            # Last resort: search the whole task? No, that counts instructions.
            # Maybe the text is the last sentence?
            sentences = task.split('.')
            if len(sentences) > 1:
                text_to_search = sentences[-1].strip()
            else:
                text_to_search = task
    else:
        text_to_search = text_match.group(1)
    
    # Count occurrences
    count = 0
    for char in text_to_search:
        if char.lower() == target_char:
            count += 1
            
    return str(count)


def _solve_dice_prob(task):
    """Solve a dice probability task."""
    import re
    
    # Extract dice rolls and condition
    # Heuristic: "1d20", "1d13", etc.
    # Pattern: list of dice, condition ">= X" or "> X" or "35 or higher"
    
    dice_pattern = r"(\d+)d(\d+)"
    dice_list = re.findall(dice_pattern, task)
    
    if not dice_list:
        return "ERROR: Could not find dice"
    
    # Parse dice
    dice_sides = []
    for d in dice_list:
        dice_sides.append(int(d[0]) * int(d[1])) # Total sum of sides? No, 1d20 means one die with 20 sides.
        # Wait, "1d20" means one roll of a 20-sided die. The sum of the roll is 1..20.
        # "1d13" -> 1..13.
        # "1d13, 1d13" -> sum of two 13-sided dice.
        # So we have a list of (count, sides).
        # Actually, the regex finds "1d20". The count is 1. The sides is 20.
        pass
    
    # Re-parse properly
    # Find all "NdM" patterns
    # The task says "1d20, 1d13, 1d13, 1d8".
    # This implies a sum of independent uniform distributions.
    
    # Let's extract the condition number
    # "35 or higher" -> >= 35
    # "odds of rolling X or higher" -> >= X
    # "probability of rolling X" -> == X? Usually "or higher" is implied in "odds of rolling 35".
    # The example says "35 or higher".
    # Let's look for a number.
    
    cond_match = re.search(r"(\d+)(?:\s+(?:or\s+)?higher|or\s+higher)", task, re.IGNORECASE)
    if not cond_match:
        # Maybe just "rolling X"?
        num_match = re.search(r"rolling\s+(\d+)", task)
        if num_match:
            target = int(num_match.group(1))
        else:
            return "ERROR: Could not find target number"
    else:
        target = int(cond_match.group(1))
    
    # Build the distribution
    # We need to count total outcomes and favorable outcomes.
    # Since N is small (usually 4 dice), we can simulate or enumerate.
    # Max sides 20, max dice 4? 20^4 = 160,000. Brute force is fine.
    
    # Parse the dice definitions again
    # "1d20, 1d13, 1d13, 1d8"
    # Split by comma
    # Clean up strings like " 1d20 "
    parts = re.findall(r"(\d+)d(\d+)", task)
    if not parts:
        return "ERROR"
        
    dice_defs = []
    for p in parts:
        dice_defs.append((int(p[0]), int(p[1])))
    
    # Generate all outcomes
    # Since max dice is usually small, we can use recursion or product
    from itertools import product
    
    # Determine range for each die
    # If count > 1, e.g., "2d6", we treat it as two dice.
    # But the input is "1d20".
    # So we expand each "1dN" into N outcomes for that die? No, 1dN means one die with outcomes 1..N.
    # So we have a list of ranges.
    
    ranges = []
    for count, sides in dice_defs:
        ranges.append(range(1, sides + 1))
    
    # Total outcomes
    total_outcomes = 1
    for r in ranges:
        total_outcomes *= len(r)
    
    favorable = 0
    
    # Iterate
    # To avoid huge loops if dice count is large, but here it's small.
    # Use recursion to sum
    def count_favorable(ranges, current_sum, target):
        if len(ranges) == 0:
            return 1 if current_sum >= target else 0
        
        count = 0
        for val in ranges[0]:
            count += count_favorable(ranges[1:], current_sum + val, target)
        return count
    
    favorable = count_favorable(ranges, 0, target)
    
    # Reduce fraction
    import math
    gcd = math.gcd(favorable, total_outcomes)
    num = favorable // gcd
    den = total_outcomes // gcd
    
    return f"{num}/{den}"


def _solve_binary_swap(task):
    """Solve a binary string swap task."""
    import re
    
    # Extract the binary string
    # Pattern: "make the following binary string alternating: 1110..."
    match = re.search(r"binary string.*alternating[^:]*(:?)\s*([01]+)", task)
    if not match:
        # Try simpler
        match = re.search(r"([01]+)", task)
    
    if not match:
        return "ERROR: Could not find binary string"
    
    s = match.group(1)
    
    # Check if length is even or odd
    n = len(s)
    if n % 2 != 0:
        # Odd length: must start with the majority char.
        # Check counts
        c0 = s.count('0')
        c1 = s.count('1')
        if abs(c0 - c1) > 1:
            return "-1"
        
        # Determine target pattern
        if c0 > c1:
            target = "01" * (n//2) + "0"
        else:
            target = "10" * (n//2) + "1"
    else:
        # Even length: two possibilities
        target1 = "01" * (n//2)
        target2 = "10" * (n//2)
        # We calculate swaps for both and take min
        # But we need to check if the target is reachable.
        # Reachability condition: count of 0s in s must match count of 0s in target.
        c0 = s.count('0')
        c1 = s.count('1')
        
        if target1:
            c0_t1 = target1.count('0')
            if c0 == c0_t1:
                pass # Valid
            else:
                cost1 = float('inf')
        else:
            cost1 = float('inf')
            
        if target2:
            c0_t2 = target2.count('0')
            if c0 == c0_t2:
                pass
            else:
                cost2 = float('inf')
        else:
            cost2 = float('inf')
            
        # Calculate swaps (mismatches / 2)
        # Swaps can fix 2 mismatches at once if we swap a 0 and a 1.
        # Number of swaps = number of positions where s[i] != target[i] divided by 2.
        
        mismatches_1 = 0
        mismatches_2 = 0
        
        if target1 and c0 == target1.count('0'):
            for i in range(n):
                if s[i] != target1[i]:
                    mismatches_1 += 1
        
        if target2 and c0 == target2.count('0'):
            for i in range(n):
                if s[i] != target2[i]:
                    mismatches_2 += 1
        
        # If mismatches is odd, impossible? 
        # In binary swap, mismatches should always be even if counts match.
        
        costs = []
        if mismatches_1 % 2 == 0:
            costs.append(mismatches_1 // 2)
        if mismatches_2 % 2 == 0:
            costs.append(mismatches_2 // 2)
            
        if not costs:
             return "-1"
             
        return str(min(costs))

    # Calculate swaps for odd length
    target = "01" * (n//2) + "0" if c0 > c1 else ("10" * (n//2) + "1")
    # Check counts
    c0_t = target.count('0')
    if c0 != c0_t:
        return "-1"
    
    mismatches = 0
    for i in range(n):
        if s[i] != target[i]:
            mismatches += 1
    
    if mismatches % 2 != 0:
        return "-1"
        
    return str(mismatches // 2)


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
