"""TLI: atualizador diário de interesse de busca. Sem chave, não publica ranking fictício."""
import argparse, json, os, sys, statistics, datetime as dt, urllib.request, urllib.parse, math, re, unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ZONE=dt.timezone(dt.timedelta(hours=-3)); GROUPS=('infantil','adulto')
DAILY_LIMIT=6
# Apenas mensagens próprias e conhecidas; nunca registrar resposta bruta ou chave.
SAFE_ERRORS={
 'resposta excede limite','conta: resposta excede limite',
 'plano gratuito ou saldo insuficiente/não confirmado',
 'provedor sem resposta válida','data duplicada','valor inválido',
 'série incompleta','menos de 20 dias comparáveis','referência comum insuficiente',
 'períodos diferentes','período desatualizado ou fora da janela',
 'limite diário atingido','data mudou durante a rodada','categoria sem dados positivos',
}
class BatchError(ValueError):
 def __init__(self,group,batch,cause):
  self.group=group;self.batch=batch;self.cause=cause
  super().__init__('lote inválido')
def safe_error(exc):
 if isinstance(exc,BatchError):
  return f'{exc.group} lote {exc.batch}: {safe_error(exc.cause)}'
 if type(exc) is ValueError and str(exc) in SAFE_ERRORS: return str(exc)
 return type(exc).__name__
# Referência que passou nos três lotes infantis da primeira coleta real.
# A adequação à categoria adulto ainda exige validação no provedor.
ANCHORS={'infantil':'boneca de pano','adulto':'boneca de pano'}
def now(): return dt.datetime.now(ZONE)
def read(p): return json.loads(p.read_text(encoding='utf8'))
def atomic(p,text):
 tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(text,encoding='utf8');tmp.replace(p)
def query(terms,start,end,key):
 args=dict(engine='google_trends',data_type='TIMESERIES',geo='BR',hl='pt',tz='180',date=f'{start} {end}',q=','.join(terms),api_key=key)
 req=urllib.request.Request('https://serpapi.com/search.json?'+urllib.parse.urlencode(args),headers={'Accept':'application/json'})
 with urllib.request.urlopen(req,timeout=40) as r:
  raw=r.read(4_000_001)
 if len(raw)>4_000_000: raise ValueError('resposta excede limite')
 return json.loads(raw)
def account(key):
 # Endpoint gratuito; nunca persistir a resposta (contém dados privados e chave).
 req=urllib.request.Request('https://serpapi.com/account.json?'+urllib.parse.urlencode({'api_key':key}),headers={'Accept':'application/json'})
 with urllib.request.urlopen(req,timeout=25) as r:
  raw=r.read(100_001)
  if len(raw)>100_000: raise ValueError('conta: resposta excede limite')
 return json.loads(raw)
def check_account(info):
 price=info.get('plan_monthly_price'); limit=info.get('searches_per_month'); left=info.get('plan_searches_left')
 if info.get('account_status')!='Active' or type(price) not in (int,float) or price!=0 or type(limit)!=int or not DAILY_LIMIT<=limit<=250 or type(left)!=int or not DAILY_LIMIT<=left<=limit:
  raise ValueError('plano gratuito ou saldo insuficiente/não confirmado')
 return True

def save(root,snap):
 atomic(root/'dados.json',json.dumps(snap,ensure_ascii=False,indent=2)+'\n')
def reserve(root=ROOT,today=None,token=None):
 today=today or now().date(); day=str(today)
 if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',token): raise ValueError('identificador de rodada inválido')
 snap=read(root/'dados.json'); last=snap.get('attempt')
 if last and last>=day: return False
 snap.update(attempt=day,quota={'date':day,'reserved':DAILY_LIMIT,'attempted':0,'started':False,'token':token},status='desatualizado' if snap.get('updated') else 'sem_dados')
 save(root,snap)
 return True

def term_key(term):
 return ' '.join(unicodedata.normalize('NFC',term).casefold().split())
def scores(payload,terms):
 if payload.get('error') or payload.get('search_metadata',{}).get('status')!='Success': raise ValueError('provedor sem resposta válida')
 series=payload['interest_over_time']['timeline_data']; days={}; totals={t:[] for t in terms}
 keys={term_key(t):t for t in terms}
 if len(keys)!=len(terms): raise ValueError('valor inválido')
 for point in series:
  if point.get('is_partial') or point.get('isPartial'): continue
  stamp=str(point['timestamp'])
  if stamp in days: raise ValueError('data duplicada')
  row={}
  for item in point['values']:
   t=keys.get(term_key(item['query'])); v=item['extracted_value']
   if 'query_index' in item and (type(item['query_index']) is not int or not 0<=item['query_index']<len(terms) or terms[item['query_index']]!=t): raise ValueError('valor inválido')
   if t not in totals or t in row or type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100: raise ValueError('valor inválido')
   row[t]=v
  if set(row)!=set(terms): raise ValueError('série incompleta')
  days[stamp]=row
 if len(days)<20: raise ValueError('menos de 20 dias comparáveis')
 for row in days.values():
  for t in terms: totals[t].append(row[t])
 a=statistics.mean(totals[terms[0]])
 if a<3: raise ValueError('referência comum insuficiente')
 return {t:statistics.mean(totals[t])/a for t in terms[1:]},set(days)
