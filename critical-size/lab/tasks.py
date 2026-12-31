"""Tasks come from Reasoning Gym, so they never run out. Families are split by KIND, and kinds are never shared between splits.
open: the agent sees these with answers.  judge: only the gate sees these.  sealed: used once, in the final exam."""
import ast, functools, math, random, re, warnings
from fractions import Fraction
warnings.filterwarnings("ignore")
KINDS = {
    "arithmetic": "chain_sum basic_arithmetic products decimal_arithmetic complex_arithmetic simple_equations",
    "number theory": "gcd lcm prime_factorization fraction_simplification count_primes",
    "bits and bases": "base_conversion count_bits bitwise_arithmetic binary_alternation",
    "text": "letter_counting spell_backward word_sequence_reversal caesar_cipher",
    "sorting and picking": "word_sorting number_sorting number_filtering number_format",
    "dates": "calendar_arithmetic time_intervals",
    "grids": "rotate_matrix pool_matrix manipulate_matrix binary_matrix largest_island",
    "chance": "dice coin_flip",
    "word problems": "gsm_symbolic leg_counting aiw family_relationships",
    "patterns": "self_reference number_sequence",
}
SPLIT_SEED = 2027


@functools.lru_cache(None)
def splits():
    """Deal the kinds at random, each to the split that has the fewest families so far."""
    ks = sorted(KINDS); random.Random(SPLIT_SEED).shuffle(ks); out = {"open": [], "judge": [], "sealed": []}
    fam = lambda s: sum(len(KINDS[k].split()) for k in out[s])
    for k in ks: out[min(out, key=lambda s: (fam(s), list(out).index(s)))].append(k)
    return out


def families(split): return [f for k in splits()[split] for f in KINDS[k].split()]


@functools.lru_cache(None)
def make(split, seed, per_family):
    """A list of {family, task, expected}. The same arguments always give the same tasks."""
    import reasoning_gym as rg
    out = []
    for f in families(split):
        d = rg.create_dataset(f, size=per_family, seed=seed * 1000 + sum(map(ord, f)) % 997)
        out += [dict(family=f, task=x["question"].strip(), expected=str(x["answer"]).strip()) for x in d]
    random.Random(seed).shuffle(out)
    return tuple(out)


def _num(s):
    s = s.replace(",", "").strip().rstrip(".")
    m = re.fullmatch(r"\$?\\d?frac\{(-?\d+)\}\{(-?\d+)\}\$?", s)
    if m: s = m[1] + "/" + m[2]
    try: return float(Fraction(s)) if "/" in s else float(s)
    except Exception: return None


def _data(s):
    try: v = ast.literal_eval(s)
    except Exception: return None
    return v if isinstance(v, (list, tuple)) else None


def _canon(v): return [_canon(x) for x in v] if isinstance(v, (list, tuple)) else (_num(str(v)) if _num(str(v)) is not None else str(v).strip())


def correct(got, expected):
    """Exact match after harmless clean-up. Never evaluates code from the agent."""
    if not isinstance(got, str): return False
    a, b = (re.sub(r"\s+", " ", s.strip().strip("`'\"$").strip()) for s in (got[:4000], expected))
    if a.lower().rstrip(".") == b.lower().rstrip("."): return True
    x, y = _num(got.strip().strip("`'\"")), _num(expected)
    if x is not None and y is not None: return math.isclose(x, y, rel_tol=1e-4, abs_tol=1e-9)
    p, q = _data(got.strip()[:4000]), _data(expected)
    return p is not None and q is not None and _canon(p) == _canon(q)
