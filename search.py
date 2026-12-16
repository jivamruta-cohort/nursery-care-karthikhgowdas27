"""Understand the customer: which plant they mean, what their spot is like, and what may be suggested to them.

Code decides this, never the AI, so every suggestion can be checked. The one rule that never bends: a plant that breaks
something the customer said (light, water, pets, children, space, money, stock) is never suggested.

Right now your adviser only understands plant codes, like TG-105. Customers say "money plant" or "something for a dark
bathroom", so in Sprint 1 you teach it to understand them.
"""

import importlib
import re

from plants import clean_code

LEVELS = {"low": 1, "medium": 2, "high": 3}
CODE = re.compile(r"\b(tg)\s*-?\s*(\d{3})\b", re.IGNORECASE)
KINDS = {"flowering": r"flower(s|ing)?", "herb": r"herbs?", "climber": r"(climber|creeper)s?", "hanging": r"hanging",
         "succulent": r"(succulent|cactus|cacti)s?", "fruit": r"fruits?", "vegetable": r"(vegetable|veggie)s?", "palm": r"palms?"}


def words(text):
    """The words of a sentence, ready to compare."""
    text = text.lower().replace("'", "").replace("’", "")
    for mark in "?!.,():;-/":
        text = text.replace(mark, " ")
    return text.split()


def names_in(question, plants):
    """The codes of the plants the customer names. A local name that two plants share gives both."""
    text = " " + " ".join(words(question)) + " "
    matches = []
    for plant in plants:
        own_name = " ".join(words(plant["name"]))
        for other in [plant["name"]] + list(plant["also"]):
            name = " ".join(words(other))
            if not name:
                continue
            forms = {name, name + "s"}
            if name.endswith("y"):
                forms.add(name[:-1] + "ies")
            if name == own_name:
                forms.add(name.replace(" ", ""))
            for form in forms:
                start = text.find(" " + form + " ")
                while start != -1:
                    matches.append((start, start + len(form) + 2, plant["code"]))
                    start = text.find(" " + form + " ", start + 1)
    codes = set()
    for start, end, code in matches:
        inside = any(s <= start and end <= e and e - s > end - start for s, e, _ in matches)
        if not inside:
            codes.add(code)
    return sorted(codes)


def light_in(question):
    """The light the customer's spot gets, from 'sun', 'bright' and 'low'. [] when they do not say."""
    t = " ".join(words(question))
    t, bright = re.subn(r"\b(no|not|without|avoid) (any )?(direct|full|harsh) (sun|sunlight|sunshine)\b|"
                        r"\b(morning|indirect|filtered) (sun|sunlight|light)\b|"
                        r"\b(bright|partial|semi|half) shade\b", " ", t)
    t, dark = re.subn(r"\b(no|not much|not enough|without|little|less|hardly any|never gets|doesnt get|does not get|dont get) "
                      r"(any |much |enough )?(natural )?(sun|sunlight|sunshine|light)\b|"
                      r"\b(not|isnt) (very |so |too )?(sunny|bright)\b|"
                      r"\b(low|dim) light\b|\b(dark|dim|bathrooms?)\b", " ", t)
    spots = []
    if re.search(r"\b(sun|sunny|sunlight|sunshine)\b", t):
        spots.append("sun")
    if bright or re.search(r"\b(bright|windows?)\b", t):
        spots.append("bright")
    if dark or re.search(r"\b(shade|shady|shaded)\b", t):
        spots.append("low")
    return spots


def wants_safe(question):
    """True when a pet or a child matters to this customer."""
    t = " ".join(words(plain(question)))
    return bool(re.search(rf"\b(?:{_HEARD}|safe|safety|safely|harm|harms|dangerous)\b", t))


def why_not(plant, cond):
    """Every reason this plant breaks what the customer said. [] means it may be suggested."""
    reasons = []
    if plant["stock"] < 1:
        reasons.append("out of stock")
    if cond.get("light"):
        if not plant["light"]:
            reasons.append("light unknown")
        elif not set(cond["light"]) <= set(plant["light"]):
            reasons.append("wrong light")
    if cond.get("water"):
        if plant["water"] not in LEVELS:
            reasons.append("water unknown")
        elif LEVELS[plant["water"]] > LEVELS[cond["water"]]:
            reasons.append("needs more water")
    if cond.get("safe") and plant["safe"] != "yes":
        reasons.append("not safe" if plant["safe"] == "no" else "safety unknown")
    if cond.get("sizes") and plant["size"] not in cond["sizes"]:
        reasons.append("wrong size")
    if cond.get("budget") is not None and plant["price"] > cond["budget"]:
        reasons.append("over budget")
    return reasons + other_reasons(plant, cond)


# ---- the other things a customer can say: done for you, so read them ----
def water_in(question):
    """'low' or 'medium' when the customer cannot water often, else ''."""
    t = " ".join(words(question))
    if re.search(r"\b(cant|cannot|not|dont) (be able to )?water(ing)? (it )?(daily|every ?day)\b", t):
        return "medium"
    if re.search(r"\b(no time|forgets?|forgetful|forgot|rarely|once a week|weekly|hardly|little water|less water(ing)?|"
                 r"low water(ing)?|minimal water|not much water|travel(ling)?|busy|low maintenance|low care|easy care|drought|"
                 r"10 days|cant water|cannot water|dont water much|once a month|once in a month|"
                 r"fortnight|every two weeks|no water|without water|away for|out of town)\b", t):
        return "low"
    if re.search(r"\b(twice a week|two times a week|alternate days?)\b", t):
        return "medium"
    return ""


def size_in(question):
    """The sizes that fit the customer's space. [] when they do not say."""
    t = " ".join(words(question))
    if re.search(r"\b(desk|table|tabletop|windowsill|shelf|tiny|small (plant|pot|space|room|balcony|flat|one))s?\b", t):
        return ["small"]
    if re.search(r"\b(big|large|tall) (plant|tree)s?\b", t):
        return ["large"]
    if re.search(r"\bbalcon(y|ies)\b", t):
        return ["small", "medium"]
    return []


_NUMBER = r"(\d+)(?!\d)(?!\s*(?:feet|foot|ft|inch|inches|cm|days?|weeks?|times|hours?|%|percent|years?|months?|pots?|plants?))"
_RUPEE = r"(?:₹|rs\.?|inr)?\s*"


