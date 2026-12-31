
"""Version 8: Fixed dice probability, family relations (in-laws), hex math with nested parens, and word problems."""

import re
import math
import json
import itertools
import string
from collections import defaultdict
from fractions import Fraction
from math import gcd

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_answer(text):
    """Try to extract a clean answer from model output."""
    if not text:
        return ""
    text = text.strip()
    # Remove code fences
    if "```" in text:
        parts = text.split("```")
        for p in parts:
            p = p.strip()
            if p and not p.startswith("python"):
                text = p
                break
    for prefix in ["The answer is", "Answer:", "Answer is", "I think", "I believe",
                   "It is", "It's", "The relationship is", "Relationship:",
                   "The word is", "The result is", "Result:", "The probability is",
                   "Probability:", "Odds:", "The odds are", "The count is",
                   "Count:", "The number is", "Number:", "Total:"]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    if text.endswith('.'):
        text = text[:-1].strip()
    text = text.strip('"').strip("'")
    return text


def _count_letter(task, env):
    """Solve letter counting problems."""
    patterns = [
        r'letter\s+["\']([a-zA-Z])["\']\s+appear\s+in\s+the\s+text\s*:\s*["\'](.+?)["\']',
        r'how\s+many\s+times\s+does\s+the\s+letter\s+["\']([a-zA-Z])["\']?\s+appear\s+in\s+["\'](.+?)["\']',
        r'how\s+many\s+times\s+does\s+["\']([a-zA-Z])["\']\s+appear\s+in\s+["\'](.+?)["\']',
        r'count\s+(?:the\s+)?letter\s+["\']?([a-zA-Z])["\']?\s+in\s+["\'](.+?)["\']',
        r'["\']([a-zA-Z])["\']\s+in\s+the\s+word\s+["\'](.+?)["\']',
        r'how\s+many\s+["\']?([a-zA-Z])["\']?\s+are\s+there\s+in\s+["\'](.+?)["\']',
    ]
    for pat in patterns:
        match = re.search(pat, task, re.IGNORECASE)
        if match:
            letter = match.group(1).lower()
            text = match.group(2)
            return str(text.lower().count(letter))
    return None


def _base_conversion(task, env):
    """Solve base conversion problems."""
    patterns = [
        r'base[- ](\d+)\s+number\s+(\S+)\s+to\s+base[- ](\d+)',
        r'convert\s+the\s+base[- ](\d+)\s+number\s+(\S+)\s+to\s+base[- ](\d+)',
        r'base[- ](\d+)\s+.*?(\S+)\s+.*?base[- ](\d+)',
        r'convert\s+(\S+)\s+from\s+base\s*(\d+)\s+to\s+base\s*(\d+)',
        r'(\S+)\s+in\s+base\s*(\d+)\s+.*?base\s*(\d+)',
    ]
    for pat in patterns:
        match = re.search(pat, task, re.IGNORECASE)
        if match:
            groups = [g for g in match.groups() if g is not None]
            if len(groups) == 3:
                try:
                    if groups[0].isdigit() and groups[2].isdigit():
                        src_base = int(groups[0])
                        num_str = groups[1]
                        tgt_base = int(groups[2])
                    else:
                        num_str = groups[0]
                        src_base = int(groups[1])
                        tgt_base = int(groups[2])
                    
                    decimal_val = int(num_str, src_base)
                    if decimal_val == 0:
                        return "0"
                    
                    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
                    result = []
                    negative = decimal_val < 0
                    decimal_val = abs(decimal_val)
                    
                    while decimal_val > 0:
                        remainder = decimal_val % tgt_base
                        result.append(digits[remainder])
                        decimal_val //= tgt_base
                    
                    if negative:
                        result.append('-')
                    
                    result.reverse()
                    return ''.join(result)
                except:
                    continue
    return None


def _hex_math(task, env):
    """Solve hexadecimal arithmetic problems."""
    # Find the full expression - look for parenthesized expressions
    # The expression might be in the last line or in parentheses
    lines = task.strip().split('\n')
    expr = None
    
    # Look for a line that is just a mathematical expression
    for line in lines:
        line = line.strip()
        if line and ('0x' in line.lower() or '0X' in line):
            # Check if it looks like a complete expression
            if re.match(r'^[\(\)0-9a-fA-FxX\s\+\-\*\/\>\<\|\&\^]+$', line):
                expr = line
                break
    
    if not expr:
        # Try to find the expression in the task
        # Look for the last parenthesized group
        matches = re.findall(r'\((.+?)\)', task, re.DOTALL)
        if matches:
            # Take the outermost/last one
            expr = matches[-1].strip()
    
    if not expr:
        # Try to find any line with 0x
        for line in lines:
            if '0x' in line.lower():
                expr = line.strip()
                break
    
    if expr:
        try:
            result = eval(expr)
            if isinstance(result, int):
                if result >= 0:
                    return "0x" + format(result, 'x')
                else:
                    return "-0x" + format(abs(result), 'x')
            else:
                return str(result)
        except:
            pass
    
    return None


