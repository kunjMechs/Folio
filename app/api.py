from . import store,drawing
from pathlib import Path
from fastapi import FastAPI,UploadFile,HTTPException,Response
from fastapi.staticfiles import StaticFiles
import hashlib,json,uuid,shutil
app=FastAPI(title='Folio • Drawing review')
def require(v,msg='Not found',status=404):
 if not v:raise HTTPException(status,msg)
 return v
def ingest(project,inputs):
 folder=store.ROOT/uuid.uuid4().hex;folder.mkdir()
 try:
  total=0;pages=[]
  for n,(name,f) in enumerate(inputs):
   suffix=Path(name).suffix.lower()
   require(suffix in ['.pdf','.png','.jpeg','.jpg'],'Use PDF, PNG or JPEG',422)
   path=folder/(str(n)+suffix)
   digest=hashlib.sha256()
   with path.open('wb') as out:
    while chunk:=f.read(1024**2):
     total+=len(chunk);require(total<=100000000,'Package exceeds 100 MB',413);digest.update(chunk);out.write(chunk)
   for idx,(w,h) in enumerate(drawing.inspect(path)):
    require(.08<w/h<12 and len(pages)<50,'Check aspect ratio and 50-sheet limit',422)
    pages.append((str(path),idx,w,h,digest.hexdigest()))
  require(pages,'Empty upload',422)
  with store.db() as d:
   i=d.execute('insert into revisions(project,name) values(?,?)',(project,Path(inputs[0][0]).name)).lastrowid
   for page in pages:
    s=d.execute('insert into sheets(revision,path,page,w,h,digest) values(?,?,?,?,?,?)',(i,*page)).lastrowid
    d.execute('insert into jobs(sheet) values(?)',(s,))
  return {'revision_id':i,'run_id':i}
 except Exception as e:
  shutil.rmtree(folder,ignore_errors=True)
  if isinstance(e,HTTPException):raise
  raise HTTPException(422,'Cannot read drawing. Check file integrity, type and encryption.') from e
@app.post('/api/projects/{project}/revisions',status_code=202)
def upload(project:str,files:list[UploadFile]):return ingest(project,[(x.filename,x.file) for x in files])
@app.get('/api/projects')
def projects():
 with store.db() as d:return [r[0] for r in d.execute('select project from revisions group by project order by max(id) desc')]
@app.post('/api/demo/{project}')
def demo(project:str):
 for name in ('Fixture-A.pdf','Fixture-B.pdf'):
  with open('samples/'+name,'rb') as f:ingest(project,[(name,f)])
 return project
@app.get('/api/projects/{project}')
def project_data(project:str):
 with store.db() as d:
  rev=[dict(r) for r in d.execute('select * from revisions where project=? order by id',(project,))]
  rows=d.execute('select s.id,s.revision,s.page,s.w,s.h,s.digest,j.state,j.error,j.attempt from sheets s join jobs j on s.id=j.sheet join revisions r on s.revision=r.id where r.project=? order by s.id',(project,))
  sheets=[dict(r)|{'records':store.records(d,r['id'])} for r in rows]
  logs=[dict(r) for r in d.execute('select h.* from history h join records f on f.id=h.record join sheets s on s.id=f.sheet join revisions r on r.id=s.revision where r.project=? order by h.id desc',(project,))]
 return dict(revisions=rev,sheets=sheets,history=logs)
@app.post('/api/retry/{s}')
def retry(s:int):
 with store.db() as d:require(d.execute("update jobs set state='queued',attempt=0,error=NULL where sheet=? and state='failed'",(s,)).rowcount)
def sheet(s):
 with store.db() as d:return require(d.execute('select * from sheets where id=?',(s,)).fetchone())
@app.get('/api/image/{s}')
def image(s:int,width:int=1600):
 r=sheet(s);return Response(drawing.png(drawing.render(r['path'],r['page'],min(5000,max(100,width)))),media_type='image/png')

from . import compare
from pydantic import BaseModel,Field
class Edit(BaseModel):
 version:int
 fields:dict[str,str]
 reviewer:str=Field(min_length=1,max_length=100)
 reason:str=Field(min_length=1,max_length=500)
@app.patch('/api/records/{i}')
def edit(i:int,e:Edit):
 with store.db() as d:
  d.execute('begin immediate')
  row=require(d.execute('select * from records where id=?',(i,)).fetchone())
  require(e.version==row['version'],'Record changed. Reload before editing.',409)
  require(e.fields.keys()==json.loads(row['fields']).keys() and all(len(v)<=1000 for v in e.fields.values()),'Invalid fields',422)
  new=json.dumps(e.fields)
  d.execute('update records set fields=?,version=version+1,flag=0 where id=?',(new,i))
  if row['kind']=='bom':store.part(d,i,e.fields)
  d.execute('insert into history(record,old,new,reviewer,reason) values(?,?,?,?,?)',(i,row['fields'],new,e.reviewer,e.reason))
 return {'version':e.version+1}
@app.get('/api/compare/{a}/{b}')
def diff(a:int,b:int):
 x,y=sheet(a),sheet(b)
 with store.db() as d:
  left,right=[store.records(d,i) for i in (a,b)]
  require(d.execute("select count(*) from jobs where sheet in (?,?) and state='done'",(a,b)).fetchone()[0]==2,'Sheets not ready',409)
 key=f"diff2:{x['digest']}:{x['page']}:{y['digest']}:{y['page']}"
 return store.cached(key,lambda:compare.visual(x,y,[r['box'] for r in left+right if r['method']=='OCR']))|dict(changes=compare.semantic(left,right))
@app.get('/api/tiles/{s}/{z}/{x}/{y}')
def tile(s:int,z:int,x:int,y:int):
 r=sheet(s);require(0<=z<=6)
 n=2**z
 require(0<=x<n and 0<=y<n)
 width=int(768*n*min(1,r['w']/r['h']))
 box=(x/n,y/n,(x+1)/n,(y+1)/n)
 return Response(drawing.png(drawing.render(r['path'],r['page'],width,box)),media_type='image/png',headers={'Cache-Control':'private,max-age=3600'})
if Path('web/dist').exists():app.mount('/',StaticFiles(directory='web/dist',html=True))