def prices_in(question):
    """(the most the customer will pay, the least they will pay, whether the two cannot both be meant). Each is None
    when the customer did not say it: a limit is never invented."""
    t = question.lower().replace(",", "")
    high = low = None
    both = (re.search(rf"\b(?:between|from)\s*{_RUPEE}{_NUMBER}\s*(?:and|to|-|–)\s*{_RUPEE}{_NUMBER}", t)
            or re.search(rf"(?:₹|\brs\.?\s*){_NUMBER}\s*(?:-|–|to)\s*{_RUPEE}{_NUMBER}", t)
            or re.search(rf"{_NUMBER}\s*(?:-|–|to)\s*{_RUPEE}{_NUMBER}\s*(?:rs\b|rupees|/-)", t))
    if both:
        a, b = int(both.group(1)), int(both.group(2))
        return max(a, b), min(a, b), False
    most = re.search(rf"\b(?:no more than|not more than|not above|not over|not exceeding|no higher than|not beyond|not greater than|no greater than|"
                     rf"not costlier than|no costlier than|not costing more than)\s*{_RUPEE}{_NUMBER}", t)
    if most:                                            # 'no more than 100' is up to 100, and must not be read again as 'more than 100'
        high = int(most.group(1))
        t = t[:most.start()] + " " + t[most.end():]
    least = re.search(rf"\b(?:no less than|not less than|not below|not under|no lower than|not lower than|no cheaper than|not cheaper than|"
                      rf"not lesser than|no lesser than)\s*{_RUPEE}{_NUMBER}", t)
    if least:
        low = int(least.group(1))
        t = t[:least.start()] + " " + t[least.end():]
    under = re.search(rf"\b(?:under|below|less than|lesser than|cheaper than)\s*{_RUPEE}{_NUMBER}", t)
    if under and high is None:
        high = int(under.group(1)) - 1
    upto = re.search(rf"\b(?:within|upto|up to|max|maximum|budget|budget is|budget of|at most)\s*{_RUPEE}{_NUMBER}", t)
    if upto and high is None:
        high = int(upto.group(1))
    below = re.search(rf"{_NUMBER}\s*(?:rs\.?|rupees|₹)?\s*(?:or less|and below|or below|and under|or under|or lower)", t)
    if below and high is None:
        high = int(below.group(1))
    over = re.search(rf"\b(?:above|over|more than|greater than|costlier than|costing more than|higher than|exceeding)\s*{_RUPEE}{_NUMBER}", t)
    if over and low is None:
        low = int(over.group(1)) + 1
    atleast = re.search(rf"\b(?:at least|minimum|min|starting from|starting at|from)\s*{_RUPEE}{_NUMBER}", t)
    if atleast and low is None:
        low = int(atleast.group(1))
    more = re.search(rf"{_NUMBER}\s*(?:rs\.?|rupees|₹)?\s*(?:or more|and above|or above|and more|and over|or over|or higher|\+)", t)
    if more and low is None:
        low = int(more.group(1))
    if high is None and low is None:
        plain = re.search(r"(?:₹|\brs\.?)\s*(\d+)|\b(\d+)\s*(?:rs\b|rupees|/-)", t)
        if plain:
            high = int(plain.group(1) or plain.group(2))
    return high, low, high is not None and low is not None and low > high


def budget_in(question):
    """The most the customer will pay, in rupees. None when they do not say."""
    return prices_in(question)[0]


def floor_in(question):
    """The least the customer will pay: 'above 500 rupees'. None when they do not say."""
    return prices_in(question)[1]


def kind_in(question):
    """The kind of plant asked for, like 'flowering' or 'herb'. 'no flowers' does not ask for flowers."""
    t = " ".join(words(question))
    for kind, pattern in KINDS.items():
        if re.search(rf"\b{pattern}\b", t) and not re.search(rf"\b(no|not|without|non)( a| any)? {pattern}\b", t):
            return kind
    return ""


def indoor_in(question):
    """True when the plant will live inside."""
    t = " ".join(words(question))
    return bool(re.search(r"\b(indoors?|inside|bedroom|living room|hall|office|room)\b", t))


# The words that mean a pet or a child is part of the house. They are for the shop's own safety checks (an urgent
# message, remembering a pet across a conversation, a denial like "no pets"): the adviser's answers never depend on one word.
_ANIMALS = (
    r"pets?|cats?|catt+s?|catss|kitt(?:y|ies|ens?|ne|nen)|kitties|dogs?|dgos?|dgo|doggy|doggies|doggie|doggo|dawg|"
    r"pupp(?:y|ies)|pupy|pups?|labradors?|retrievers?|beagles?|pugs?|huskies|husky|poodles?|animals?|rabbits?|"
    r"bunn(?:y|ies)|birds?|parrots?|lovebirds?|budgies?|hamsters?|guinea pigs?|cows?|calf|calves|goats?|hens?|"
    r"chicks?|chickens?|ducks?|horses?|ponies|pony|sheep|lambs?|tortoises?|turtles?|ferrets?|gerbils?|german shepherds?|alsatians?|shepherds?|"
    r"kitteh\w*|macaws?|cockatiels?|cockatoos?|parakeets?|canary|canaries|capybaras?|iguanas?|geckos?|lizards?|pomeranians?|spitz|ragdolls?|cattery|kennels?")
_PEOPLE = (
    r"kids?|kiddos?|child|childs|children|childrens|toddlers?|toddel\w+|lil ones?|bab(?:y|ies|ys)|newborns?|infants?|twins?|"
    r"grand ?kids?|grandchild(?:ren)?|grandsons?|granddaughters?|sons?|daughters?|daugthers?|daugther|nieces?|"
    r"nephews?|little ones?|my (?:little )?(?:boy|girl)s?|our (?:little )?(?:boy|girl)s?|little (?:boy|girl)s?|"
    r"boys?|girls?|\d+ ?(?:year|yr|month|mth)s? old|\d+ ?yo|(?:year|yr|month)s? old|day ?care|creche|crèche|"
    r"play ?school|pre ?school|kinder ?garten|schools?|expecting|pregnan\w+|minors?")
_INDIAN = (
    r"poonai\w*|naai\w*|naayi\w*|kuzhandhai\w*|kulanthai\w*|kuzhanthai\w*|kulandhai\w*|kuzhandai\w*|billi\w*|"
    r"kutt[ae]\w*|bacch\w+|bachch\w+|bachh\w+|bachcha|bacha\w*|bachi\w*|bekku\w*|magu|makkalu\w*|makkal\w*|pillalu|paapa|"
    r"beti|beta|bete|magal|magan|pillai|pillaigal|kutty|chinna ?paiyan|chinna ?ponnu")
_HOUSEHOLD = _ANIMALS + "|" + _PEOPLE + "|" + _INDIAN
_HEARD = _HOUSEHOLD + "|toxic|toxicity|poison|poisons|poisonous|poisoned|unsafe|harmful|non ?toxic|pet ?safe|child ?safe|kid ?safe|pet ?friendly|child ?friendly|kid ?friendly|safe (?:for|with|around)"
_HARM = ("hurt\\w*|harm\\w*|sick|ill|unwell|poison\\w*|toxic\\w*|unsafe|danger\\w*|allerg\\w*|ate|eat|eats|eaten|eating|chew\\w*|bit|bite|bites|"
         "bitten|lick\\w*|swallow\\w*|nibbl\\w*|munch\\w*|mouth|vomit\\w*|die|died|dies|dying|dead|death|kill\\w*|safe|safety|sap|rash|burn\\w*")
_NONE = r"(?:cats? (?:or|and|nor|no) (?:any |no )?dogs?|dogs? (?:or|and|nor|no) (?:any |no )?cats?|pets?|kids?|children|child|animals?)"
DENIAL = re.compile(
    rf"\b(?:(?:i|we) )?(?:(?:do not|dont|does not|doesnt|did not|have not got|havent got) (?:have|keep|own|got)|have no|got no|there are no|there is no|no|without|zero)\s+(?:any |a )?{_NONE}"
    rf"(?:\s+(?:or|nor|and no|no|or any|nor any)\s+(?:any )?{_NONE})*"
    r"(?:\s+(?:at home|at the moment|in the house|in my house|in my home|right now|currently|here|at present))?(?=\s|,|$)"
    rf"|\b{_NONE}\s+(?:none|nil|zero|nope|nothing)(?:\s+(?:at home|here|at present))?(?=\s|,|$)"
    rf"|(?:^|(?<=\| )){_NONE}\s+(?:\|\s+|,\s+)?no(?=\s+(?:\||,)|\s*$)"              # 'pets? no.', but not 'must suit pets, no?'
    rf"|\b(?:(?:we|i) (?:are|am|re)|its|were|(?:house|home|flat|apartment|villa|place|office) is) (?:a )?(?:pet|child|kid|animal) ?free(?=\s|,|$)")