def rank(catalog,fetch,start,end):
 out={}
 for group in GROUPS:
  items=[x for x in catalog if x['group']==group]; ratios={}; dates=None
  for i in range(0,len(items),4):
   chunk=items[i:i+4]; terms=[ANCHORS[group]]+[x['term'] for x in chunk]
   try:
    val,days=scores(fetch(terms,start,end),terms)
    if dates is not None and dates!=days: raise ValueError('períodos diferentes')
    observed=[dt.datetime.fromtimestamp(int(x),dt.timezone.utc).date() for x in days]
    if min(observed)<start or max(observed)>end or max(observed)<end-dt.timedelta(days=2): raise ValueError('período desatualizado ou fora da janela')
    dates=days; ratios.update({x['id']:val[x['term']] for x in chunk})
   except Exception as exc:
    raise BatchError(group,i//4+1,exc) from None
  best=sorted(((k,v) for k,v in ratios.items() if v>0),key=lambda p:(-p[1],p[0]))[:10]
  out[group]=[dict(id=k,score=round(v,6)) for k,v in best]
 return out
def render(catalog,snapshot,dest):
 data=json.dumps({'catalog':catalog,'snapshot':snapshot},ensure_ascii=False).replace('<','\\u003c')
 atomic(dest,(ROOT/'template.html').read_text(encoding='utf8').replace('/*DADOS*/',data))
def run(root=ROOT,fetch=None,today=None,token=None,account_fetch=None):
 today=today or now().date(); day=str(today); catalog=read(root/'catalogo.json'); snap=read(root/'dados.json')
 key=os.environ.get('SERPAPI_KEY','')
 # A produção exige reserva persistida ANTES de liberar a rede.
 if fetch is not None and token is None:
  token='teste-local'
  if not reserve(root,today,token): return 'já consultado hoje'
  snap=read(root/'dados.json')
 if fetch is None and not key:
  snap['status']='desatualizado' if snap.get('updated') else 'sem_dados'
  save(root,snap);render(catalog,snap,root/'site'/'index.html');return snap['status']
 quota=snap.get('quota',{})
 if not token or snap.get('attempt')!=day or quota.get('date')!=day or quota.get('token')!=token or quota.get('started') is not False or quota.get('reserved')!=DAILY_LIMIT or quota.get('attempted')!=0:
  return 'sem reserva nova; nenhuma consulta realizada'
 # Consumir autorização antes de qualquer chamada de rede; não repetir erros.
 quota['started']=True;save(root,snap)
 try:
  if fetch is None or account_fetch is not None:
   check_account((account_fetch or account)(key))
  def limited(terms,start,end):
   if quota['attempted']>=DAILY_LIMIT: raise ValueError('limite diário atingido')
   if fetch is None and str(now().date())!=day: raise ValueError('data mudou durante a rodada')
   quota['attempted']+=1;save(root,snap)
   return (fetch or (lambda t,s,e:query(t,s,e,key)))(terms,start,end)
  start=today-dt.timedelta(days=31);end=today-dt.timedelta(days=2)
  result=rank(catalog,limited,start,end)
  if not all(result.get(g) for g in GROUPS): raise ValueError('categoria sem dados positivos')
  snap.update(updated=day,start=str(start),end=str(end),groups=result,status='ok',source='Google Trends via SerpApi')
  snap.pop('failure',None)
 except Exception as exc:
  snap['status']='sem_dados' if not snap.get('updated') else 'desatualizado'
  snap['failure']={'date':day,'reason':safe_error(exc),'attempted':quota['attempted']}
  print('Atualização indisponível:',safe_error(exc),file=sys.stderr)
 save(root,snap);render(catalog,snap,root/'site'/'index.html');return snap['status']
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--gerar',action='store_true');p.add_argument('--reservar');p.add_argument('--reserva');a=p.parse_args()
 if a.gerar: render(read(ROOT/'catalogo.json'),read(ROOT/'dados.json'),ROOT/'site'/'index.html')
 elif a.reservar:
  if not os.environ.get('SERPAPI_KEY',''): print('Sem chave; nenhuma reserva ou consulta');sys.exit(3)
  if not reserve(token=a.reservar): print('Cota diária já reservada; nenhuma nova consulta');sys.exit(3)
  print('Seis consultas reservadas. Persistir dados.json antes da coleta.')
 else: print(run(token=a.reserva))
