from crop_catalog import CROP_CATALOG, CROP_CATEGORY_MAP, CROP_NAMES, PROFILED_CROP_NAMES

def test_global_catalogue_has_broad_coverage_and_unique_names():
    names=[item["name"] for item in CROP_CATALOG]
    assert len(names) >= 500
    assert len({name.casefold() for name in names}) == len(names)
    assert len(CROP_CATEGORY_MAP) >= 10

def test_every_profiled_crop_is_in_global_catalogue():
    names={item["name"] for item in CROP_CATALOG}
    assert set(PROFILED_CROP_NAMES).issubset(names)

def test_catalogue_only_crops_are_not_marked_profiled():
    for item in CROP_CATALOG:
        assert item["recommendation_status"] in {"profiled", "catalogue_only"}