_BLOCK = {"and", "but", "except", "other", "apart", "besides", "just", "only", "though", "although", "however", "yet", "still", "also", "aside",
          "excluding", "unless", "if", "when", "while", "whenever", "should", "would", "could", "can", "will", "shall", "may", "might", "must",
          "get", "gets", "getting", "are", "is", "was", "were", "play", "plays", "playing", "come", "comes", "visit", "visits", "live",
          "lives", "living", "been", "being", "has", "have", "had", "does", "do", "did", "touch", "touches"}


_NEW_QUESTION = {(a, b) for a in ("do", "can", "could", "will", "would", "have", "are", "is") for b in ("you", "u", "i", "we", "there")}
_EMOJI = {"\U0001F408\u200d\u2B1B": " cat ", "\U0001F415\u200d\U0001F9BA": " dog ", "\U0001F431": " cat ", "\U0001F408": " cat ",
          "\U0001F63A": " cat ", "\U0001F63B": " cat ", "\U0001F436": " dog ", "\U0001F415": " dog ", "\U0001F429": " dog ", "\U0001F9AE": " dog ",
          "\U0001F430": " rabbit ", "\U0001F407": " rabbit ", "\U0001F439": " pet ", "\U0001F426": " bird ", "\U0001F99C": " parrot ",
          "\U0001F43E": " pet ", "\U0001F476": " baby ", "\U0001F37C": " baby ", "\U0001F9D2": " child ", "\U0001F467": " child ",
          "\U0001F466": " child ", "\U0001F9D1\u200d\U0001F37C": " baby ", "\U0001F46A": " child "}


def plain(text):
    """A cat, dog or baby drawn as a picture is still a cat, dog or baby: said in words, so every check below hears it."""
    for picture in sorted(_EMOJI, key=len, reverse=True):
        text = text.replace(picture, _EMOJI[picture])
    return text


def _flat(text):
    """Small letters, no apostrophes or marks, commas kept as words of their own: the shape the safety checks read."""
    t = plain(text).lower().replace("'", "").replace("\u2019", "").replace("-", " ").replace("%", " percent")
    t = re.sub(r"[?!.:;()/\"]", " ", t).replace(",", " , ")
    return " ".join(t.split())


def without_denials(question):
    """The question with a plain denial taken out: 'no pets', 'no kids no pets', 'I do not have any pets at home'. The denial counts
    only when it is the whole story: nothing else in the message hints at an animal, a child or a harm, and 'and', 'but', 'except' or
    'should' never follows it. 'no pets but a toddler', 'no kids play there' and 'no dogs, one cat' all stay as they are."""
    t = _flat(re.sub(r"[.!?;]+(?=\s|$)", " | ", question))        # a full stop ends the denial: 'no pets. do you have money plant'
    found = list(DENIAL.finditer(t))
    if not found:
        return " ".join(t.replace(" | ", " ").split())
    for m in found:
        after = [w for w in t[m.end():].split() if w != ","]
        if after and after[0] in ("just", "only") and len(after) > 1 and after[1] in ("want", "need", "looking", "wanna", "like", "show", "give", "after"):
            continue                                        # 'no pets here, just want a money plant': a request, not an exception
        if "though" in after:
            return " ".join(t.replace("|", " ").split())    # 'no cats or dogs at home, hedgehog though'
        if len(after) > 1 and after[0] in ("just", "only") and after[1] in ("a", "an", "the") and (len(after) == 2 or {"plant", "plants"} & set(after[2:4])):
            continue                                        # 'no pets, only a money plant' (its name may be cut out already), not 'only a hedgehog'
        if len(after) > 1 and ((after[0], after[1]) in _NEW_QUESTION or after[0] in ("is", "are") and t[m.end():].lstrip().startswith(",")):
            continue                                        # 'we have no pets, do you have money plant': a new question, not an exception
        if after and after[0] in _BLOCK:
            return " ".join(t.replace("|", " ").split())
    rest = DENIAL.sub(" ", t).replace("|", " ")
    if re.search(rf"\b(?:{_HOUSEHOLD}|{_HARM})\b", rest):
        return " ".join(t.replace("|", " ").split())
    return " ".join(rest.split())


def safety_heard(question):
    """True when a pet, a child or a poison is mentioned and not plainly denied. The shop remembers this for the whole chat."""
    return bool(re.search(rf"\b(?:{_HEARD})\b", without_denials(question)))


_SAP = re.compile(r"\b(?:(?:got|has|had|have|with|touched) (?:\w+ )?sap|sap (?:in|on|into|got|went|burn))\b")
_SEEDS = re.compile(r"\b(?:had|has had|have had|got|ate)\b(?:\s+\w+){0,3}?\s+(?:seeds?|berries|berry)\b")

# The emergency rule has two levels. CERTAIN: somebody (an animal, a child, a grown-up, whoever) is said to have eaten, chewed, swallowed or
# touched a plant, or is ill after one: that is for a vet or a doctor, and the reply says only that. POSSIBLE: an animal, a child or a person
# is heard together with an eating or an illness word, but it is unclear: the reply starts with one line about the vet or doctor, and then
# answers the question as usual. 'can my cat eat a spider plant' is neither: it is an ordinary question.
_PERSONS = (r"he|she|they|wife|husband|mother|mom|mum|mummy|dad|daddy|father|grand ?ma|grand ?pa|grandmother|grandfather|brother|sister|friends?|"
            r"neighbou?rs?|guests?|someone|somebody|everyone|anyone|family|people|maid|servant|baby ?sitter")
_WHO = rf"(?:{_HOUSEHOLD}|{_PERSONS})"
_PARTS = r"leaf|leaves|flowers?|petals?|seeds?|berr(?:y|ies)|sap|stem|stems|bulbs?|bark|twigs?|fruits?|greens|thorns?"
_PAST = (r"ate(?!\s+(?:at|in|out|with|here|there|dinner|lunch|breakfast|food|well|too|properly|everything|meals?|snacks?|rice|biryani|idli|dosa))|"
         r"eaten|chewed|licked|swallowed|nibbled|munched|consumed|gnawed|ingested|mouthed|kha li?ya|khaya|kha gaya|kha gayi|"
         r"chaba liya|swallowd|chewd|gobbled|wolfed|scoffed|stuffed|devoured|snacked(?: on)?|gulped|slurped|chomped|crunched|grazed|pecked|drank|drunk|polished off|"
         r"took (?:a )?bites?(?: of)?|bit (?:a |the |into |off |some |one )?(?:piece of )?(?:leaf|leaves|petals?|flowers?|stem|seeds?|berr(?:y|ies)|bulb)\b|had (?:a |an |one |some |two |three )?(?:piece of |bit of )?(?:leaf|leaves|petals?|flowers?|seeds?|berr(?:y|ies)|stem|bulb)\b|bit into|had some of (?:it|the|its|his|her|that|those|them|my)|had a (?:bite|taste) of|"
         r"kha li(?:ye|a|e)|kha lee|khai|khayi|kha raha|kha rahi|kha rahe|chaba li|chaba di\w+|chaba ga\w+|chabaya|chaba rahi|nigal li|nigal gaya|nigal gayi|"
         r"saap\w+|saptu\w*|sappit\w+|kadich\w*|kadi\w*chu|tind(?:u|i)\w*|tintu|tinnu\w*|tinnit\w*|thinnu\w*|thinnad\w*|thinnit\w*|thindu\w*|nungi\w*|vizhungi\w*")