def _caesar_cipher(task, env):
    """Solve Caesar cipher decryption problems."""
    match = re.search(r'(?:caesar\s+cipher\s+)?text\s*:\s*(.+?)(?:\n|\.|Provide|Decrypt|Answer|$)', task, re.IGNORECASE | re.DOTALL)
    if not match:
        match = re.search(r'decrypt\s+this\s+caesar\s+cipher\s+text\s*:\s*(.+?)(?:\n|\.|Provide|Answer|$)', task, re.IGNORECASE | re.DOTALL)
    if not match:
        match = re.search(r'([A-Z][A-Z\s]{10,})', task)
    
    if match:
        encrypted = match.group(1).strip()
        encrypted = encrypted.rstrip('.').strip()
        
        best_shift = 0
        best_score = -1
        
        common_words = set(w.lower() for w in "the and is was in of to a it by that for with as on at be from this had has were are not but or if then so he she they we you i me him her us them my your his its our their can will would should could may might must do does did have been being am are is was were be been being an of at by for in off over under up down out into onto upon within without about above below between among through during before after again further once here there when where why how all any both each few more most other some such no nor not only own same so than too very s t just don should now d ll m o re ve y ain".split())
        
        for shift in range(26):
            decrypted = ""
            for c in encrypted:
                if c.isalpha():
                    if c.isupper():
                        decrypted += chr((ord(c) - ord('A') - shift) % 26 + ord('A'))
                    else:
                        decrypted += chr((ord(c) - ord('a') - shift) % 26 + ord('a'))
                else:
                    decrypted += c
            
            words = decrypted.lower().split()
            score = sum(1 for w in words if w in common_words)
            
            if score > best_score:
                best_score = score
                best_shift = shift
        
        decrypted = ""
        for c in encrypted:
            if c.isalpha():
                if c.isupper():
                    decrypted += chr((ord(c) - ord('A') - best_shift) % 26 + ord('A'))
                else:
                    decrypted += chr((ord(c) - ord('a') - best_shift) % 26 + ord('a'))
            else:
                decrypted += c
        
        return decrypted
    
    return None


