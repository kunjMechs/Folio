from pathlib import Path
from app.extract import extract
def test_fields():
 for b,rev in enumerate('AB'):
  rows=extract(Path('samples/Fixture-'+rev+'.pdf'),b)
  assert len([r for r in rows if r['kind']=='bom'])==4
  assert any(r['fields'].get('qty')==str(4+b*2) for r in rows)
  assert all(0<=min(r['box'])<=max(r['box'])<=1 for r in rows)
  assert any('Ø12' in str(r) for r in rows)
