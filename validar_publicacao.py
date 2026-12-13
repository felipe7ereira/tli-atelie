"""Bloqueio de primeira publicação sem dados; não prova autenticidade do provedor."""
import json, sys, math, datetime as dt
from pathlib import Path

def validar(snapshot, catalog):
    if snapshot.get('status') not in ('ok','desatualizado') or snapshot.get('source') != 'Google Trends via SerpApi':
        raise ValueError('sem coleta válida anterior')
    updated = dt.date.fromisoformat(snapshot['updated'])
    if dt.date.fromisoformat(snapshot['end']) != updated-dt.timedelta(days=2) or dt.date.fromisoformat(snapshot['start']) != updated-dt.timedelta(days=31):
        raise ValueError('janela inválida')
    for group in ('infantil','adulto'):
        rows = snapshot['groups'][group]
        ids = {x['id'] for x in catalog if x['group']==group}
        if not 1 <= len(rows) <= 10: raise ValueError('grupo sem posições válidas')
        seen=set(); prev=float('inf')
        for row in rows:
            i,v=row['id'],row['score']
            if i not in ids or i in seen or type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=prev: raise ValueError('ranking inválido')
            seen.add(i);prev=v
    return True

if __name__=='__main__':
    root=Path(__file__).resolve().parent
    try:
        validar(json.loads((root/'dados.json').read_text()),json.loads((root/'catalogo.json').read_text()))
    except (ValueError,KeyError,TypeError) as exc:
        print('Publicação bloqueada:',str(exc),file=sys.stderr);sys.exit(1)
    print('Snapshot estruturalmente válido; confirmar origem e data no primeiro uso.')
