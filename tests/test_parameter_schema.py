import json
from pathlib import Path
from backends.ace_step.config import DEFAULTS

ROOT = Path(__file__).resolve().parents[1]

def test_parameter_schema_matches_worker_contract():
    schema = json.loads((ROOT / 'resources/parameters.json').read_text(encoding='utf-8'))
    assert len({p['key'] for p in schema}) == len(schema)
    assert {p['key']: p['default'] for p in schema} == {k:v for k,v in DEFAULTS.items() if k not in ('sample_mode','sample_query')}
    assert {p['group'] for p in schema} == {'track','dit','lm','source'}
    for code in ('en','tr','az'):
        catalog = json.loads((ROOT/'resources/i18n'/f'{code}.json').read_text(encoding='utf-8'))
        assert all(p['label'] in catalog for p in schema)
        for p in schema:
            for opt in p.get('options', []):
                if isinstance(opt, list) and '/' not in opt[0]:
                    assert opt[0] in catalog
