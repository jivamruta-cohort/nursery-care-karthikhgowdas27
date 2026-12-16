"""Task s1-2's official tests. They run on your pull request."""

from plants import clean_light, clean_pets, clean_water, load_plants


def test_no_direct_sun_is_not_sun():
    assert clean_light("bright indirect, no direct sun") == ["bright"]
    assert clean_light("full sun or bright shade") == ["sun", "bright"]
    assert clean_light("looks nice") == []


def test_water_has_three_levels():
    assert [clean_water(t) for t in ("daily", "alternate days", "once a week", "?")] == ["high", "medium", "low", ""]


def test_safe_is_said_only_when_the_note_says_safe():
    assert clean_pets("Pet safe") == "yes"
    for note in ("not pet safe", "toxic to cats and dogs", "spines, not safe"):
        assert clean_pets(note) == "no", note
    for note in ("safe?", "safe for dogs?", "not sure", "", "ask Meena"):
        assert clean_pets(note) == "unknown", note


def test_the_list_has_38_plants_each_once():
    codes = [p["code"] for p in load_plants()]
    assert len(codes) == 38 and len(set(codes)) == 38 and all(codes)


def test_every_plant_has_light_water_and_size():
    assert all(p["light"] and p["water"] and p["size"] for p in load_plants())
