
"""Version 14: fix leg counting (wasps, plurals), hex expressions with shifts, multi-step word problems; add general arithmetic/word-problem solver."""

FENCE = "`" * 3

ANIMAL_LEGS = {
    # birds (2)
    "chicken": 2, "chickens": 2, "hen": 2, "hens": 2, "rooster": 2, "roosters": 2,
    "duck": 2, "ducks": 2, "goose": 2, "geese": 2, "bird": 2, "birds": 2,
    "pigeon": 2, "pigeons": 2, "parrot": 2, "parrots": 2, "eagle": 2, "eagles": 2,
    "owl": 2, "owls": 2, "crow": 2, "crows": 2, "penguin": 2, "penguins": 2,
    "ostrich": 2, "ostriches": 2, "flamingo": 2, "flamingos": 2,
    "kangaroo": 2, "kangaroos": 2, "bat": 2, "bats": 2,
    "sparrow": 2, "sparrows": 2, "robin": 2, "robins": 2, "swan": 2, "swans": 2,
    "turkey": 2, "turkeys": 2, "peacock": 2, "peacocks": 2, "canary": 2, "canaries": 2,
    "hummingbird": 2, "hummingbirds": 2, "woodpecker": 2, "woodpeckers": 2,
    "cardinal": 2, "cardinals": 2, "bluejay": 2, "bluejays": 2, "finch": 2, "finches": 2,
    "hawk": 2, "hawks": 2, "falcon": 2, "falcons": 2, "vulture": 2, "vultures": 2,
    "dove": 2, "doves": 2, "quail": 2, "quails": 2, "stork": 2, "storks": 2,
    "heron": 2, "herons": 2, "crane": 2, "cranes": 2, "pelican": 2, "pelicans": 2,
    "seagull": 2, "seagulls": 2, "gull": 2, "gulls": 2, "chick": 2, "chicks": 2,
    # quadrupeds (4)
    "cow": 4, "cows": 4, "pig": 4, "pigs": 4, "horse": 4, "horses": 4,
    "dog": 4, "dogs": 4, "cat": 4, "cats": 4, "sheep": 4, "goat": 4, "goats": 4,
    "lion": 4, "lions": 4, "tiger": 4, "tigers": 4, "elephant": 4, "elephants": 4,
    "deer": 4, "deers": 4, "rabbit": 4, "rabbits": 4, "mouse": 4, "mice": 4, "rat": 4, "rats": 4,
    "frog": 4, "frogs": 4, "toad": 4, "toads": 4, "turtle": 4, "turtles": 4, "tortoise": 4, "tortoises": 4,
    "crocodile": 4, "crocodiles": 4, "alligator": 4, "alligators": 4, "lizard": 4, "lizards": 4,
    "bear": 4, "bears": 4, "wolf": 4, "wolves": 4, "fox": 4, "foxes": 4,
    "monkey": 4, "monkeys": 4, "ape": 4, "apes": 4, "gorilla": 4, "gorillas": 4,
    "camel": 4, "camels": 4, "donkey": 4, "donkeys": 4, "zebra": 4, "zebras": 4,
    "giraffe": 4, "giraffes": 4, "hippo": 4, "hippos": 4, "rhino": 4, "rhinos": 4,
    "buffalo": 4, "buffaloes": 4, "bison": 4, "moose": 4, "elk": 4, "squirrel": 4, "squirrels": 4,
    "hamster": 4, "hamsters": 4, "otter": 4, "otters": 4, "badger": 4, "badgers": 4,
    "raccoon": 4, "raccoons": 4, "skunk": 4, "skunks": 4, "panda": 4, "pandas": 4,
    "koala": 4, "koalas": 4, "sloth": 4, "sloths": 4, "llama": 4, "llamas": 4,
    "alpaca": 4, "alpacas": 4, "antelope": 4, "antelopes": 4, "gazelle": 4, "gazelles": 4,
    "cheetah": 4, "cheetahs": 4, "leopard": 4, "leopards": 4, "jaguar": 4, "jaguars": 4,
    "panther": 4, "panthers": 4, "cougar": 4, "cougars": 4, "lynx": 4, "lynxes": 4,
    "puma": 4, "pumas": 4, "bobcat": 4, "bobcats": 4, "hyena": 4, "hyenas": 4,
    "jackal": 4, "jackals": 4, "coyote": 4, "coyotes": 4, "dingo": 4, "dingoes": 4,
    "wombat": 4, "wombats": 4, "possum": 4, "possums": 4, "opossum": 4, "opossums": 4,
    "porcupine": 4, "porcupines": 4, "hedgehog": 4, "hedgehogs": 4, "armadillo": 4, "armadillos": 4,
    "beaver": 4, "beavers": 4, "mole": 4, "moles": 4, "weasel": 4, "weasels": 4,
    "ferret": 4, "ferrets": 4, "mink": 4, "minks": 4, "sable": 4, "sables": 4,
    "mule": 4, "mules": 4, "ox": 4, "oxen": 4, "bull": 4, "bulls": 4, "calf": 4, "calves": 4,
    "lamb": 4, "lambs": 4, "piglet": 4, "piglets": 4, "foal": 4, "foals": 4,
    "puppy": 4, "puppies": 4, "kitten": 4, "kittens": 4, "cub": 4, "cubs": 4,
    "fawn": 4, "fawns": 4, "joey": 4, "joeys": 4, "warthog": 4, "warthogs": 4,
    "meerkat": 4, "meerkats": 4, "mongoose": 4, "mongooses": 4, "lemur": 4, "lemurs": 4,
    "baboon": 4, "baboons": 4, "chimp": 4, "chimps": 4, "chimpanzee": 4, "chimpanzees": 4,
    "orangutan": 4, "orangutans": 4, "gibbon": 4, "gibbons": 4, "marmoset": 4, "marmosets": 4,
    "tamarin": 4, "tamarins": 4, "capuchin": 4, "capuchins": 4, "mandrill": 4, "mandrills": 4,
    # insects (6)
    "ant": 6, "ants": 6, "insect": 6, "insects": 6, "bee": 6, "bees": 6,
    "fly": 6, "flies": 6, "beetle": 6, "beetles": 6, "cockroach": 6, "cockroaches": 6,
    "cricket": 6, "crickets": 6, "mantis": 6, "mantiss": 6, "mantises": 6, "praying mantis": 6,
    "praying mantiss": 6, "praying mantises": 6, "grasshopper": 6, "grasshoppers": 6,
    "dragonfly": 6, "dragonflies": 6, "mosquito": 6, "mosquitoes": 6,
    "termite": 6, "termites": 6, "flea": 6, "fleas": 6, "louse": 6, "lice": 6,
    "firefly": 6, "fireflys": 6, "fireflies": 6,
    "wasp": 6, "wasps": 6, "hornet": 6, "hornets": 6, "bumblebee": 6, "bumblebees": 6,
    "moth": 6, "moths": 6, "butterfly": 6, "butterflies": 6, "caterpillar": 6, "caterpillars": 6,
    "ladybug": 6, "ladybugs": 6, "ladybird": 6, "ladybirds": 6,
    "locust": 6, "locusts": 6, "cicada": 6, "cicadas": 6, "aphid": 6, "aphids": 6,
    "weevil": 6, "weevils": 6, "silverfish": 6, "silverfishes": 6,
    "earwig": 6, "earwigs": 6, "mayfly": 6, "mayflies": 6, "stonefly": 6, "stoneflies": 6,
    "caddisfly": 6, "caddisflies": 6, "dobsonfly": 6, "dobsonflies": 6,
    "antlion": 6, "antlions": 6, "lacewing": 6, "lacewings": 6,
    "scarab": 6, "scarabs": 6, "dung beetle": 6, "dung beetles": 6,
    "stag beetle": 6, "stag beetles": 6, "rhinoceros beetle": 6, "rhinoceros beetles": 6,
    "click beetle": 6, "click beetles": 6, "weevil": 6, "weevils": 6,
    "praying mantis": 6, "praying mantises": 6, "stick insect": 6, "stick insects": 6,
    "leaf insect": 6, "leaf insects": 6, "walking stick": 6, "walking sticks": 6,
    "water bug": 6, "water bugs": 6, "water beetle": 6, "water beetles": 6,
    "water strider": 6, "water striders": 6, "pond skater": 6, "pond skaters": 6,
    "backswimmer": 6, "backswimmers": 6, "water boatman": 6, "water boatmen": 6,
    # arachnids (8)
    "spider": 8, "spiders": 8, "scorpion": 8, "scorpions": 8, "tick": 8, "ticks": 8,
    "mite": 8, "mites": 8, "tarantula": 8, "tarantulas": 8, "black widow": 8, "black widows": 8,
    "brown recluse": 8, "brown recluses": 8, "daddy longlegs": 8, "harvestman": 8, "harvestmen": 8,
    "chigger": 8, "chiggers": 8, "dust mite": 8, "dust mites": 8,
    # octopus (8)
    "octopus": 8, "octopuses": 8, "octopi": 8,
    # crustaceans (10)
    "crab": 10, "crabs": 10, "lobster": 10, "lobsters": 10,
    "shrimp": 10, "shrimps": 10, "prawn": 10, "prawns": 10, "squid": 10, "squids": 10,
    "crayfish": 10, "crayfishes": 10, "crawfish": 10, "crawfishes": 10,
    "barnacle": 10, "barnacles": 10, "krill": 10, "krills": 10,
    "hermit crab": 10, "hermit crabs": 10, "king crab": 10, "king crabs": 10,
    "spiny lobster": 10, "spiny lobsters": 10, "mantis shrimp": 10, "mantis shrimps": 10,
    # starfish (5)
    "starfish": 5, "starfishes": 5, "starfishs": 5, "sea star": 5, "sea stars": 5,
    # 0 legs
    "jellyfish": 0, "jellyfishes": 0, "jellyfishs": 0,
    "leech": 0, "leeches": 0, "leechs": 0,
    "snake": 0, "snakes": 0, "worm": 0, "worms": 0,
    "dolphin": 0, "dolphins": 0, "whale": 0, "whales": 0, "shark": 0, "sharks": 0,
    "fish": 0, "fishes": 0, "eel": 0, "eels": 0, "seal": 0, "seals": 0, "walrus": 0, "walruses": 0,
    "octopuses": 8, "octopi": 8,
    "clam": 0, "clams": 0, "oyster": 0, "oysters": 0, "mussel": 0, "mussels": 0,
    "snail": 0, "snails": 0, "slug": 0, "slugs": 0, "earthworm": 0, "earthworms": 0,
    "tapeworm": 0, "tapeworms": 0, "flatworm": 0, "flatworms": 0, "roundworm": 0, "roundworms": 0,
    "sea cucumber": 0, "sea cucumbers": 0, "sea urchin": 0, "sea urchins": 0,
    "coral": 0, "corals": 0, "sponge": 0, "sponges": 0, "anemone": 0, "anemones": 0,
    "manatee": 0, "manatees": 0, "dugong": 0, "dugongs": 0, "narwhal": 0, "narwhals": 0,
    "orca": 0, "orcas": 0, "killer whale": 0, "killer whales": 0,
    "stingray": 0, "stingrays": 0, "manta ray": 0, "manta rays": 0, "ray": 0, "rays": 0,
    "moray": 0, "morays": 0, "barracuda": 0, "barracudas": 0, "piranha": 0, "piranhas": 0,
    "salmon": 0, "salmon": 0, "trout": 0, "trout": 0, "tuna": 0, "tuna": 0,
    "cod": 0, "cod": 0, "halibut": 0, "halibut": 0, "flounder": 0, "flounder": 0,
    "bass": 0, "bass": 0, "carp": 0, "carp": 0, "goldfish": 0, "goldfishes": 0,
    "guppy": 0, "guppies": 0, "minnow": 0, "minnows": 0, "catfish": 0, "catfishes": 0,
    "swordfish": 0, "swordfishes": 0, "sailfish": 0, "sailfishes": 0,
    "clownfish": 0, "clownfishes": 0, "angelfish": 0, "angelfishes": 0,
    "seahorse": 0, "seahorses": 0, "sturgeon": 0, "sturgeons": 0,
    # many legs
    "woodlouse": 14, "woodlice": 14, "woodlouses": 14, "pill bug": 14, "pill bugs": 14,
    "roly-poly": 14, "roly-polies": 14, "sowbug": 14, "sowbugs": 14,
    "millipede": 100, "millipedes": 100, "centipede": 100, "centipedes": 100,
    # humans (2)
    "human": 2, "humans": 2, "person": 2, "people": 2, "man": 2, "men": 2, "woman": 2, "women": 2,
    "boy": 2, "boys": 2, "girl": 2, "girls": 2, "child": 2, "children": 2,
    "baby": 2, "babies": 2, "toddler": 2, "toddlers": 2, "adult": 2, "adults": 2,
    "kid": 2, "kids": 2, "teenager": 2, "teenagers": 2, "teen": 2, "teens": 2,
    "grandmother": 2, "grandmothers": 2, "grandfather": 2, "grandfathers": 2,
    "mother": 2, "mothers": 2, "father": 2, "fathers": 2, "parent": 2, "parents": 2,
    "son": 2, "sons": 2, "daughter": 2, "daughters": 2, "brother": 2, "brothers": 2,
    "sister": 2, "sisters": 2, "uncle": 2, "uncles": 2, "aunt": 2, "aunts": 2,
    "cousin": 2, "cousins": 2, "nephew": 2, "nephews": 2, "niece": 2, "nieces": 2,
    "friend": 2, "friends": 2, "student": 2, "students": 2, "teacher": 2, "teachers": 2,
    "worker": 2, "workers": 2, "farmer": 2, "farmers": 2, "doctor": 2, "doctors": 2,
    "nurse": 2, "nurses": 2, "chef": 2, "chefs": 2, "driver": 2, "drivers": 2,
    "pilot": 2, "pilots": 2, "soldier": 2, "soldiers": 2, "police": 2, "officer": 2, "officers": 2,
}


def extract(reply):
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


def extract_code(reply):
    if reply is None:
        return None
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "solver.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    if FENCE in reply:
        parts = reply.split(FENCE)[1:]
        for i in range(0, len(parts) - 1, 2):
            code = parts[i + 1]
            try:
                compile(code, "solver.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "solver.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def run_code(env, code):
    if not code:
        return []
    try:
        res = env.python(code)
    except Exception:
        return []
    out = (res.get("stdout") or "").strip()
    if not out:
        return []
    return [l.strip() for l in out.splitlines() if l.strip()]


def looks_like_answer(s):
    if not s:
        return False
    s = s.strip()
    if not s:
        return False
    bad_starts = ("