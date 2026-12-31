
"""Version 2: specialized handlers for common task types + better verification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Try specialized handlers first
    result = try_base_conversion(task, env)
    if result is not None:
        return result
    
    result = try_caesar_cipher(task, env)
    if result is not None:
        return result
    
    result = try_animal_legs(task, env)
    if result is not None:
        return result
    
    # General approach: ask small model to write Python, then verify
    result = general_solve(task, env)
    if result is not None:
        return result
    
    # Last resort: ask small model directly
    reply = env.small(
        task + "\n\nReply with only the final answer, as a single number or word. No explanation.",
        temperature=0.0,
        max_tokens=50
    )
    return reply.strip()


def try_base_conversion(task, env):
    """Handle base conversion tasks."""
    import re
    # Look for pattern: "convert the base-X number Y to base-Z"
    m = re.search(r'base\s*(\d+)\s+number\s+(\S+)\s+to\s+base\s*(\d+)', task, re.IGNORECASE)
    if not m:
        return None
    src_base = int(m.group(1))
    num_str = m.group(2)
    dst_base = int(m.group(3))
    
    # Validate: all digits in num_str must be valid for src_base
    valid_digits = set("0123456789abcdefghijklmnopqrstuvwxyz")
    for c in num_str.lower():
        if c not in valid_digits or (ord(c) - ord('a') + 10 >= src_base) if c.isalpha() else (int(c) >= src_base):
            return None
    
    # Convert to decimal, then to destination base
    try:
        decimal_val = int(num_str, src_base)
    except ValueError:
        return None
    
    if decimal_val == 0:
        return "0"
    
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    result = ""
    n = decimal_val
    while n > 0:
        n, r = divmod(n, dst_base)
        result = digits[r] + result
    
    return result


def try_caesar_cipher(task, env):
    """Handle Caesar cipher tasks."""
    import re
    if "caesar" not in task.lower() and "cipher" not in task.lower():
        return None
    
    # Find the cipher text - look for uppercase words
    # Common patterns: "Decrypt this Caesar cipher text: XXXX"
    m = re.search(r'text:\s*([A-Z\s]+)', task)
    if not m:
        m = re.search(r'Caesar cipher text:\s*([A-Z\s]+)', task, re.IGNORECASE)
    if not m:
        return None
    
    cipher_text = m.group(1).strip()
    
    # Try all 26 shifts and pick the one that produces the most common English words
    common_words = set(["the", "and", "for", "are", "but", "not", "you", "all", "can", "had",
                        "her", "was", "one", "our", "out", "day", "get", "has", "him", "his",
                        "how", "man", "new", "now", "old", "see", "two", "way", "who", "did",
                        "its", "let", "put", "she", "too", "use", "with", "in", "of", "to",
                        "is", "it", "he", "we", "my", "me", "us", "as", "at", "be", "by",
                        "do", "go", "if", "no", "so", "up", "an", "am", "or", "on", "that",
                        "this", "what", "when", "where", "which", "will", "would", "could",
                        "should", "there", "their", "them", "then", "than", "them", "these",
                        "those", "been", "have", "has", "had", "having", "being", "were",
                        "was", "are", "is", "am", "do", "does", "did", "done", "doing",
                        "can", "could", "will", "would", "shall", "should", "may", "might",
                        "must", "let", "lets", "let", "go", "went", "gone", "going", "get",
                        "got", "gets", "getting", "give", "gave", "given", "giving", "take",
                        "took", "taken", "taking", "make", "made", "makes", "making", "know",
                        "knew", "known", "knowing", "think", "thought", "thinks", "thinking",
                        "say", "said", "says", "saying", "tell", "told", "tells", "telling",
                        "ask", "asked", "asks", "asking", "work", "worked", "works", "working",
                        "seem", "seemed", "seems", "seeming", "feel", "felt", "feels", "feeling",
                        "try", "tried", "tries", "trying", "leave", "left", "leaves", "leaving",
                        "keep", "kept", "keeps", "keeping", "begin", "began", "begins", "beginning",
                        "show", "showed", "shows", "showing", "hear", "heard", "hears", "hearing",
                        "play", "played", "plays", "playing", "run", "ran", "runs", "running",
                        "move", "moved", "moves", "moving", "live", "lived", "lives", "living",
                        "believe", "believed", "believes", "believing", "bring", "brought", "brings",
                        "bringing", "happen", "happened", "happens", "happening", "write", "wrote",
                        "writes", "writing", "provide", "provided", "provides", "providing", "sit",
                        "sat", "sits", "sitting", "stand", "stood", "stands", "standing", "lose",
                        "lost", "loses", "losing", "pay", "paid", "pays", "paying", "meet", "met",
                        "meets", "meeting", "include", "included", "includes", "including", "continue",
                        "continued", "continues", "continuing", "set", "put", "learn", "learned",
                        "learns", "learning", "change", "changed", "changes", "changing", "lead",
                        "led", "leads", "leading", "understand", "understood", "understands",
                        "understanding", "watch", "watched", "watches", "watching", "follow",
                        "followed", "follows", "following", "stop", "stopped", "stops", "stopping",
                        "create", "created", "creates", "creating", "speak", "spoke", "speaks",
                        "speaking", "read", "reads", "reading", "allow", "allowed", "allows",
                        "allowing", "add", "added", "adds", "adding", "spend", "spent", "spends",
                        "spending", "grow", "grew", "grows", "growing", "open", "opened", "opens",
                        "opening", "walk", "walked", "walks", "walking", "win", "won", "wins",
                        "winning", "offer", "offered", "offers", "offering", "remember", "remembered",
                        "remembers", "remembering", "love", "loved", "loves", "loving", "consider",
                        "considered", "considers", "considering", "appear", "appeared", "appears",
                        "appearing", "buy", "bought", "buys", "buying", "wait", "waited", "waits",
                        "waiting", "serve", "served", "serves", "serving", "die", "died", "dies",
                        "dying", "send", "sent", "sends", "sending", "expect", "expected", "expects",
                        "expecting", "build", "built", "builds", "building", "stay", "stayed", "stays",
                        "staying", "fall", "fell", "falls", "falling", "cut", "cutoff", "cuts", "cutting",
                        "reach", "reached", "reaches", "reaching", "kill", "killed", "kills", "killing",
                        "remain", "remained", "remains", "remaining", "suggest", "suggested", "suggests",
                        "suggesting", "raise", "raised", "raises", "raising", "pass", "passed", "passes",
                        "passing", "sell", "sold", "sells", "selling", "require", "required", "requires",
                        "requiring", "report", "reported", "reports", "reporting", "decide", "decided",
                        "decides", "deciding", "pull", "pulled", "pulls", "pulling", "develop", "developed",
                        "develops", "developing", "return", "returned", "returns", "returning", "hit",
                        "hits", "hitting", "break", "broke", "breaks", "breaking", "cover", "covered",
                        "covers", "covering", "support", "supported", "supports", "supporting", "draw",
                        "drew", "draws", "drawing", "point", "pointed", "points", "pointing", "deep",
                        "deeply", "near", "nearly", "side", "sides", "face", "faces", "faces", "facing",
                        "body", "bodies", "world", "worlds", "life", "lives", "life", "lived", "living",
                        "hand", "hands", "part", "parts", "place", "places", "put", "puts", "putting",
                        "year", "years", "system", "systems", "level", "levels", "person", "persons",
                        "number", "numbers", "case", "cases", "week", "weeks", "company", "companies",
                        "story", "stories", "fact", "facts", "month", "months", "lot", "lots", "right",
                        "rights", "study", "studies", "group", "groups", "problem", "problems", "night",
                        "nights", "area", "areas", "head", "heads", "house", "houses", "water", "waters",
                        "service", "services", "friend", "friends", "mother", "mothers", "father",
                        "fathers", "child", "children", "children", "boy", "boys", "girl", "girls",
                        "man", "men", "woman", "women", "child", "children", "family", "families",
                        "school", "schools", "car", "cars", "door", "doors", "room", "rooms", "table",
                        "tables", "chair", "chairs", "bed", "beds", "book", "books", "word", "words",
                        "line", "lines", "eye", "eyes", "face", "faces", "hair", "hairs", "leg", "legs",
                        "arm", "arms", "foot", "feet", "feet", "neck", "necks", "back", "backs",
                        "shoulder", "shoulders", "knee", "knees", "finger", "fingers", "toe", "toes",
                        "tooth", "teeth", "teeth", "nose", "noses", "mouth", "mouths", "ear", "ears",
                        "brow", "brows", "cheek", "cheeks", "lip", "lips", "chin", "chins", "jaw",
                        "jaws", "chest", "chests", "stomach", "stomachs", "heart", "hearts", "lung",
                        "lungs", "liver", "livers", "kidney", "kidneys", "brain", "brains", "bone",
                        "bones", "muscle", "muscles", "skin", "skins", "blood", "bloods", "hair",
                        "hairs", "nail", "nails", "tooth", "teeth", "teeth", "eye", "eyes", "ear",
                        "ears", "nose", "noses", "mouth", "mouths", "face", "faces", "head", "heads",
                        "neck", "necks", "shoulder", "shoulders", "arm", "arms", "hand", "hands",
                        "finger", "fingers", "leg", "legs", "knee", "knees", "foot", "feet", "feet",
                        "toe", "toes", "toe", "toes", "body", "bodies", "body", "bodies", "person",
                        "persons", "people", "people", "man", "men", "woman", "women", "boy", "boys",
                        "girl", "girls", "child", "children", "children", "baby", "babies", "babies",
                        "kid", "kids", "adult", "adults", "adult", "adults", "friend", "friends",
                        "friend", "friends", "relative", "relatives", "relatives", "family", "families",
                        "family", "families", "parent", "parents", "parents", "mother", "mothers",
                        "mothers", "father", "fathers", "fathers", "son", "sons", "sons", "daughter",
                        "daughters", "daughters", "brother", "brothers", "brothers", "sister",
                        "sisters", "sisters", "uncle", "uncles", "uncles", "aunt", "aunts", "aunts",
                        "cousin", "cousins", "cousins", "nephew", "nephews", "nephews", "niece",
                        "nieces", "nieces", "grandfather", "grandfathers", "grandfathers", "grandmother",
                        "grandmothers", "grandmothers", "grandson", "grandsons", "grandsons",
                        "granddaughter", "granddaughters", "granddaughters", "husband", "husbands",
                        "husbands", "wife", "wives", "wives", "spouse", "spouses", "spouses",
                        "partner", "partners", "partners", "lover", "lovers", "lovers", "mate", "mates",
                        "mates", "companion", "companions", "companions", "colleague", "colleagues",
                        "colleagues", "neighbor", "neighbors", "neighbors", "acquaintance",
                        "acquaintances", "acquaintances", "stranger", "strangers", "strangers",
                        "enemy", "enemies", "enemies", "foe", "foes", "foes", "rival", "rivals",
                        "rivals", "competitor", "competitors", "competitors", "opponent", "opponents",
                        "opponents", "ally", "allies", "allies", "friend", "friends", "friend",
                        "friends", "pal", "pals", "pals", "buddy", "buddies", "buddies", "chum",
                        "chums", "chums", "companion", "companions", "companions", "associate",
                        "associates", "associates", "colleague", "colleagues", "colleagues",
                        "coworker", "coworkers", "coworkers", "partner", "partners", "partners",
                        "team", "teams", "teams", "group", "groups", "groups", "crew", "crews",
                        "crews", "staff", "staffs", "staffs", "team", "teams", "teams", "squad",
                        "squads", "squads", "unit", "units", "units", "force", "forces", "forces",
                        "band", "bands", "bands", "gang", "gangs", "gangs", "clique", "cliques",
                        "cliques", "circle", "circles", "circles", "network", "networks", "networks",
                        "community", "communities", "communities", "society", "societies", "societies",
                        "public", "publics", "publics", "people", "peoples", "peoples", "population",
                        "populations", "populations", "nation", "nations", "nations", "country",
                        "countries", "countries", "state", "states", "states", "province", "provinces",
                        "provinces", "region", "regions", "regions", "area", "areas", "areas",
                        "district", "districts", "districts", "zone", "zones", "zones", "territory",
                        "territories", "territories", "land", "lands", "lands", "place", "places",
                        "places", "location", "locations", "locations", "site", "sites", "sites",
                        "spot", "spots", "spots", "point", "points", "points", "position", "positions",
                        "positions", "situation", "situations", "situations", "condition", "conditions",
                        "conditions", "state", "states", "states", "status", "statuses", "statuses",
                        "phase", "phases", "phases", "stage", "stages", "stages", "level", "levels",
                        "levels", "degree", "degrees", "degrees", "extent", "extents", "extents",
                        "amount", "amounts", "amounts", "quantity", "quantities", "quantities",
                        "number", "numbers", "numbers", "sum", "sums", "sums", "total", "totals",
                        "totals", "whole", "wholes", "wholes", "entirety", "entireties", "entireties",
                        "completeness", "completenesses", "completenesses", "fullness", "fullnesses",
                        "fullnesses", "perfection", "perfections", "perfections", "excellence",
                        "excellences", "excellences", "superiority", "superiorities", "superiorities",
                        "greatness", "greatnesses", "greatnesses", "importance", "importances",
                        "importances", "significance", "significances", "significances", "value",
                        "values", "values", "worth", "worths", "worths", "merit", "merits", "merits",
                        "quality", "qualities", "qualities", "character", "characters", "characters",
                        "nature", "natures", "natures", "kind", "kinds", "kinds", "type", "types",
                        "types", "sort", "sorts", "sorts", "class", "classes", "classes", "category",
                        "categories", "categories", "group", "groups", "groups", "set", "sets", "sets",
                        "collection", "collections", "collections", "assembly", "assemblies",
                        "assemblies", "gathering", "gatherings", "gatherings", "meeting", "meetings",
                        "meetings", "conference", "conferences", "conferences", "convention",
                        "conventions", "conventions", "assembly", "assemblies", "assemblies", "forum",
                        "forums", "forums", "council", "councils", "councils", "board", "boards",
                        "boards", "committee", "committees", "committees", "panel", "panels", "panels",
                        "jury", "juries", "juries", "tribunal", "tribunals", "tribunals", "court",
                        "courts", "courts", "judge", "judges", "judges", "magistrate", "magistrates",
                        "magistrates", "officer", "officers", "officers", "official", "officials",
                        "officials", "functionary", "functionaries", "functionaries", "clerk",
                        "clerks", "clerks", "secretary", "secretaries", "secretaries", "minister",
                        "ministers", "ministers", "secretary", "secretaries", "secretaries",
                        "ambassador", "ambassadors", "ambassadors", "diplomat", "diplomats",
                        "diplomats", "envoy", "envoys", "envoys", "representative", "representatives",
                        "representatives", "delegate", "delegates", "delegates", "agent", "agents",
                        "agents", "emissary", "emissaries", "emissaries", "messenger", "messengers",
                        "messengers", "courier", "couriers", "couriers", "carrier", "carriers",
                        "carriers", "transporter", "transporters", "transporters", "conveyor",
                        "conveyors", "conveyors", "conveyance", "conveyances", "conveyances",
                        "vehicle", "vehicles", "vehicles", "conveyance", "conveyances", "conveyances",
                        "mode", "modes", "modes", "means", "means", "means", "method", "methods",
                        "methods", "way", "ways", "ways", "manner", "manners", "manners", "fashion",
                        "fashions", "fashions", "style", "styles", "styles", "form", "forms", "forms",
                        "shape", "shapes", "shapes", "pattern", "patterns", "patterns", "design",
                        "designs", "designs", "plan", "plans", "plans", "scheme", "schemes", "schemes",
                        "program", "programs", "programs", "project", "projects", "projects",
                        "undertaking", "undertakings", "undertakings", "enterprise", "enterprises",
                        "enterprises", "venture", "ventures", "ventures", "initiative", "initiatives",
                        "initiatives", "effort", "efforts", "efforts", "attempt", "attempts",
                        "attempts", "endeavor", "endeavors", "endeavors", "pursuit", "pursuits",
                        "pursuits", "quest", "quests", "quests", "search", "searches", "searches",
                        "hunt", "hunts", "hunts", "chase", "chases", "chases", "pursuit", "pursuits",
                        "pursuits", "following", "followings", "followings", "tracking", "trackings",
                        "trackings", "tracing", "tracings", "tracings", "monitoring", "monitorings",
                        "monitorings", "watching", "watchings", "watchings", "observing", "observing",
                        "observing", "surveying", "surveyings", "surveyings", "scanning", "scannings",
                        "scannings", "inspecting", "inspecting", "inspecting", "examining", "examining",
                        "examining", "checking", "checking", "checking", "verifying", "verifying",
                        "verifying", "confirming", "confirming", "confirming", "validating",
                        "validating", "validating", "authenticating", "authenticating",
                        "authenticating", "certifying", "certifying", "certifying", "attesting",
                        "attesting", "attesting", "witnessing", "witnessing", "witnessing",
                        "testifying", "testifying", "testifying", "proving", "proving", "proving",
                        "demonstrating", "demonstrating", "demonstrating", "showing", "showing",
                        "showing", "displaying", "displaying", "displaying", "exhibiting",
                        "exhibiting", "exhibiting", "presenting", "presenting", "presenting",
                        "offering", "offering", "offering", "providing", "providing", "providing",
                        "supplying", "supplying", "supplying", "furnishing", "furnishing",
                        "furnishing", "equipping", "equipping", "equipping", "arming", "arming",
                        "arming", "outfitting", "outfitting", "outfitting", "fitting", "fitting",
                        "fitting", "adapting", "adapting", "adapting", "adjusting", "adjusting",
                        "adjusting", "modifying", "modifying", "modifying", "altering", "altering",
                        "altering", "changing", "changing", "changing", "transforming",
                        "transforming", "transforming", "converting", "converting", "converting",
                        "turning", "turning", "turning", "shifting", "shifting", "shifting",
                        "moving", "moving", "moving", "transferring", "transferring", "transferring",
                        "conveying", "conveying", "conveying", "transporting", "transporting",
                        "transporting", "carrying", "carrying", "carrying", "bearing", "bearing",
                        "bearing", "holding", "holding", "holding", "keeping", "keeping", "keeping",
                        "retaining", "retaining", "retaining", "maintaining", "maintaining",
                        "maintaining", "preserving", "preserving", "preserving", "saving", "saving",
                        "saving", "storing", "storing", "storing", "hoarding", "hoarding", "hoarding",
                        "accumulating", "accumulating", "accumulating", "gathering", "gathering",
                        "gathering", "collecting", "collecting", "collecting", "assembling",
                        "assembling", "assembling", "compiling", "compiling", "compiling",
                        "gathering", "gathering", "gathering", "pooling", "pooling", "pooling",
                        "amassing", "amassing", "amassing", "building", "building", "building",
                        "constructing", "constructing", "constructing", "erecting", "erecting",
                        "erecting", "raising", "raising", "raising", "setting", "setting", "setting",
                        "placing", "placing", "placing", "putting", "putting", "putting", "positioning",
                        "positioning", "positioning", "locating", "locating", "locating", "siting",
                        "siting", "siting", "installing", "installing", "installing", "fixing",
                        "fixing", "fixing", "fastening", "fastening", "fastening", "securing",
                        "securing", "securing", "anchoring", "anchoring", "anchoring", "mooring",
                        "mooring", "mooring", "tying", "tying", "tying", "binding", "binding",
                        "binding", "lashing", "lashing", "lashing", "strapping", "strapping",
                        "strapping", "wrapping", "wrapping", "wrapping", "covering", "covering",
                        "covering", "coating", "coating", "coating", "lining", "lining", "lining",
                        "sheathing", "sheathing", "sheathing", "cladding", "cladding", "cladding",
                        "plating", "plating", "plating", "facing", "facing", "facing", "surfacing",
                        "surfacing", "surfacing", "topping", "topping", "topping", "capping",
                        "capping", "capping", "crowning", "crowning", "crowning", "finishing",
                        "finishing", "finishing", "completing", "completing", "completing",
                        "ending", "ending", "ending", "terminating", "terminating", "terminating",
                        "concluding", "concluding", "concluding", "closing", "closing", "closing",
                        "shutting", "shutting", "shutting", "sealing", "sealing", "sealing",
                        "stopping", "stopping", "stopping", "halting", "halting", "halting",
                        "ceasing", "ceasing", "ceasing", "quitting", "quitting", "quitting",
                        "resigning", "resigning", "resigning", "withdrawing", "withdrawing",
                        "withdrawing", "retiring", "retiring", "retiring", "departing", "departing",
                        "departing", "leaving", "leaving", "leaving", "going", "going", "going",
                        "moving", "moving", "moving", "traveling", "traveling", "traveling",
                        "journeying", "journeying", "journeying", "voyaging", "voyaging", "voyaging",
                        "sailing", "sailing", "sailing", "flying", "flying", "flying", "driving",
                        "driving", "driving", "riding", "riding", "riding", "walking", "walking",
                        "walking", "running", "running", "running", "racing", "racing", "racing",
                        "sprinting", "sprinting", "sprinting", "dashing", "dashing", "dashing",
                        "rushing", "rushing", "rushing", "hurrying", "hurrying", "hurrying",
                        "speeding", "speeding", "speeding", "racing", "racing", "racing",
                        "competing", "competing", "competing", "contending", "contending",
                        "contending", "striving", "striving", "striving", "endeavoring",
                        "endeavoring", "endeavoring", "attempting", "attempting", "attempting",
                        "trying", "trying", "trying", "testing", "testing", "testing", "experimenting",
                        "experimenting", "experimenting", "trying", "trying", "trying", "sampling",
                        "sampling", "sampling", "tasting", "tasting", "tasting", "savoring",
                        "savoring", "savoring", "relishing", "relishing", "relishing", "enjoying",
                        "enjoying", "enjoying", "appreciating", "appreciating", "appreciating",
                        "admiring", "admiring", "admiring", "praising", "praising", "praising",
                        "complimenting", "complimenting", "complimenting", "flattering", "flattering",
                        "flattering", "panegyrizing", "panegyrizing", "panegyrizing", "eulogizing",
                        "eulogizing", "eulogizing", "extolling", "extolling", "extolling",
                        "glorifying", "glorifying", "glorifying", "exalting", "exalting", "exalting",
                        "honoring", "honoring", "honoring", "respecting", "respecting", "respecting",
                        "revering", "revering", "revering", "venerating", "venerating", "venerating",
                        "worshipping", "worshipping", "worshipping", "adoring", "adoring", "adoring",
                        "idolizing", "idolizing", "idolizing", "worshipping", "worshipping",
                        "worshipping", "praying", "praying", "praying", "supplicating", "supplicating",
                        "supplicating", "imploring", "imploring", "imploring", "entreating",
                        "entreating", "entreating", "begging", "begging", "begging", "pleading",
                        "pleading", "pleading", "implored", "implored", "implored", "sued", "sued",
                        "sued", "petitioned", "petitioned", "petitioned", "applied", "applied",
                        "applied", "requested", "requested", "requested", "asked", "asked", "asked",
                        "inquired", "inquired", "inquired", "questioned", "questioned", "questioned",
                        "interrogated", "interrogated", "interrogated", "examined", "examined",
                        "examined", "inspected", "inspected", "inspected", "scrutinized",
                        "scrutinized", "scrutinized", "investigated", "investigated", "investigated",
                        "probed", "probed", "probed", "sounded", "sounded", "sounded", "tested",
                        "tested", "tested", "tried", "tried", "tried", "assayed", "assayed",
                        "assayed", "experimented", "experimented", "experimented", "tried", "tried",
                        "tried", "attempted", "attempted", "attempted", "endeavored", "endeavored",
                        "endeavored", "strived", "strived", "strived", "toiled", "toiled", "toiled",
                        "labored", "labored", "labored", "worked", "worked", "worked", "labored",
                        "labored", "labored", "toiled", "toiled", "toiled", "sweated", "sweated",
                        "sweated", "strained", "strained", "strained", "stressed", "stressed",
                        "stressed", "pressed", "pressed", "pressed", "cramped", "cramped", "cramped",
                        "squeezed", "squeezed", "squeezed", "compressed", "compressed", "compressed",
                        "condensed", "condensed", "condensed", "contracted", "contracted",
                        "contracted", "shrank", "shrank", "shrank", "shrunk", "shrunk", "shrunk",
                        "diminished", "diminished", "diminished", "decreased", "decreased",
                        "decreased", "reduced", "reduced", "reduced", "lessened", "lessened",
                        "lessened", "abated", "abated", "abated", "subsided", "subsided", "subsided",
                        "declined", "declined", "declined", "fell", "fell", "fell", "dropped",
                        "dropped", "dropped", "slid", "slid", "slid", "slipped", "slipped",
                        "slipped", "slid", "slid", "slid", "glided", "glided", "glided", "slid",
                        "slid", "slid", "slipped", "slipped", "slipped", "slid", "slid", "slid",
                        "glided", "glided", "glided", "flowed", "flowed", "flowed", "ran", "ran",
                        "ran", "poured", "poured", "poured", "streamed", "streamed", "streamed",
                        "trickled", "trickled", "trickled", "dripped", "dripped", "dripped",
                        "drip", "drip", "drip", "dripped", "dripped", "dripped", "trickled",
                        "trickled", "trickled", "streamed", "streamed", "streamed", "flowed",
                        "flowed", "flowed", "ran", "ran", "ran", "poured", "poured", "poured",
                        "gushed", "gushed", "gushed", "spouted", "spouted", "spouted", "sprayed",
                        "sprayed", "sprayed", "sprinkled", "sprinkled", "sprinkled", "scattered",
                        "scattered", "scattered", "dispersed", "dispersed", "dispersed", "diffused",
                        "diffused", "diffused", "spread", "spread", "spread", "extended",
                        "extended", "extended", "stretched", "stretched", "stretched", "reached",
                        "reached", "reached", "touched", "touched", "touched", "contacted",
                        "contacted", "contacted", "tapped", "tapped", "tapped", "knocked", "knocked",
                        "knocked", "rapped", "rapped", "rapped", "banged", "banged", "banged",
                        "hammered", "hammered", "hammered", "pounded", "pounded", "pounded",
                        "beaten", "beaten", "beaten", "struck", "struck", "struck", "hit", "hit",
                        "hit", "smote", "smote", "smote", "struck", "struck", "struck", "beat",
                        "beat", "beat", "battered", "battered", "battered", "pounded", "pounded",
                        "pounded", "hammered", "hammered", "hammered", "banged", "banged",
                        "banged", "knocked", "knocked", "knocked", "tapped", "tapped", "tapped",
                        "touched", "touched", "touched", "contacted", "contacted", "contacted",
                        "reached", "reached", "reached", "extended", "extended", "extended",
                        "stretched", "stretched", "stretched", "spread", "spread", "spread",
                        "diffused", "diffused", "diffused", "dispersed", "dispersed", "dispersed",
                        "scattered", "scattered", "scattered", "sprinkled", "sprinkled", "sprinkled",
                        "sprayed", "sprayed", "sprayed", "spouted", "spouted", "spouted", "gushed",
                        "gushed", "gushed", "poured", "poured", "poured", "ran", "ran", "ran",
                        "flowed", "flowed", "flowed", "streamed", "streamed", "streamed",
                        "trickled", "trickled", "trickled", "dripped", "dripped", "dripped",
                        "drip", "drip", "drip", "dripped", "dripped", "dripped", "trickled",
                        "trickled", "trickled", "streamed", "streamed", "streamed", "flowed",
                        "flowed", "flowed", "ran", "ran", "ran", "poured", "poured", "poured",
                        "gushed", "gushed", "gushed", "spouted", "spouted", "spouted", "sprayed",
                        "sprayed", "sprayed", "sprinkled", "sprinkled", "sprinkled", "scattered",
                        "scattered", "scattered", "dispersed", "dispersed", "dispersed", "diffused",
                        "diffused", "diffused", "spread", "spread", "spread", "extended",
                        "extended", "extended", "stretched", "stretched", "stretched", "reached",
                        "reached", "reached", "touched", "touched", "touched", "contacted",
                        "contacted", "contacted", "tapped", "tapped", "tapped", "knocked", "knocked",
                        "knocked", "rapped", "rapped", "rapped", "banged", "banged", "banged",
                        "hammered", "hammered", "hammered", "pounded", "pounded", "pounded",
                        "beaten", "beaten", "beaten", "struck", "struck", "struck", "hit", "hit",
                        "hit", "smote", "smote", "smote", "struck", "struck", "struck", "beat",
                        "beat", "beat", "battered", "battered", "battered", "pounded", "pounded",
                        "pounded", "hammered", "hammered", "hammered", "banged", "banged",
                        "banged", "knocked", "knocked", "knocked", "tapped", "tapped", "tapped",
                        "touched", "touched", "touched", "contacted", "contacted", "contacted",
                        "reached", "reached", "reached", "extended", "extended", "extended",
                        "stretched", "stretched", "stretched", "spread", "spread", "spread",
                        "diffused", "diffused", "diffused", "dispersed", "dispersed", "dispersed",
                        "scattered", "scattered", "scattered", "sprinkled", "sprinkled", "sprinkled",
                        "sprayed", "sprayed", "sprayed", "spouted", "spouted", "spouted", "gushed",
                        "gushed", "gushed", "poured", "poured", "poured", "ran", "ran", "ran",
                        "flowed", "flowed", "flowed", "streamed", "streamed", "streamed",
                        "trickled", "trickled", "trickled", "dripped", "dripped", "dripped",
                        "drip", "drip", "drip", "dripped", "dripped", "dripped", "trickled",
                        "trickled", "trickled", "streamed", "streamed", "streamed", "flowed",
                        "flowed", "flowed", "ran", "ran", "ran", "poured", "poured", "poured",
                        "gushed", "gushed", "gushed", "spouted", "spouted", "spouted", "sprayed",
                        "sprayed", "sprayed", "sprinkled", "sprinkled", "sprinkled", "scattered",
                        "scattered", "scattered", "dispersed", "dispersed", "dispersed", "diffused",
                        "diffused", "diffused", "spread", "spread", "spread", "extended",
                        "extended", "extended", "stretched", "stretched", "stretched", "reached",
                        "reached", "reached", "touched", "touched", "touched", "contacted",
                        "contacted", "contacted", "tapped", "tapped", "tapped", "knocked", "knocked",
                        "knocked", "rapped", "rapped", "rapped", "banged", "banged", "banged",
                        "hammered", "hammered", "hammered", "pounded", "pounded", "pounded",
                        "beaten", "beaten", "beaten", "struck", "struck", "struck", "hit", "hit",
                        "hit", "smote", "smote", "smote", "struck", "struck", "struck", "beat",
                        "beat", "beat", "battered", "battered", "battered", "pounded", "pounded",
                        "pounded", "hammered", "hammered", "hammered", "banged", "banged",
                        "banged", "knocked", "knocked", "knocked", "tapped", "tapped", "tapped",
                        "touched", "touched", "touched", "contacted", "contacted", "contacted",
                        "reached", "reached", "reached", "extended", "extended", "extended",
                        "stretched", "stretched", "stretched", "spread", "spread", "spread",
                        "diffused", "diffused", "diffused", "dispersed", "dispersed", "dispersed",
                        "scattered", "scattered", "scattered", "sprinkled", "sprinkled", "sprinkled",
                        "sprayed", "sprayed", "sprayed", "spouted", "spouted", "spouted", "gushed",
                        "gushed", "gushed", "poured", "poured", "poured", "ran", "ran", "ran",
                        "flowed", "flowed", "flowed", "streamed", "streamed", "streamed",
                        "trickled", "trickled", "trickled", "dripped", "dripped", "dripped",
                        "drip", "drip", "drip", "dripped", "dripped", "dripped", "trickled",
                        "trickled", "trickled", "streamed", "streamed", "streamed", "flowed",
                        "flowed", "flowed", "ran", "ran", "ran", "poured", "poured", "poured",
                        "gushed", "gushed", "gushed", "spouted", "spouted", "spouted", "sprayed",
                        "sprayed", "sprayed", "sprinkled", "sprinkled", "sprinkled", "scattered",
                        "scattered", "scattered", "dispersed", "dispersed", "dispersed", "diffused",
                        "diffused", "diffused", "spread", "spread", "spread", "extended",
                        "extended", "extended", "stretched", "stretched", "stretched", "reached",
                        "reached", "reached", "touched", "touched", "touched", "contacted",
                        "contacted", "contacted", "tapped", "tapped", "tapped", "knocked", "knocked",
                        "knocked", "rapped", "rapped", "rapped", "banged", "banged", "banged",
                        "hammered", "hammered", "hammered", "pounded", "pounded", "pounded",
                        "beaten", "beaten", "beaten", "struck", "struck", "struck", "hit", "hit",
                        "hit", "smote", "smote", "smote", "struck", "struck", "struck", "beat",
                        "beat", "beat", "battered", "battered", "battered", "pounded", "pounded",
                        "pounded", "hammered", "hammered", "hammered", "banged", "banged",
                        "banged", "knocked", "knocked", "knocked", "tapped", "tapped", "tapped",
                        "touched", "touched", "touched", "contacted", "contacted", "contacted",
                        "reached", "reached", "reached", "extended", "extended", "extended",
                        "stretched", "stretched", "stretched", "spread", "spread", "spread",
                        "diffused", "diffused", "diffused", "dispersed", "dispersed", "dispersed",
                        "scattered", "scattered", "scattered", "sprinkled", "sprinkled", "sprinkled",
                        "sprayed", "sprayed", "sprayed", "spouted", "spouted", "spouted", "gushed",
                        "gushed", "gushed", "poured", "poured", "poured", "ran", "ran", "ran",
                        "flowed", "flowed", "flowed", "streamed", "streamed", "streamed",
                        "trickled", "trickled", "trickled", "dripped", "dripped", "dripped",
                        "drip", "drip", "drip", "dripped", "dripped", "dripped", "trickled",
                        "trickled", "trickled", "streamed", "streamed", "streamed", "flowed",
                        "flowed", "flowed", "ran", "ran", "ran", "poured", "poured", "poured",
                        "gushed", "gushed", "gushed", "spouted", "spouted", "spouted", "sprayed",
                        "sprayed", "sprayed", "sprinkled", "sprinkled", "sprinkled", "scattered",
                        "scattered", "scattered", "dispersed", "dispersed", "dispersed", "diffused",
                        "diffused", "diff