def _count_legs(task, env):
    """Solve leg-counting problems."""
    animal_legs = {
        'flatworm': 0, 'jellyfish': 0, 'butterfly': 6, 'butterflies': 6, 'butterflys': 6, 'dog': 4, 'dogs': 4, 'duck': 2, 'ducks': 2,
        'cricket': 6, 'crickets': 6, 'tiger': 4, 'tigers': 4, 'cat': 4, 'cats': 4, 'sheep': 4, 'sheeps': 4, 'cockroach': 6, 'cockroaches': 6,
        'ant': 6, 'ants': 6, 'spider': 8, 'spiders': 8, 'snake': 0, 'snakes': 0, 'eagle': 2, 'eagles': 2, 'horse': 4, 'horses': 4,
        'cow': 4, 'cows': 4, 'pig': 4, 'pigs': 4, 'rabbit': 4, 'rabbits': 4, 'chicken': 2, 'chickens': 2, 'fish': 0, 'fishes': 0,
        'shark': 0, 'sharks': 0, 'whale': 0, 'whales': 0, 'dolphin': 0, 'dolphins': 0, 'bat': 4, 'bats': 4, 'mouse': 4, 'mice': 4,
        'rat': 4, 'rats': 4, 'goat': 4, 'goats': 4, 'lamb': 4, 'lambs': 4, 'ox': 4, 'oxen': 4, 'bull': 4, 'bulls': 4,
        'bear': 4, 'bears': 4, 'lion': 4, 'lions': 4, 'elephant': 4, 'elephants': 4, 'giraffe': 4, 'giraffes': 4,
        'zebra': 4, 'zebras': 4, 'monkey': 4, 'monkeys': 4, 'gorilla': 4, 'gorillas': 4, 'chimpanzee': 4, 'chimpanzees': 4,
        'penguin': 2, 'penguins': 2, 'parrot': 2, 'parrots': 2, 'canary': 2, 'canaries': 2, 'robin': 2, 'robins': 2,
        'sparrow': 2, 'sparrows': 2, 'falcon': 2, 'falcons': 2, 'hawk': 2, 'hawks': 2,
        'owl': 2, 'owls': 2, 'dove': 2, 'doves': 2, 'pigeon': 2, 'pigeons': 2, 'swan': 2, 'swans': 2,
        'goose': 2, 'geese': 2, 'turkey': 2, 'turkeys': 2, 'peacock': 2, 'peacocks': 2, 'flamingo': 2, 'flamingos': 2,
        'insect': 6, 'insects': 6, 'centipede': 100, 'centipedes': 100, 'millipede': 100, 'millipedes': 100,
        'worm': 0, 'worms': 0, 'snail': 0, 'snails': 0, 'slug': 0, 'slugs': 0, 'sea slug': 0, 'sea slugs': 0,
        'octopus': 8, 'octopi': 8, 'squid': 8, 'squids': 8, 'starfish': 5, 'starfishes': 5, 'crab': 8, 'crabs': 8, 'lobster': 8, 'lobsters': 8,
        'shrimp': 6, 'shrimps': 6, 'prawn': 6, 'prawns': 6, 'scorpion': 8, 'scorpions': 8,
        'grasshopper': 6, 'grasshoppers': 6, 'woodlouse': 6, 'woodlice': 6,
        'deer': 4, 'deers': 4, 'bird': 2, 'birds': 2,
    }

    total = 0
    found = False
    pattern = r'(\d+)\s+([a-zA-Z]+)'
    matches = re.findall(pattern, task)
    
    skip_words = set(['have', 'these', 'the', 'a', 'an', 'i', 'my', 'you', 'your', 'he', 'she', 'it', 'we', 'they', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'do', 'does', 'did', 'have', 'has', 'had', 'will', 'would', 'can', 'could', 'should', 'may', 'might', 'must', 'not', 'no', 'yes', 'and', 'or', 'but', 'if', 'then', 'so', 'that', 'this', 'with', 'for', 'from', 'to', 'in', 'on', 'at', 'by', 'of', 'up', 'down', 'out', 'in', 'over', 'under', 'about', 'between', 'among', 'through', 'during', 'before', 'after', 'again', 'further', 'once', 'here', 'there', 'when', 'where', 'why', 'how', 'all', 'any', 'both', 'each', 'few', 'more', 'most', 'other', 'some', 'such', 'own', 'same', 'than', 'too', 'very', 'just', 'now', 'many', 'much', 'what', 'which', 'who', 'whom', 'whose', 'how', 'much', 'many', 'total', 'legs', 'leg', 'count', 'sum', 'add', 'altogether', 'in', 'all', 'together', 'totaling', 'totalled'])
    
    for count_str, animal in matches:
        count = int(count_str)
        animal_lower = animal.lower().strip()
        
        if animal_lower in skip_words:
            continue
        
        legs = animal_legs.get(animal_lower, None)
        if legs is None:
            if animal_lower.endswith('s'):
                singular = animal_lower[:-1]
                legs = animal_legs.get(singular, None)
            if legs is None and animal_lower.endswith('es'):
                singular = animal_lower[:-2]
                legs = animal_legs.get(singular, None)
        
        if legs is not None:
            total += count * legs
            found = True
    
    if found:
        return str(total)
    return None


def _reverse_words(task, env):
    """Solve word-reversal problems."""
    # First, try to find the specific word to reverse
    match = re.search(r'\):?\s*(\w+)', task)
    if match:
        word = match.group(1)
        return word[::-1]
    
    match = re.search(r'backward\s*:\s*(\w+)', task, re.IGNORECASE)
    if match:
        word = match.group(1)
        return word[::-1]
    
    match = re.search(r'list\s*:\s*(.+?)(?:\n|\.|$)', task, re.IGNORECASE | re.DOTALL)
    if match:
        words_str = match.group(1).strip()
        words = [w.strip() for w in words_str.split(',') if w.strip()]
        words.reverse()
        return ', '.join(words)
    
    match = re.search(r'reverse\s+this\s+list\s*:\s*(.+?)(?:\n|\.|$)', task, re.IGNORECASE | re.DOTALL)
    if match:
        words_str = match.group(1).strip()
        words = [w.strip() for w in words_str.split(',') if w.strip()]
        words.reverse()
        return ', '.join(words)
    
    match = re.search(r'([a-zA-Z]+(?:\s*,\s*[a-zA-Z]+)+)', task)
    if match:
        words = [w.strip() for w in match.group(1).split(',') if w.strip()]
        words.reverse()
        return ', '.join(words)
    
    match = re.search(r'[:\(]\s*([a-zA-Z]+)\s*[):]?\s*$', task)
    if match:
        word = match.group(1)
        return word[::-1]
    
    match = re.search(r'["\']([a-zA-Z]+)["\']', task)
    if match:
        return match.group(1)[::-1]
    
    words = re.findall(r'[a-zA-Z]+', task)
    common = set('spell this word backward example sun nus reverse in list are the a an i you he she it we they'.split())
    for w in reversed(words):
        if w.lower() not in common and len(w) > 2:
            return w[::-1]
    
    return None


