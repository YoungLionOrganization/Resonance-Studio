import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_catalogs_have_identical_keys():
    catalogs = [json.loads((ROOT / 'resources' / 'i18n' / f'{code}.json').read_text(encoding='utf-8')) for code in ('en', 'tr', 'az')]
    assert len(catalogs[0]) > 100
    assert all(set(catalog) == set(catalogs[0]) for catalog in catalogs)
    assert all(all(isinstance(value, str) and value for value in catalog.values()) for catalog in catalogs)