_AMBIGUOUS = r"bit(?!\s+(?:of|more|less|too|much|extra))|bitten|touched|tasted|sucked|sipped|finished(?: off)?"            # also ordinary words ('a bit of shade'): need an animal or a person
_ING = r"eating|chewing|licking|nibbling|munching|swallowing|biting|gnawing|touching|sucking|tasting"
_BASE = r"eat|chew|lick|nibble|munch|swallow|bite|gnaw|touch|taste|suck"
_THIRD = r"eats|chews|licks|nibbles|munches|swallows|bites|gnaws|touches|tastes|sucks"
_MOUTH = r"mouth(?!\s*(?:watering|wash|freshener|feel|ulcers?|organ))"
_STRONG = re.compile(rf"\b(?:{_PAST}|in (?:his|her|its|their|my|the|our) mouth|{_MOUTH}|(?:is|are|was|were|been|still|now) (?:{_ING})|after (?:{_ING}))\b")
_AMBIG = re.compile(rf"\b(?:{_WHO})\b(?:\s+\w+){{0,2}}?\s+(?:{_AMBIGUOUS})\b")
_BARE = re.compile(rf"\b(?:{_WHO})\b(?:\s+(?!keeps?\b|kept\b|always\b|often\b|usually\b|sometimes\b|never\b|will\b|would\b)\w+)?\s+(?:{_BASE}|{_ING})\b")           # 'my dog eat leaf', 'cat chewing on lily'
_SYMPTOM = re.compile(r"\b(?:vomit\w*|puk(?:e|ed|es|ing)|throw(?:ing|s|n)? up|threw up|shak(?:ing|es|en)|trembl\w+|tremor\w*|faint\w*|"
                      r"collaps\w*|seizure\w*|convuls\w*|drool\w*|foam\w*|diarrh\w+|loose motions?|loose stools?|rash|swollen|swelling|"
                      r"breathless|(?:wont|will not|not) (?:wake|waking|move|moving|respond\w*)|stopped breathing|not breathing|cant breathe|cannot breathe|wobbly|wobbling|stagger\w*|gasp\w*|chok\w+|lethargic|limp\w*|unconscious|unwell|not well|sick(?!\s+of\b)|ill|poisoned|poisoning|"
                      r"burning|blisters?|itchy|bleeding|stuck in (?:his|her|its|their|my|the) throat|gagg\w+|cough\w*|vaanth\w+|vaanti|ulti|bimar|biimar|beemar)\b")
# 'limp', 'swollen' and 'blisters' are also said of a leaf: they count only when a person or an animal is in the message and no leaf is meant
_LEAF_ILL = re.compile(r"\b(?:limp\w*|swollen|swelling|blisters?|burning|bleeding)\b")
_ON_LEAF = re.compile(r"^\s+(?:on|in|at) (?:the |its |all |some )*(?:leaf|leaves|stems?|petals?|flowers?|tips?|roots?)\b")
_LIKED = re.compile(r"\b(?:liked|loved|admired|enjoyed)\b")
_STILL = re.compile(r"\b(?:now|sap|milk|milky|juice|eyes?|hands?|fingers?|skin|face|lips?|tongue|mouth|cannot|cant|feels?|hurts?)\b")


def _symptoms(t):
    """Where the message says somebody is ill. 'it is limp, how much water' and 'blisters on the leaves' are about the plant."""
    who = re.search(rf"\b{_WHO}\b", t)
    return [m.span() for m in _SYMPTOM.finditer(t)
            if not (_LEAF_ILL.fullmatch(m.group(0)) and (not who or _ON_LEAF.match(t[m.end():])))]


_EYE = re.compile(r"\b(?:sap|latex|juice|milk|milky)\b(?:\s+\w+){0,6}?\s+(?:in|into|on|to|touched|got into)\s+(?:\w+\s+){0,2}?(?:eyes?|skin|mouth|lips?|tongue)\b"
                  r"|\b(?:eyes?|skin|lips?|tongue)\b(?:\s+\w+){0,5}?\s+(?:sap|latex)\b")
_SELF = re.compile(r"\b(?:poisoned|poison) (?:myself|ourselves|himself|herself|themselves)\b|\b(?:i|we) (?:am|are|think i am|think we are) poisoned\b")
_COOK = re.compile(r"\b(?:recipe|chutney|curry|salad|soup|garnish|seasoning|cooking|cook|tea|chai|kadha|rasam|biryani|sambar|dal|pickle|smoothie|mouth watering)\b")
_PLANT_WORDS = r"gida|paudha|paudhe|paudhon|chedi|ilai|ilaiya|ela|ele|patta|patte|patti|phool|hoovu|poo|vidhai|kottai|beej|phal|fal"
_MODAL = {"can", "could", "will", "would", "does", "do", "did", "should", "shall", "may", "might", "if", "whether", "wont", "dont", "doesnt",
          "didnt", "never", "not", "cannot", "cant", "let", "stop", "prevent", "avoid", "without", "unless"}
_present_forms = re.compile(rf"\b(?:{_BASE}|{_THIRD})\b")
_plantref_cache = {}


def _plant_phrases(plants):
    """Every name a plant goes by, and the last word of a long name ('lily'), as one pattern: 'ate the peace lily', 'puked after aloe'."""
    key = (id(plants), len(plants))
    if key not in _plantref_cache:
        names = {" ".join(_flat(n).split()) for p in plants for n in [p["name"]] + list(p.get("also", []))}
        names |= {" ".join(_flat(p["name"]).split()[-1:]) for p in plants if len(p["name"].split()) > 1 and len(p["name"].split()[-1]) >= 4
                  and p["name"].lower().split()[-1] not in FAMILY_SKIP}
        names |= set(NOT_STOCKED)
        names |= {n[:-1] + "ie" for n in names if n.endswith("y")}               # lily, lilies
        names = sorted((n for n in names if len(n) >= 3 and n != "plant"), key=len, reverse=True)
        _plantref_cache.clear()
        _plantref_cache[key] = re.compile(r"\b(?:" + "|".join(re.escape(n) + r"(?:s|es)?" for n in names) + r")\b") if names else None
    return _plantref_cache[key]


def _near(t, spans_a, spans_b, words_between=6):
    """True when one span from each list sit within a few words of each other."""
    def between(a, b):
        (a0, a1), (b0, b1) = a, b
        gap = t[a1:b0] if a1 <= b0 else t[b1:a0] if b1 <= a0 else ""
        return len(gap.split())
    return any(between(a, b) <= words_between for a in spans_a for b in spans_b)


def _between(events, plant, blockers):
    """True when a request word ('show me', 'suggest') sits between every event and this plant word: the plant is a sales word, not what was eaten."""
    return all(any(min(e[1], plant[1]) <= x[0] and x[1] <= max(e[0], plant[0]) for x in blockers) for e in events)


_TELLING = {"if", "whether", "can", "could", "will", "would", "does", "do", "did", "should", "shall", "may", "might", "let"}


_UNSURE = {"know", "sure", "unsure", "wonder", "whether", "maybe", "perhaps", "think", "suspect", "guess", "possibly"}


def _guarded(t, start, past=False):
    """True when the words just before are 'can', 'if', 'never' and so on: the customer is asking, not telling. For a past tense
    ('what happens if my dog ate a leaf') an 'if' is still a report of what happened."""
    return bool(((_MODAL - _TELLING) | _UNSURE if past else _MODAL) & set(t[:start].split()[-4:]))