def _binary_swaps(task, env):
    """Solve binary string alternating swaps problem."""
    match = re.search(r'[:\(]\s*([01]+)\s*[):]?', task)
    if not match:
        match = re.search(r'([01]{4,})', task)
    if not match:
        return None
    
    s = match.group(1)
    n = len(s)
    
    zeros = s.count('0')
    ones = s.count('1')
    
    if abs(zeros - ones) > 1:
        return "-1"
    
    def min_swaps_for_pattern(pattern):
        mismatches = 0
        for i in range(n):
            if s[i] != pattern[i]:
                mismatches += 1
        return mismatches // 2
    
    pattern0 = '01' * (n // 2) + ('0' if n % 2 else '')
    pattern1 = '10' * (n // 2) + ('1' if n % 2 else '')
    
    result0 = min_swaps_for_pattern(pattern0)
    result1 = min_swaps_for_pattern(pattern1)
    
    return str(min(result0, result1))


def _bit_count(task, env):
    """Solve bit count problems."""
    match = re.search(r'(\d+)\s+bits\s+.*?number\s+(\d+)', task, re.IGNORECASE)
    if not match:
        match = re.search(r'number\s+(\d+).*?(\d+)\s+bits', task, re.IGNORECASE)
    if not match:
        match = re.search(r'binary\s+representation\s+of\s+the\s+number\s+(\d+)', task, re.IGNORECASE)
    if match:
        if len(match.groups()) == 2:
            num = int(match.group(2)) if match.group(1).isdigit() else int(match.group(1))
        else:
            num = int(match.group(1))
        return str(bin(num).count('1'))
    
    return None


def _dice_probability(task, env):
    """Solve dice probability problems."""
    dice_pattern = r'(\d+)d(\d+)'
    dice = re.findall(dice_pattern, task)
    
    target_match = re.search(r'(\d+)\s+or\s+higher', task)
    if not target_match:
        target_match = re.search(r'at\s+least\s+(\d+)', task)
    if not target_match:
        target_match = re.search(r'roll(?:ing)?\s+(?:a\s+)?sum\s+of\s+(\d+)\s+or\s+more', task, re.IGNORECASE)
    if not target_match:
        target_match = re.search(r'sum\s+of\s+(\d+)\s+or\s+more', task, re.IGNORECASE)
    if not target_match:
        return None
    
    target = int(target_match.group(1))
    
    if not dice:
        return None
    
    # Parse dice: each entry is (count, faces)
    # For each die type, we need to count ways to get each possible sum
    # Then combine all dice types
    
    dice_list = []
    for count_str, faces_str in dice:
        count = int(count_str)
        faces = int(faces_str)
        dice_list.append((count, faces))
    
    # For each die group, compute the distribution of sums
    # Then convolve all distributions together
    
    def die_distribution(num_dice, faces):
        """Return dict: sum -> number of ways"""
        min_sum = num_dice
        max_sum = num_dice * faces
        dist = [0] * (max_sum + 1)
        
        # DP: for each die, track ways to get each sum
        dp = [0] * (max_sum + 1)
        dp[0] = 1
        for _ in range(num_dice):
            new_dp = [0] * (max_sum + 1)
            for s in range(max_sum + 1):
                if dp[s] == 0:
                    continue
                for roll in range(1, faces + 1):
                    if s + roll <= max_sum:
                        new_dp[s + roll] += dp[s]
            dp = new_dp
        return dp
    
    # Get distribution for each die group
    distributions = []
    for count, faces in dice_list:
        dist = die_distribution(count, faces)
        distributions.append(dist)
    
    # Convolve all distributions
    # Start with the first distribution
    if not distributions:
        return None
    
    combined = distributions[0]
    for dist in distributions[1:]:
        new_combined = [0] * (len(combined) + len(dist) - 1)
        for i in range(len(combined)):
            if combined[i] == 0:
                continue
            for j in range(len(dist)):
                if dist[j] == 0:
                    continue
                new_combined[i + j] += combined[i] * dist[j]
        combined = new_combined
    
    total_outcomes = 1
    for count, faces in dice_list:
        total_outcomes *= faces ** count
    
    favorable = sum(combined[s] for s in range(target, len(combined)))
    
    g = gcd(favorable, total_outcomes)
    num = favorable // g
    den = total_outcomes // g
    
    return f"{num}/{den}"


def _family_relations(task, env):
    """Solve family relation problems."""
    # First try to solve "How many sisters does X's brother have?" type questions
    match = re.search(r'(\w+)\s+has\s+(\d+)\s+brothers?\s+and\s+she\s+also\s+has\s+(\d+)\s+sisters?\.\s+How\s+many\s+sisters\s+does\s+.*?brother\s+have\?', task, re.IGNORECASE)
    if match:
        name = match.group(1)
        brothers = int(match.group(2))
        sisters = int(match.group(3))
        answer = sisters + 1
        return str(answer)
    
    match = re.search(r'(\w+)\s+has\s+(\d+)\s+brothers?\s+and\s+she\s+also\s+has\s+(\d+)\s+sisters?\.\s+How\s+many\s+brothers\s+does\s+.*?sister\s+have\?', task, re.IGNORECASE)
    if match:
        brothers = int(match.group(2))
        return str(brothers)
    
    match = re.search(r'(\w+)\s+has\s+(\d+)\s+brothers?\s+and\s+she\s+also\s+has\s+(\d+)\s+sisters?\.\s+How\s+many\s+sisters\s+does\s+.*?sister\s+have\?', task, re.IGNORECASE)
    if match:
        sisters = int(match.group(3))
        answer = sisters - 1
        return str(sisters - 1)
    
    # General family relation parsing
    lines = task.strip().split('\n')
    
    # Build a graph of relationships
    parent_of = defaultdict(list)  # parent -> children
    spouse_of = defaultdict(set)   # person -> spouse
    all_people = set()
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        m = re.search(r'(\w+)\s+is\s+married\s+to\s+(\w+)', line)
        if m:
            x, y = m.group(1), m.group(2)
            spouse_of[x].add(y)
            spouse_of[y].add(x)
            all_people.add(x)
            all_people.add(y)
            continue
        
        m = re.search(r'(\w+)\s+and\s+(\w+)\s+have\s+(?:a\s+)?child(?:ren)?\s+called\s+([\w\s]+?)(?:\.|$)', line)
        if m:
            x, y, z_str = m.group(1), m.group(2), m.group(3).strip()
            children = re.split(r'\s+and\s+', z_str)
            for child in children:
                child = child.strip()
                if child:
                    parent_of[x].append(child)
                    parent_of[y].append(child)
                    all_people.add(child)
            continue
    
    # Find the question
    question_match = re.search(r'What\s+is\s+(\w+)\s+to\s+(\w+)', task)
    if not question_match:
        prompt = task + "\n\nWhat is the relationship of the first person to the second person? Respond with ONLY the single word answer."
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        return _extract_answer(reply)
    
    person1 = question_match.group(1)  # The person whose relationship we want
    person2 = question_match.group(2)  # The reference person
    
    # Helper to determine gender from context
    def get_gender(person):
        # Check if person is mentioned as a child - we can't always determine gender
        # Try to use small model
        prompt = f"In this family:\n{task}\n\nIs {person} a man or a woman? Answer with just one word: man or woman."
        reply = env.small(prompt, temperature=0.0, max_tokens=30)
        reply_lower = reply.lower().strip()
        if 'woman' in reply_lower or 'female' in reply_lower or 'girl' in reply_lower or 'she' in reply_lower:
            return 'female'
        else:
            return 'male'
    
    def get_gender_child(person):
        prompt = f"In this family:\n{task}\n\nIs {person} a boy or a girl? Answer with just one word: boy or girl."
        reply = env.small(prompt, temperature=0.0, max_tokens=30)
        reply_lower = reply.lower().strip()
        if 'girl' in reply_lower or 'female' in reply_lower or 'she' in reply_lower:
            return 'female'
        else:
            return 'male'
    
    # Check if person1 is a child of person2
    if person1 in parent_of.get(person2, []):
        gender = get_gender_child(person1)
        if gender == 'female':
            return "daughter"
        else:
            return "son"
    
    # Check if person2 is a child of person1
    if person2 in parent_of.get(person1, []):
        gender = get_gender(person1)
        if gender == 'female':
            return "mother"
        else:
            return "father"
    
    # Check if person1 is spouse of person2
    if person2 in spouse_of.get(person1, set()):
        gender = get_gender(person1)
        if gender == 'female':
            return "wife"
        else:
            return "husband"
    
    # Check if person1 is a sibling of person2
    parents1 = set()
    parents2 = set()
    for p, children in parent_of.items():
        if person1 in children:
            parents1.add(p)
        if person2 in children:
            parents2.add(p)
    
    if parents1 & parents2:
        gender = get_gender_child(person1)
        if gender == 'female':
            return "sister"
        else:
            return "brother"
    
    # Check if person1 is a grandchild of person2
    for child in parent_of.get(person2, []):
        if person1 in parent_of.get(child, []):
            gender = get_gender_child(person1)
            if gender == 'female':
                return "granddaughter"
            else:
                return "grandson"
    
    # Check if person1 is a grandparent of person2
    for child in parent_of.get(person1, []):
        if person2 in parent_of.get(child, []):
            gender = get_gender(person1)
            if gender == 'female':
                return "grandmother"
            else:
                return "grandfather"
    
    # Check in-law relationships
    # person1 is spouse of person2's child -> person1 is son-in-law or daughter-in-law of person2
    for child in parent_of.get(person2, []):
        if person1 in spouse_of.get(child, set()):
            gender = get_gender(person1)
            if gender == 'female':
                return "daughter-in-law"
            else:
                return "son-in-law"
    
    # person1 is parent of person2's spouse -> person1 is mother-in-law or father-in-law of person2
    for spouse in spouse_of.get(person2, set()):
        if person2 in parent_of.get(person1, []):
            # person1 is parent of person2's spouse
            gender = get_gender(person1)
            if gender == 'female':
                return "mother-in-law"
            else:
                return "father-in-law"
    
    # person2 is spouse of person1's child -> person2 is son-in-law or daughter-in-law of person1
    # (This means person1 is mother-in-law or father-in-law of person2)
    for child in parent_of.get(person1, []):
        if person2 in spouse_of.get(child, set()):
            gender = get_gender(person1)
            if gender == 'female':
                return "mother-in-law"
            else:
                return "father-in-law"
    
    # person2 is parent of person1's spouse -> person2 is mother-in-law or father-in-law of person1
    # (This means person1 is son-in-law or daughter-in-law of person2)
    for spouse in spouse_of.get(person1, set()):
        if person1 in parent_of.get(person2, []):
            # person2 is parent of person1's spouse, so person1 is child-in-law of person2
            gender = get_gender(person1)
            if gender == 'female':
                return "daughter-in-law"
            else:
                return "son-in-law"
    
    # Check for sibling-in-law: person1 is spouse of person2's sibling
    for sibling_parent in (parents1 & parents2):
        for sibling in parent_of.get(sibling_parent, []):
            if sibling == person2:
                # person1 and person2 are siblings-in-law if person1 is spouse of person2's sibling
                pass
    
    # person1 is spouse of person2's sibling
    for parent in parents2:
        for sibling in parent_of.get(parent, []):
            if sibling != person2 and person1 in spouse_of.get(sibling, set()):
                gender = get_gender(person1)
                if gender == 'female':
                    return "sister-in-law"
                else:
                    return "brother-in-law"
    
    # person2 is spouse of person1's sibling
    for parent in parents1:
        for sibling in parent_of.get(parent, []):
            if sibling != person1 and person2 in spouse_of.get(sibling, set()):
                gender = get_gender(person1)
                if gender == 'female':
                    return "sister-in-law"
                else:
                    return "brother-in-law"
    
    # Fallback: use small model
    prompt = task + "\n\nWhat is the relationship of " + person1 + " to " + person2 + "? Respond with ONLY the single word or hyphenated word answer."
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    return _extract_answer(reply)


def _probability_coin_flips(task, env):
    """Solve probability of coin flips problems."""
    match = re.search(r'at\s+least\s+(\d+)\s+heads\s+in\s+(\d+)\s+fair\s+coin\s+flips', task, re.IGNORECASE)
    if match:
        min_heads = int(match.group(1))
        total_flips = int(match.group(2))
        
        total_outcomes = 2 ** total_flips
        favorable = 0
        for heads in range(min_heads, total_flips + 1):
            favorable += math.comb(total_flips, heads)
        
        g = gcd(favorable, total_outcomes)
        return f"{favorable // g}/{total_outcomes // g}"
    
    match = re.search(r'exactly\s+(\d+)\s+heads\s+in\s+(\d+)\s+fair\s+coin\s+flips', task, re.IGNORECASE)
    if match:
        heads = int(match.group(1))
        total_flips = int(match.group(2))
        
        favorable = math.comb(total_flips, heads)
        total_outcomes = 2 ** total_flips
        g = gcd(favorable, total_outcomes)
        return f"{favorable // g}/{total_outcomes // g}"
    
    return None


def _currency_math(task, env):
    """Solve currency arithmetic problems."""
    match = re.search(r'has\s+[£$€]?\s*(\d+\.?\d*)\s+and\s+wants\s+to\s+buy\s+(\d+)\s+\w+\s+.*?Each\s+\w+\s+costs\s+[£$€]?\s*(\d+\.?\d*)', task, re.IGNORECASE)
    if match:
        starting = float(match.group(1))
        quantity = int(match.group(2))
        unit_price = float(match.group(3))
        total_cost = quantity * unit_price
        remaining = starting - total_cost
        remaining = round(remaining, 2)
        if remaining == int(remaining):
            return str(int(remaining))
        else:
            return str(remaining)
    
    if 'left' in task_lower or 'remaining' in task_lower:
        match = re.search(r'has\s+[£$€]?\s*(\d+\.?\d*)\s+and\s+wants\s+to\s+buy\s+(\d+)\s+\w+\s+.*?costs\s+[£$€]?\s*(\d+\.?\d*)', task, re.IGNORECASE)
        if match:
            starting = float(match.group(1))
            quantity = int(match.group(2))
            unit_price = float(match.group(3))
            total_cost = quantity * unit_price
            remaining = starting - total_cost
            remaining = round(remaining, 2)
            if remaining == int(remaining):
                return str(int(remaining))
            else:
                return str(remaining)
    
    return None


def _direct_python_eval(task, env):
    """Try to directly evaluate mathematical expressions in the task."""
    matches = re.findall(r'\(([^()]+)\)', task)
    for expr in matches:
        expr_clean = expr.strip()
        if re.match(r'^[0-9xXa-fA-F\s\+\-\*\/\(\)\.]+$', expr_clean):
            try:
                if '0x' in expr_clean.lower():
                    result = eval(expr_clean)
                    if result >= 0:
                        return "0x" + format(result, 'x')
                    else:
                        return "-0x" + format(abs(result), 'x')
                else:
                    result = eval(expr_clean)
                    if isinstance(result, float) and result == int(result):
                        return str(int(result))
                    return str(result)
            except:
                continue
    return None


def _solve_with_python(task, env):
    """Try to solve using Python code generated by the small model."""
    prompt = task + """

Write a short Python program that computes the answer. Print only the final answer, no explanation. Use print() to output the answer. Keep it simple and use basic math. If the answer is a fraction, print it as "num/den" in reduced form. If the answer is a decimal, print it without trailing zeros."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = reply
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0]
    elif "```" in reply:
        code = reply.split("```")[1]
    
    lines = code.strip().split('\n')
    clean_lines = []
    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue
        if line_stripped.startswith('#'):
            continue
        clean_lines.append(line)
    
    code = '\n'.join(clean_lines)
    
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = _extract_answer(stdout)
            if answer:
                return answer
    except:
        pass
    
    return None


def _generic_math(task, env):
    """Try to solve general math problems using Python."""
    numbers = re.findall(r'\d+\.?\d*', task)
    if len(numbers) < 2:
        return None
    
    task_lower = task.lower()
    
    if 'sum' in task_lower or 'add' in task_lower or 'total' in task_lower:
        code = f"nums = {numbers}\nprint(sum(nums))"
    elif 'product' in task_lower or 'multiply' in task_lower or 'times' in task_lower:
        code = f"nums = {numbers}\nresult = 1\nfor n in nums:\n    result *= n\nprint(result)"
    elif 'average' in task_lower or 'mean' in task_lower:
        code = f"nums = {numbers}\nprint(sum(nums) / len(nums))"
    elif 'difference' in task_lower or 'subtract' in task_lower:
        code = f"nums = {numbers}\nprint(nums[0] - nums[1])"
    else:
        return None
    
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return _extract_answer(stdout)
    except:
        pass
    
    return None


def _word_problem(task, env):
    """Solve word problems using Python."""
    prompt = task + """

Write a short Python program that solves this word problem. Print only the final numeric answer. Use variables to track quantities. Show your work with comments but only print the final answer."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = reply
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0]
    elif "```" in reply:
        code = reply.split("```")[1]
    
    lines = code.strip().split('\n')
    clean_lines = []
    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue
        if line_stripped.startswith('#'):
            continue
        clean_lines.append(line)
    
    code = '\n'.join(clean_lines)
    
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = _extract_answer(stdout)
            if answer:
                return answer
    except:
        pass
    
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    task_lower = task.lower()
    
    # Word reversal (check early since it's specific)
    if ('reverse' in task_lower or 'backward' in task_lower or 'spell' in task_lower) and \
       ('word' in task_lower or 'list' in task_lower):
        result = _reverse_words(task, env)
        if result is not None:
            return result
    
    # Hex arithmetic (check early)
    if '0x' in task or 'hex' in task_lower or 'hexidecimal' in task_lower or 'hexadecimal' in task_lower:
        result = _hex_math(task, env)
        if result is not None:
            return result
    
    # Currency math
    if any(c in task for c in ['£', '$', '€']) and ('left' in task_lower or 'remaining' in task_lower or 'how much' in task_lower):
        result = _currency_math(task, env)
        if result is not None:
            return result
    
    # Bit count
    if 'bit' in task_lower and ('binary' in task_lower or 'representation' in task_lower):
        result = _bit_count(task, env)
        if result is not None:
            return result
    
    # Base conversion
    if 'base' in task_lower and ('convert' in task_lower or 'number' in task_lower):
        result = _base_conversion(task, env)
        if result is not None:
            return result
    
    # Letter counting
    if 'letter' in task_lower and ('appear' in task_lower or 'how many' in task_lower or 'times' in task_lower):
        result = _count_letter(task, env)
        if result is not None:
            return result
    
    # Caesar cipher
    if 'caesar' in task_lower and ('cipher' in task_lower or 'decrypt' in task_lower):
        result = _caesar_cipher(task, env)
        if result is not None:
            return result
    
    # Leg counting
    if 'legs' in task_lower and ('how many' in task_lower or 'total' in task_lower):
        result = _count_legs(task, env)
        if result is not None:
            return result
    
    # Binary swaps
    if 'binary' in task_lower and ('alternating' in task_lower or 'swap' in task_lower):
        result = _binary_swaps(task, env)
        if result is not None:
            return result
    
    # Family relations
    if any(word in task_lower for word in ['father', 'mother', 'son', 'daughter', 'brother', 'sister',
                                             'married', 'child', 'relation', 'family', 'husband', 'wife',
                                             'in-law', 'in law']):
        result = _family_relations(task, env)
        if result:
            return result
    
    # Probability of coin flips
    if 'probability' in task_lower and 'coin' in task_lower and 'flip' in task_lower:
        result = _probability_coin_flips(task, env)
        if result is not None:
            return result
    
    # Dice probability
    if 'dice' in task_lower or 'die' in task_lower or 'd6' in task_lower or 'd20' in task_lower:
        if 'probability' in task_lower or 'odds' in task_lower or 'chance' in task_lower:
            result = _dice_probability(task, env)
            if result is not None:
                return result
    
    # Direct Python eval for simple math expressions
    result = _direct_python_eval(task, env)
    if result is not None:
        return result
    
    # Try Python-based solution for mathematical problems
    if any(word in task_lower for word in ['calculate', 'compute', 'what is', 'how many', 'find',
                                            'determine', 'solve', 'probability', 'percent',
                                            'fraction', 'odds', 'chance']):
        result = _solve_with_python(task, env)
        if result:
            return result
    
    # Word problems
    if any(word in task_lower for word in ['how many', 'how much', 'find', 'determine', 'calculate']):
        result = _word_problem(task, env)
        if result:
            return result
    
    # Generic math
    result = _generic_math(task, env)
    if result is not None:
        return result
    
    # Fallback: use small model with direct answer request
    reply = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=350)
    return _extract_answer(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Focus on making solve() more robust: try multiple strategies, use Python execution for math, and handle edge cases.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
