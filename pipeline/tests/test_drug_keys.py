from app.drug_keys import shard_of, slugify


def test_slugify_is_readable_and_unique_for_near_duplicate_names() -> None:
    first = slugify("MICONAZOLE 7 CREAM", "GM")
    second = slugify("MICONAZOLE-7 CREAM", "GM")

    assert first.startswith("miconazole-7-cream-gm-")
    assert first != second
    assert slugify("MICONAZOLE 7 CREAM", "GM") == first


def test_shard_is_the_first_two_characters_of_the_hash() -> None:
    assert shard_of("amoxicillin-500-mg-capsule-ea-0c5d2f1e") == "0c"


def test_every_drug_lands_in_one_of_256_shards() -> None:
    shards = {shard_of(slugify(f"DRUG {n} MG TABLET", "EA")) for n in range(5000)}

    assert len(shards) == 256