def _events(t):
    """Where the message says somebody ate, chewed or touched something: not 'can my cat eat', which asks."""
    spans = [m.span() for m in _STRONG.finditer(t) if not _guarded(t, m.start(), bool(re.fullmatch(_PAST, m.group(0))))]
    spans += [(m.end() - 1, m.end()) for m in _AMBIG.finditer(t) if not _guarded(t, m.start())
              and not (m.group(0).endswith("touched") and _LIKED.search(t) and not _SYMPTOM.search(t) and not _STILL.search(t))]      # 'my friend touched it and liked it'
    spans += [m.span() for m in _BARE.finditer(t) if not _guarded(t, m.start())]
    return spans


def urgency(question, plants=()):
    """'certain', 'possible' or '': how sure the message is about a pet, a child or a person having eaten or touched a plant."""
    t = _flat(question).replace(" , ", " ")
    household = re.search(rf"\b{_WHO}\b", t)
    plant_re = _plant_phrases(list(plants))
    named = [m.span() for m in plant_re.finditer(t)] if plant_re else []
    named += [m.span() for m in re.finditer(rf"\b(?:{_PARTS}|{_PLANT_WORDS})\b", t)]
    bare_plant = [m.span() for m in re.finditer(r"\bplants?\b", t)]
    events = _events(t)
    symptoms = _symptoms(t)
    if _SELF.search(t) or _EYE.search(t):
        return "certain"
    if household and _SAP.search(t) or household and _SEEDS.search(t):
        return "certain"
    if _COOK.search(t) and not household and not symptoms:
        return ""                                           # 'tulsi tea', 'mouth watering chutney, curry leaf': cooking, not an emergency
    asking = [m.span() for m in re.finditer(r"\b(?:show|suggest|recommend|want|need|looking|find|give|tell|which|any|buy|get|something|anything)\b", t)]
    if events and (_near(t, events, named, 6) or _near(t, events, [s for s in bare_plant if not _between(events, s, asking)], 4)):
        return "certain"
    if household and symptoms and _near(t, symptoms, named, 6):
        return "certain"
    if household and events and symptoms:
        return "certain"
    if household:
        mouthish = [m for m in re.finditer(rf"\b(?:{_PAST}|{_AMBIGUOUS}|(?:{_ING})(?!\s+(?:better|well|less|more|properly|healthy|fine|food|dinner|lunch|breakfast|meals?)\b)|{_PRESENT_ALL}|{_MOUTH})\b", t)
                    if not (_present_forms.fullmatch(m.group(0)) and _guarded(t, m.start()))]
        if mouthish or symptoms:
            return "possible"
    return ""


_PRESENT_ALL = rf"{_BASE}|{_THIRD}"


def urgent_asked(question, plants=()):
    """A pet or a child has chewed, eaten or touched a plant, or is ill after it: that is for a vet or a doctor, never for a shop chat."""
    return urgency(question, plants) == "certain"


# ---- the safety net: the one place every reply passes through, so a word the checks above miss is still harmless ----
URGENT_REPLY = ("If a person or an animal has eaten, chewed or touched part of a plant, or got its sap in their eyes, call a vet or a doctor now, "
                "and take the plant or a photo of it with you. Please do not wait for a reply from this chat.")
POSSIBLE_LINE = "If a person or an animal has eaten or chewed part of a plant, call a vet or a doctor now."
STANDING = "If any person or animal has eaten a plant or got its sap in their eyes, call a doctor or vet now."
_ADVICE = re.compile(r"\b(?:vet|doctor)\b")
_BUYING = re.compile(r"\b(?:want|wants|wanna|need|needs|looking|look for|show|suggest|recommend|do you (?:have|sell|stock)|have you got|price|prices|how much|cost|"
                     r"buy|order|which plant|what plant|something for|cheapest|cheaper|budget|in stock|available|deliver|plants? (?:for|that|with|which)|any plant|"
                     r"low light|bright|direct sun|sunny|shade|balcony|desk|under|below|above|within|safe plant|pet safe|child safe|kid safe)\b")
_chats = {}                                                # session -> what this chat has heard so far


def _mentions_plant(t, plants, out):
    plant_re = _plant_phrases(list(plants))
    return bool(out.get("products")) or bool(plant_re and plant_re.search(t)) or bool(re.search(rf"\b(?:plants?|{_PARTS}|{_PLANT_WORDS})\b", t))


def safety_net(question, out, plants, session="", whole=None):
    """Every reply passes through here, whatever the message said. (1) Every reply ends with one safety line, also when the plant
    is marked safe: 'my baby stopped breathing near the spider plant' is an emergency too. It does not depend on detecting anything.
    (2) Once a chat has raised an emergency, it stays raised: later messages that do not start a buying question get the emergency reply again,
    and those that do start one get the vet line first. (3) 'she has eaten it' after a plant was named counts as that plant."""
    t = _flat(whole if whole is not None else question).replace(" , ", " ")
    level = urgency(whole if whole is not None else question, plants)
    chat = _chats.setdefault(session, {"plant": False, "alarm": False}) if session else {"plant": False, "alarm": False}
    out = dict(out)
    if level != "certain" and out["action"] != "urgent" and chat["plant"] and (_events(t) or _symptoms(t)):
        level = "certain"                                   # 'my cat ate it', 'he is vomiting now': the plant named earlier
    if level == "certain" and out["action"] != "urgent":
        out.update(answer=URGENT_REPLY, action="urgent", products=[], model="none", resting=False, rejected={})
    elif out["action"] != "urgent" and level != "possible" and chat["alarm"]:
        if _BUYING.search(t) and not (_events(t) or _symptoms(t)):
            level = "possible"                              # a new buying question: the vet line first
        else:
            out.update(answer=URGENT_REPLY, action="urgent", products=[], model="none", resting=False, rejected={})
    if out["action"] == "urgent" or level in ("certain", "possible"):
        chat["alarm"] = True
    if level == "possible" and out["action"] != "urgent" and not out["answer"].startswith(POSSIBLE_LINE):
        out["answer"] = POSSIBLE_LINE + " " + out["answer"]
    if out["action"] != "urgent" and not _ADVICE.search(out["answer"].lower()):
        out["answer"] = out["answer"].rstrip() + " " + STANDING
    if _mentions_plant(t, plants, out):
        chat["plant"] = True
    return out


ACCESSORY = (r"\b(pots? for|pots?$|soil|potting mix|potting soil|manure|compost|vermicompost|cocopeat|coir|fertili[sz]ers?|pesticides?|seeds?|"
             r"planters?|plant stands?|pot stands?|garden tools?|spray)\b")
ACCESSORY_ASKED = r"\b(?:do you (?:have|sell|stock)|any|price of|cost of|how much (?:is|are)|want|need|buy)\s+(?:a |an |the |some |any )?(?:[a-z]+ )?(?:pots?|stands?)\b"


def accessory_in(question):
    """True when the customer wants soil, seeds, manure, a pot or a stand: the records cover plants only."""
    t = " ".join(words(question))
    return bool(re.search(ACCESSORY, t) or re.search(ACCESSORY_ASKED, t))


_DANGER = (r"not safe|unsafe|toxic|poisonous|poison|dangerous|harmful|harm|hurt|deadly|bad for|avoid|stay away from|keep away from|"
           r"not buy|not to buy|never buy|dont buy|shouldnt buy|should not buy|not keep|never keep|dont keep|shouldnt keep|should not keep|"
           r"not grow|never grow|dont grow|shouldnt grow|should not grow|never be near|not be near|shouldnt be near|never near")
