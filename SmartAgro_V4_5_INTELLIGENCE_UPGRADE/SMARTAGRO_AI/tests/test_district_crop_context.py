from pathlib import Path
from tempfile import TemporaryDirectory
from district_crop_context import district_crop_context, crop_district_locations


def test_district_history_and_seasonal_yield_are_not_farm_predictions():
    with TemporaryDirectory() as td:
        path = Path(td) / 'karnataka_apy.csv'
        path.write_text(
            'fiscal_year,state,district_as_per_source,district_as_per_lgd,crop,season,area,production,crop_yield,unit,note\n'
            '2020-21,Karnataka,Mandya,Mandya,Rice,Kharif,100,400,4000,area in Hectares; production in Tonnes; crop_yield in kg per Hectare,\n'
            '2021-22,Karnataka,Mandya,Mandya,Rice,Kharif,110,462,4200,area in Hectares; production in Tonnes; crop_yield in kg per Hectare,\n'
            '2022-23,Karnataka,Mandya,Mandya,Rice,Kharif,120,456,3800,area in Hectares; production in Tonnes; crop_yield in kg per Hectare,\n'
            '2022-23,Karnataka,Mandya,Mandya,Maize,Kharif,80,240,3000,area in Hectares; production in Tonnes; crop_yield in kg per Hectare,\n',
            encoding='utf-8'
        )
        result = district_crop_context(path, 'Village, Mandya, Karnataka', 'Kharif', ['Rice', 'Maize', 'Wheat'])
        assert result['available']
        assert result['district'] == 'Mandya'
        assert result['history_crops'] == ['Maize', 'Rice']
        assert result['benchmarks']['Rice']['median'] == 4000
        assert result['benchmarks']['Rice']['unit'] == 'kg/ha'
        assert 'Wheat' not in result['benchmarks']
        no_season = district_crop_context(path, 'Mandya', '', ['Rice'])
        assert no_season['available'] and not no_season['benchmarks']


def test_crop_locations_are_derived_from_recent_exact_crop_records():
    import csv
    with TemporaryDirectory() as td:
        path = Path(td) / "apy.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["crop", "district", "season", "year", "yield", "unit"])
            writer.writeheader()
            writer.writerows([
                {"crop":"Ragi","district":"Mandya","season":"Kharif","year":"2022-23","yield":"1200","unit":"kg/ha"},
                {"crop":"Ragi","district":"Mandya","season":"Kharif","year":"2023-24","yield":"1400","unit":"kg/ha"},
                {"crop":"Ragi","district":"Mysuru","season":"Kharif","year":"2023-24","yield":"1000","unit":"kg/ha"},
                {"crop":"Rice","district":"Mandya","season":"Kharif","year":"2023-24","yield":"3000","unit":"kg/ha"},
                {"crop":"Ragi","district":"State Total","season":"Kharif","year":"2023-24","yield":"9999","unit":"kg/ha"},
            ])
        result = crop_district_locations(path, "Ragi", "Kharif")
        assert result["available"]
        assert result["locations"][0]["district"] == "Mandya"
        assert result["locations"][0]["median_yield"] == 1300.0
        assert all(x["district"] != "State Total" for x in result["locations"])


def test_crop_locations_missing_file_does_not_fabricate():
    result = crop_district_locations(Path("/definitely/missing/apy.csv"), "Ragi")
    assert not result["available"]
    assert result["locations"] == []
