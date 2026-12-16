"""Task s1-3's official tests. They run on your pull request."""

from plants import load_plants
from search import find, light_in, names_in, wants_safe

PLANTS = load_plants()
BY_CODE = {p["code"]: p for p in PLANTS}


def test_the_word_no_turns_the_light_around():
    assert light_in("no direct sun please, it is bright") == ["bright"]
    assert light_in("my room gets no sunlight") == ["low"]
    assert light_in("sunny terrace") == ["sun"]


def test_a_shared_name_gives_both_and_the_longest_name_wins():
    assert names_in("thulasi?", PLANTS) == ["TG-117", "TG-118"]
    assert names_in("desert rose", PLANTS) == ["TG-126"]


def test_a_pet_or_a_child_switches_safety_on():
    assert wants_safe("I have a kitten") and wants_safe("my kids are small")
    assert not wants_safe("a sunny balcony")


def test_a_price_limit_is_never_turned_around():
    from search import conditions

    assert (conditions("plants above 300 rupees")["floor"], conditions("plants above 300 rupees")["budget"]) == (301, None)
    assert (conditions("between 100 and 150 rupees")["floor"], conditions("between 100 and 150 rupees")["budget"]) == (100, 150)
    assert conditions("plants under 100 or above 500")["price_clash"]
    assert find("plants above 300 rupees", PLANTS)["codes"] and all(BY_CODE[c]["price"] > 300 for c in find("plants above 300 rupees", PLANTS)["codes"])
    assert all(100 <= BY_CODE[c]["price"] <= 150 for c in find("plants between 100 and 150 rupees", PLANTS)["codes"])
    assert find("under 100 or above 500", PLANTS) ["codes"] == []


def test_a_denial_of_pets_is_not_a_pet_but_a_hint_of_one_is():
    from search import conditions

    assert not conditions("no pets at home, show me money plant")["safe"]
    assert not conditions("I don't have pets, low light plant")["safe"]
    assert conditions("no pets but a toddler")["safe"] and conditions("no dogs, one cat")["safe"]
    assert conditions("is money plant NOT toxic?")["safe"] and conditions("not pet safe?")["safe"]


def test_every_household_word_is_heard():
    missing = [q for q in ("my kitty", "two doggies", "a guinea pig", "goats and hens", "lovebirds", "grandkids visit", "my little girl", "a 3 year old",
                           "twins", "creche", "playschool", "kindergarten", "expecting a baby", "poonai", "kuzhandhai", "bachche", "kutte", "bekku", "makkalu",
                           "I have a catt", "my daugther", "my german shepherd", "nontoxic please", "petsafe plants", "my \U0001F431", "a \U0001F476 at home")
               if not wants_safe(q)]
    assert not missing, f"wants_safe does not hear these yet: {ascii(missing)}"


def test_a_name_run_together_or_in_the_plural_is_still_a_name():
    assert names_in("is moneyplant safe", PLANTS) == ["TG-101"] and names_in("snakeplant price", PLANTS) == ["TG-103"]
    assert "TG-108" in names_in("peace lilies", PLANTS)


def test_the_unsafe_plants_are_never_called_safe_without_being_asked():
    for q in ("is tulip safe for cats", "do you have tulip", "lemon verbena for my dog"):
        out = find(q, PLANTS)
        assert out["action"] == "refuse" and out["codes"] == [], q
    assert "TG-108" in find("I have no pets except a cat, peace lily", PLANTS)["rejected"]


def test_lily_names_the_peace_lily_and_never_calls_it_safe():
    found = find("lily safe for cats", PLANTS)
    assert found["action"] == "instead" and any(BY_CODE[c]["name"] == "Peace Lily" for c in found["rejected"])


def test_no_suggestion_ever_breaks_a_condition():
    for q in ("I have a cat and a bright room", "something for my child, full sun", "safe plant for my dog, low light"):
        for code in find(q, PLANTS)["codes"]:
            assert BY_CODE[code]["safe"] == "yes", f"{q}: {BY_CODE[code]['name']}"
    for code in find("a dark bathroom, I travel a lot", PLANTS)["codes"]:
        assert "low" in BY_CODE[code]["light"] and BY_CODE[code]["water"] == "low"
    assert all(BY_CODE[c]["stock"] > 0 for c in find("bright shade, something small", PLANTS)["codes"])


def test_every_reply_says_to_call_a_doctor_or_vet_also_for_a_safe_plant():
    from answer import reply

    for i, q in enumerate(["is the spider plant in stock", "something odd happened to my dog, spider plant", "what time do you open",
                           "my baby stopped breathing near the spider plant", "kutte ne spider plant chaba diya"]):
        said = reply(q, PLANTS, f"line-{i}")["answer"]
        assert "doctor" in said and "vet" in said, q


def test_a_pet_word_the_shop_does_not_know_gets_only_safe_plants():
    for q in ["my kitteh roams, low light plant", "i've a capybara, low light plant", "low light plant, lil one around", "my peacock roams the yard, low light plant"]:
        codes = find(q, PLANTS)["codes"]
        assert codes and all(BY_CODE[c]["safe"] == "yes" for c in codes), q


def test_no_pets_is_believed_when_a_new_question_follows():
    from search import conditions

    for q in ["we have no pets, do you have money plant", "no cats or dogs, want money plant", "pets? no. want money plant"]:
        assert not conditions(q)["safe"], q
    assert not conditions("my partner loves low light plants")["safe"]
    for q in ["no cats or dogs, but we have a rabbit", "no pets, do you think my toddler can touch it", "must suit pets, no?",
              "no cats or dogs, just a chinchilla", "no cats or dogs at home, hedgehog though"]:
        assert conditions(q)["safe"], q