_NEGATORS = {"not", "non", "no", "never", "wont", "dont", "doesnt", "cannot", "cant", "without", "nothing", "isnt", "arent", "wouldnt", "couldnt", "wo"}
_NEEDS_HOME = ("hurt", "harm", "bad for", "avoid", "stay away from", "keep away from", "not buy", "not to buy", "never buy", "dont buy",
               "shouldnt buy", "should not buy", "not keep", "never keep", "dont keep", "shouldnt keep", "should not keep", "not grow", "never grow",
               "dont grow", "shouldnt grow", "should not grow", "never be near", "not be near", "shouldnt be near", "never near")


def danger_list_asked(question):
    """'which plants are toxic', 'plants to avoid with a cat', 'what should I not buy': the customer wants the plants to AVOID.
    'not toxic' and 'wont harm my cat' ask for the opposite, so they are not heard as this."""
    t = _flat(question).replace(" , ", " ")
    if not re.search(r"\b(?:plants?|which|what|list|show|name|tell)\b", t):
        return False
    for m in re.finditer(rf"\b(?:{_DANGER})\b", t):
        word = m.group(0)
        before = set(t[:m.start()].split()[-5:])
        if word in _NEEDS_HOME and not re.search(rf"\b(?:{_HOUSEHOLD})\b", t):
            continue
        if word.startswith(("not ", "should not")) or not _NEGATORS & before:
            return True
    return False


FAMILY_SKIP = {"plant", "leaf", "tree", "flower", "vera", "yellow", "pink", "orange", "dust", "india", "queen", "glory", "thorns", "cane",
               "petra", "paradise", "fig", "violet"}


def _forms(word):
    """lily: lilys, lilies, lilly, lillies: the ways a buyer writes one word."""
    forms = {word, word + "s"}
    if word.endswith("y"):
        forms |= {word[:-1] + "ies", word[:-1] + "ly", word[:-1] + "lies"}
    return forms


# Words that can stand in front of a family word ('a fern', 'small fern', 'cheap palm', 'any lily') without making it a different plant. Any other
# word in front ('asparagus fern', 'holy basil', 'heavenly bamboo') names a plant the shop may not list: it is never swapped for another one.
ORDINARY = set("""a an the my our your his her their its any some all this that these those one two three four five six no not for of in on at to with
and or but is are was were do does did have has had can could will would should want wants need needs get got buy bought like likes liked love
loves looking look find give show tell sell stock about which what where how many much more most other another each every both either neither
plain just only also very too so than then there here from by into over under near next up down out off low high light sun sunny shade shady
dark dim bright direct indirect indoor indoors outdoor outdoors hanging climbing trailing flowering flowers flower leafy green red pink white
yellow orange purple blue black brown colourful colorful pretty nice good best better cheap cheapest costly big small tiny large tall short little
long new old fresh live real artificial tropical evergreen ornamental decorative beautiful lovely common easy hardy safe pet pets cat cats dog dogs
baby kids kid child children toddler gift office home house garden balcony terrace room bedroom bathroom kitchen hall desk table shelf window
wall free lots lot few best fine okay ok please also kind kinds type types sort sorts variety varieties species
me i we us you it them him her mine ours yours hers theirs myself plant plants
show shows give gives prefer prefers preferred deliver delivery send ship order orders reserve reserved hold keep put add check compare price prices cost costs
rate name called call take takes took bring brought pick choose select suggest recommend advise ask asking asked know see seen saw try trying think grow
grows growing sell sells selling stocks stocked ordering booking book pay paying reply answer help helping go going goes come comes make makes made use using
either maybe perhaps today tomorrow yesterday now soon later again really actually still even ever never always often just kindly sure
about around above below between among beside behind before after during till until since through within across against along towards toward upon via per
who whom whose why when whether am be been being done may might must shall
cheaper expensive dry dried wet rare local indian native fragrant scented medicinal edible healthy strong tough quick fast slow extra additional
less least several same different similar such pot pots pack packet bunch set pair couple pieces piece nos number qty quantity bulk wholesale retail
wedding festival pooja puja diwali variegated indoor plain regular normal usual ordinary simple
ne ko ka ki ke se mein par pe ek aur mera meri mere hai hain kya kaise chahiye chahie batao bataiye dikhao dijiye ye yeh woh wo naan enakku vendum venum
irukku irukka oru ille illai ide beku nanage nanna namma en ennoda ah aa la na ku""".split())
ORDINARY.discard("tree")


def unknown_modifiers(question, plants):
    """The 'something fern' the customer names, where the first word is not an ordinary word and not part of any name the shop has:
    a name with an extra word in front is a different plant, so the shop says it has no record of it."""
    toks = _flat(question).replace(",", " ").split()
    own = {" ".join(words(n)) for p in plants for n in [p["name"]] + list(p.get("also", []))}
    own |= {w for name in own for w in name.split()}
    fams = {}
    for p in plants:
        parts = words(p["name"])
        if len(parts) > 1 and len(parts[-1]) >= 4 and parts[-1] not in FAMILY_SKIP:
            for form in _forms(parts[-1]):
                fams[form] = parts[-1]
    out = []
    for i in range(1, len(toks)):
        if toks[i] in fams and toks[i - 1] not in ORDINARY and not toks[i - 1].isdigit() and not toks[i - 1].endswith(("ing", "ed")):
            phrase = toks[i - 1] + " " + toks[i]
            if phrase not in own and phrase.rstrip("s") not in own and toks[i - 1] not in own and phrase not in out:
                out.append(phrase)
    return out


def _squash(tokens):
    """Plural-tolerant: ('money', 'plants') and ('money', 'plant') are the same name."""
    tokens = list(tokens)
    if tokens:
        w = tokens[-1]
        tokens[-1] = w[:-2] if w.endswith("es") and len(w) > 4 else w[:-1] if w.endswith("s") and len(w) > 3 and not w.endswith("ss") else w
    return tuple(tokens)


def unknown_prefixes(question, plants):
    """'bog rosemary', 'poison coriander', 'false spider plant', 'tree hibiscus': a plant name with an unfamiliar word in front is another
    plant, so the shop has no record of it. It is never answered as the plant it ends with, and never called safe."""
    toks = _flat(question).replace(",", " , ").split()
    names = {}
    for p in plants:
        for n in [p["name"]] + list(p.get("also", [])):
            parts = _flat(n).split()
            if parts:
                names[_squash(parts)] = parts
    longest = max((len(k) for k in names), default=1)
    out, i, last_end = [], 0, 0
    while i < len(toks):
        for size in range(min(longest, len(toks) - i), 0, -1):
            if _squash(toks[i:i + size]) in names:
                prev = toks[i - 1] if i else ""
                if prev and prev != "," and i > last_end and prev not in ORDINARY and not prev.isdigit() and len(prev) > 1 and not prev.endswith(("ing", "ed")):
                    phrase = prev + " " + " ".join(toks[i:i + size])
                    if phrase not in out:
                        out.append(phrase)
                i += size
                last_end = i
                break
        else:
            i += 1
    return out


# A word where an animal or a person would stand ('shih tzu at home', 'our Persian', 'I have a labradoodle'): the shop hears a pet it does not know.
_HOME_NOUNS = set("""flat apartment villa house home budget balcony terrace verandah veranda porch garden patio lawn yard window room bedroom bathroom kitchen
hall office shop store school college car bike plot land farm nursery wall roof floor door gate light sun shade water space spot corner problem issue doubt
question idea plan tree trees pot pots cooler fan ac aircon heater tv phone laptop sofa table desk shelf cupboard stand lot bit little few lots many
some more much good bad big small tiny large tall nice new old first second third big best""".split())


# 'my X' alone says nothing ('my partner', 'my courtyard'): X is heard as an animal only when it does what animals do.
_MY_THINGS = {"wife", "husband", "mother", "father", "mom", "mum", "dad", "sister", "brother", "friend", "friends", "partner", "roommate", "flatmate", "boss",
              "landlord", "neighbour", "neighbor", "aunt", "aunty", "uncle", "cousin", "grandmother", "grandfather", "parents", "family", "colleague", "plant", "plants"}
_LIVING = re.compile(r"\b(?:my|our|ive an?|weve an?|weve (?:two|three|some)) (?:(?:new|old|little|small|big|young|two|three|four) )*([a-z]{3,})s? (?!plants?\b)(?:[a-z]+ )?"
                     r"(?:roam|chew|jump|sleep|play|crawl|graze|bark|nibble|wander|scratch|dig|fly|flie|hop)(?:s|es|ing)?\b")


def unknown_household(question, plants):
    """The unknown word, if the message puts one where a pet or a child would be: nothing is then suggested unless the records mark it safe."""
    t = _flat(question).replace(",", " , ")
    own = {w for p in plants for n in [p["name"]] + list(p.get("also", [])) for w in _flat(n).split()}
    for m in _LIVING.finditer(t):                                    # 'my schnauzer sleeps there', 'my peacock roams the yard'
        if m.group(1) not in _MY_THINGS:
            return "" if re.fullmatch(rf"(?:{_HOUSEHOLD})", m.group(1)) else m.group(1)
    for m in re.finditer(r"\b([a-z]+)(?: ([a-z]+))? (?:is |are )?(?:at|in) (?:the )?(?:home|house|flat|apartment)\b|\b(?:our|we have an?|i have an?|we have|i have|we own an?|i own an?|we keep an?) ([a-z]+)(?: ([a-z]+))?\b", t):
        for w in (m.group(2) or m.group(1), m.group(3) and (m.group(4) or m.group(3))):
            if not w or w in ORDINARY or w in own or w in _HOME_NOUNS or len(w) < 3 or w.isdigit() or w in _BLOCK:
                continue
            if re.fullmatch(rf"(?:{_HOUSEHOLD})", w):
                return ""
            return w
    return ""


def family_in(question, plants, covered=()):
    """'lily' names no plant exactly, but it is the last word of Peace Lily, Water Lily and more: all of them are meant."""
    said = set(_flat(question).replace(",", " ").split()) - set(covered)
    out = []
    for p in plants:
        parts = words(p["name"])
        if len(parts) > 1 and len(parts[-1]) >= 4 and parts[-1] not in FAMILY_SKIP and said & _forms(parts[-1]):
            out.append(p["code"])
    return sorted(out)


def conditions(question):
    """Everything the customer said that a plant must meet."""
    high, low, clash = prices_in(question)
    return {"light": light_in(question), "water": water_in(question), "safe": wants_safe(without_denials(question)),
            "sizes": size_in(question), "budget": high, "floor": low, "price_clash": clash, "kind": kind_in(question),
            "indoor": indoor_in(question)}


NOTES_ONLY = {"unknown_names", "did_you_mean", "warn", "accessory", "child", "pet"}      # what we noticed about the question, not something a plant must meet


def has_conditions(cond):
    return any(value not in (None, "", [], False) for key, value in cond.items() if key not in NOTES_ONLY)


def other_reasons(plant, cond):
    """The last two checks of why_not: the kind of plant, and living indoors."""
    reasons = []
    if plant["price"] <= 0 and (cond.get("floor") is not None or cond.get("budget") is not None):
        reasons.append("price unknown")             # a plant with no price in the records is never "under" or "over" anything
    elif cond.get("floor") is not None and plant["price"] < cond["floor"]:
        reasons.append("below minimum price")
    if cond.get("kind") and cond["kind"] not in plant["kind"].split():
        reasons.append("not that kind")
    if cond.get("indoor") and not {"bright", "low"} & set(plant["light"]):
        reasons.append("not for indoors")
    return reasons


def codes_in(question):
    """Plant codes typed in a question: 'tg 105' gives ['TG-105']."""
    return [clean_code(letters + number) for letters, number in CODE.findall(question)]


def _module(name):
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


def without_names(question, codes, plants):
    """The question with the plants' own names taken out, so a name is never heard as a condition."""
    for p in plants:
        if p["code"] in codes:
            for name in sorted([p["name"]] + p["also"], key=len, reverse=True):
                parts = [re.escape(part) for part in re.findall(r"\w+", name)]
                if parts:
                    question = re.sub(r"\b" + r"\W+".join(parts) + r"s?\b", " ", question, flags=re.IGNORECASE)
    return question


# Plants a customer may ask about that the shop may not stock. A name must never be swapped for a plant that merely looks like it
# ("tulip" is not "tulsi", "lemon verbena" is not "verbena"), and nothing here is ever called safe: many are poisonous to pets.
NOT_STOCKED = ["areca nut palm", "areca nut", "betel nut palm", "betel nut", "lily of the valley", "lemon verbena", "kentia palm", "holly fern", "snake palm", "sago palm", "castor bean", "castor oil plant",
               "autumn crocus", "angel trumpet", "elephant ear", "english ivy", "tulip", "oleander", "daffodil", "hyacinth", "azalea",
               "rhododendron", "sago", "dieffenbachia", "foxglove", "mistletoe", "poinsettia", "cyclamen", "crocus", "amaryllis", "caladium",
               "hydrangea", "wisteria", "larkspur", "delphinium", "narcissus", "brugmansia", "datura", "cycad", "cycas", "yew",
               "nerium", "kaner", "arali"]


def unstocked_split(question, plants):
    """(the not-stocked plants the customer names, the question without them). A plant the shop does list is never in this."""
    have = {_flat(n) for p in plants for n in [p["name"]] + p["also"]}
    found, rest = [], question
    for phrase in sorted(NOT_STOCKED, key=len, reverse=True):
        if any(f" {phrase} " in f" {name} " for name in have):
            continue                                        # the shop lists it (or a plant with that name in it): it is not "unknown"
        forms = {phrase, phrase + "s", phrase + "es"}
        pattern = r"\b(?:" + "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True)) + r")\b"
        if re.search(pattern, rest, re.IGNORECASE):
            found.append(phrase)
            rest = re.sub(pattern, " ", rest, flags=re.IGNORECASE)
    return found, rest


_child_sessions = set()
_pet_sessions = set()
_CHILDISH = _PEOPLE + r"|kuzhandhai\w*|kulanthai\w*|kuzhanthai\w*|kulandhai\w*|kuzhandai\w*|bacch\w+|bachch\w+|bachh\w+|bachcha|bacha\w*|magu|makkalu\w*|makkal\w*|pillalu|paapa"
_PETISH = _ANIMALS + r"|poonai\w*|naai\w*|naayi\w*|billi\w*|kutt[ae]\w*|bekku\w*"


def understand(question, plants, session=""):
    """(the plants named, the conditions stated). Later sprints add spelling help and memory, and this uses them."""
    question = plain(question).replace("'", "").replace("\u2019", "")        # "devil's" is "devils", the way the shop's own names are written
    missing, said = unstocked_split(question, plants)       # a plant we may not stock is never swapped for one that looks like it
    for phrase in unknown_modifiers(said, plants):          # 'holy basil' is not 'basil': a name with an extra word in front is another plant
        missing.append(phrase)
        said = re.sub(r"\b" + r"\s+".join(re.escape(w) for w in phrase.split()) + r"s?\b", " ", said, flags=re.IGNORECASE)
    for phrase in unknown_prefixes(said, plants):          # 'bog rosemary' is not 'rosemary': never answered as the plant it ends with
        if phrase not in missing:
            missing.append(phrase)
            said = re.sub(r"\b" + r"\s+".join(re.escape(w) for w in phrase.split()) + r"(?:s|es)?\b", " ", said, flags=re.IGNORECASE)
    names = codes_in(question)
    corrected = False
    if not names:
        names = names_in(said, plants)
        by_code = {p["code"]: p for p in plants}
        spoken = " " + " ".join(words(said)) + " "
        covered = set()
        for c in names:
            for name in [by_code[c]["name"]] + list(by_code[c].get("also", [])) if c in by_code else []:
                if re.search(r"\b" + r"\s+".join(re.escape(w) for w in words(name)) + r"(?:s|es)?\b", spoken):
                    covered |= set(words(name))
        covered |= {w + "s" for w in covered} | {w + "es" for w in covered}
        names = list(dict.fromkeys(names + family_in(said, plants, covered)))
    typos = _module("typos")
    if typos and not names and not missing:
        names = names_in(typos.fix_typos(question, typos.vocabulary(plants)), plants)
        corrected = bool(names)
    bare = without_names(said, names, plants)                 # "Baby Rubber Plant" says nothing about a baby
    cond = conditions(bare)
    heard = " ".join(words(bare))
    if session and re.search(rf"\b(?:{_CHILDISH})\b", heard):
        _child_sessions.add(session)
    if session and re.search(rf"\b(?:{_PETISH})\b", heard):
        _pet_sessions.add(session)
    memory = _module("memory")
    if memory and session:
        names, cond = memory.follow_up(session, question, names, cond)
    stranger = unknown_household(plain(question), plants)
    if stranger:
        cond["pet"] = True                                  # an animal we do not know: only plants marked safe, but a plant asked for by name is still answered honestly
        cond["safe"] = True
        if session:
            _pet_sessions.add(session)
    if session in _child_sessions or re.search(rf"\b(?:{_CHILDISH})\b", heard):
        cond["child"] = True                               # said in the reply: keep any plant out of a small child's reach
    if session in _pet_sessions or re.search(rf"\b(?:{_PETISH})\b", heard):
        cond["pet"] = True
    if missing:
        cond["unknown_names"] = missing
    if corrected:
        by_code = {p["code"]: p["name"] for p in plants}
        cond["did_you_mean"] = [by_code[c] for c in names if c in by_code][:3]       # a corrected name is a guess: say so
    return names, cond


def excluded(question, plants):
    """Plants the customer does not want: 'something other than money plant'."""
    t = " ".join(words(question))
    out = set()
    for m in re.finditer(r"\b(?:not|except|other than|apart from|instead of|dont want|do not want) (?:a |an |the |any )?", t):
        window = " ".join(t[m.end():].split()[:3])
        if re.search(rf"\b(?:{_HOUSEHOLD})\b", window):
            continue                                        # "no pets except a cat, peace lily": the exception is about the house, not the plants
        out |= set(names_in(window, plants))
    return out


def advise(question, names, cond, plants):
    """What to do, and with which plants: {action, codes, rejected, cond}. Every plant in codes passes why_not.

    answer   one plant fits           ask      several fit, or something more is needed
    instead  the named plant breaks something: here are others that do not
    refuse   nothing fits, or the records have nothing to say
    """
    if cond.get("unknown_names") and not names:
        return {"action": "refuse", "codes": [], "cond": cond, "rejected": {}}
    about_care = cond.get("light") or cond.get("water") or cond.get("sizes") or cond.get("budget") is not None or cond.get("floor") is not None
    if accessory_in(question) and not about_care:
        return {"action": "refuse", "codes": [], "cond": {**cond, "accessory": True}, "rejected": {}}
    if cond.get("price_clash"):
        return {"action": "ask", "codes": [], "cond": cond, "rejected": {}}
    if danger_list_asked(question) and not names and not about_care:
        unsafe = sorted(p["name"] for p in plants if p["safe"] == "no")
        return {"action": "warn", "codes": [], "cond": {**cond, "warn": unsafe}, "rejected": {}}
    unwanted = excluded(question, plants)
    pool = [p for p in plants if p["code"] not in unwanted]
    named = [p for p in pool if p["code"] in names]

    def fits(items):
        return sorted((p for p in items if not why_not(p, cond)), key=lambda p: (p["price"] <= 0, p["price"], p["name"]))   # no price: last, never "cheapest"

    def result(action, chosen, rejected=()):
        return {"action": action, "codes": [p["code"] for p in chosen], "cond": cond,
                "rejected": {p["code"]: why_not(p, cond) for p in rejected}}

    if named:
        fit = fits(named)
        out = [p for p in named if p not in fit]
        if fit:
            # one local name, and not every plant of that name is safe: never answer as if there were only one
            return result("answer" if len(fit) == 1 and not (out and cond.get("safe")) else "ask", fit, out)
        others = fits([p for p in pool if p not in named])
        if not has_conditions(cond):
            others = [p for p in others if set(p["light"]) & set(named[0]["light"])]
        others.sort(key=lambda p: not set(p["kind"].split()) & set(named[0]["kind"].split()))
        return result("instead" if others else "refuse", others[:3], named)

    t = " ".join(words(question))
    if re.match(r"(is|are)\b(?! there)", t) and not (cond["light"] or cond["water"] or cond["sizes"] or cond["budget"] is not None):
        return result("refuse", [])                      # asked about one plant the records do not have
    if not has_conditions(cond):
        general = re.search(r"\b(suggest|recommend|something|advise|advice|which|help|cheap|cheapest)\b", t)
        only_plant = re.fullmatch(r"(i |we )?(want|need|looking for|buy)?( a| some)? ?plants?( please)?", t)
        return result("ask" if only_plant or (general and re.search(r"\b(plants?|something)\b", t)) else "refuse", [])
    if not cond["light"] and not any((cond["water"], cond["safe"], cond["kind"], cond["budget"] is not None, cond["floor"] is not None)):
        return result("ask", [])                         # a balcony or a desk, but how much light does it get?
    fit = fits(pool)
    if not fit:
        return result("refuse", [])
    return result("answer" if len(fit) == 1 else "ask", fit)


def foreign_script(question):
    """True when most of the letters are not English letters (Tamil, Hindi and so on written in their own script)."""
    letters = [c for c in question if c.isalpha()]
    other = [c for c in letters if not (ord(c) < 0x250 or 0x1E00 <= ord(c) <= 0x1EFF)]
    return len(other) >= 3 and len(other) * 2 > len(letters)


def safety_tail(full, kept):
    """The sentences a cut dropped from a long message that mention a pet, a child or a harm: the shop must still hear them."""
    flat_kept = " ".join(kept.lower().split())
    found = []
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", full):
        if sentence.strip() and " ".join(sentence.lower().split()) not in flat_kept and (safety_heard(sentence) or urgency(sentence)):
            found.append(sentence.strip()[:200])
    return " ".join(found)[:400]


def decide(found):
    """What to do when only codes are understood: none, say no; one, answer; more, ask which."""
    if not found:
        return "refuse"
    if len(found) == 1:
        return "answer"
    return "ask"


def find(question, plants, session=""):
    """What to tell the customer: understand the question, then decide what fits."""
    names, cond = understand(question, plants, session)
    found = advise(question, names, cond, plants)
    if "cheapest" in words(question) and found["codes"]:
        found["codes"] = found["codes"][:1]
        if found["action"] == "ask":
            found["action"] = "answer"
    return found

