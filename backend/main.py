from __future__ import annotations
import csv, hashlib, hmac, io, json, os, secrets, shutil, sqlite3, threading, time, zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import cv2, numpy as np, yaml
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request, Response, Depends
from fastapi.responses import StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import URLSafeTimedSerializer, BadSignature
from .database import connect, init_db

ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
CFG=yaml.safe_load((ROOT/'config.yaml').read_text())
DATA=(ROOT/CFG['data_dir']).resolve(); (DATA/'photos').mkdir(parents=True,exist_ok=True); (DATA/'embeddings').mkdir(parents=True,exist_ok=True)
SECRET=os.environ.get('APP_SECRET') or secrets.token_hex(32)
PASSWORD=os.environ.get('ADMIN_PASSWORD',CFG['security']['admin_password'])
serializer=URLSafeTimedSerializer(SECRET)
app=FastAPI(title='Local Attendance', docs_url=None, redoc_url=None)
if (ROOT/'frontend/dist/assets').is_dir(): app.mount('/assets', StaticFiles(directory=ROOT/'frontend/dist/assets'), name='assets')
init_db()

@app.middleware('http')
async def local_only(request: Request, call_next):
    host=request.client.host if request.client else ''
    if host not in ('127.0.0.1','::1','localhost','testclient'): return Response('Local access only',status_code=403)
    return await call_next(request)

def auth(request: Request):
    token=request.cookies.get('session','')
    try:
        if serializer.loads(token,max_age=43200)!='admin': raise ValueError
    except Exception: raise HTTPException(401,'Please sign in')

def rowdict(row): return dict(row) if row else None

def vectors():
    with connect() as db: rows=db.execute('SELECT student_id,vector FROM embeddings').fetchall()
    return [(r['student_id'],np.frombuffer(r['vector'],dtype=np.float32)) for r in rows]

MATCH_INDEX=None
MATCH_LOCK=threading.RLock()
def rebuild_match_index():
    global MATCH_INDEX
    from uniface import FAISS
    index=FAISS(embedding_size=512,db_path=str(DATA/'embeddings'/'runtime-index'))
    for sid,vec in vectors(): index.add(vec,{'student_id':sid})
    index.save()
    with MATCH_LOCK: MATCH_INDEX=index
def match(embedding):
    global MATCH_INDEX
    with MATCH_LOCK:
        if MATCH_INDEX is None: rebuild_match_index()
        metadata,score=MATCH_INDEX.search(embedding,threshold=float(CFG['vision']['threshold']))
    return (metadata['student_id'] if metadata else None,score)

@app.get('/api/status')
def status():
    import onnxruntime as ort
    with connect() as db:
        students=db.execute('SELECT count(*) FROM students').fetchone()[0]
        session=db.execute("SELECT * FROM sessions WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()
        confirmed=db.execute("SELECT count(*) FROM attendance WHERE status='confirmed' AND date(timestamp)=date('now','localtime')").fetchone()[0]
        pending=db.execute("SELECT count(*) FROM attendance WHERE status='pending'").fetchone()[0]
        unknown=db.execute('SELECT count(*) FROM review_events WHERE label=\'UNKNOWN\' AND session_id=?',(session['id'] if session else -1,)).fetchone()[0]
    return {'students':students,'session':rowdict(session),'confirmed_today':confirmed,'pending':pending,'unknown':unknown,'providers':ort.get_available_providers(),'gpu_available':'CUDAExecutionProvider' in ort.get_available_providers(),'camera':camera_state['status']}

@app.post('/api/login')
def login(payload:dict, response:Response):
    pw=str(payload.get('password',''))
    if not hmac.compare_digest(pw,PASSWORD): raise HTTPException(401,'Invalid password')
    response.set_cookie('session',serializer.dumps('admin'),httponly=True,samesite='strict',secure=False,max_age=43200)
    return {'ok':True}
@app.post('/api/logout',dependencies=[Depends(auth)])
def logout(response:Response): response.delete_cookie('session'); return {'ok':True}
@app.get('/api/me')
def me(request:Request):
    auth(request); return {'authenticated':True}

@app.get('/api/classes',dependencies=[Depends(auth)])
def classes():
    with connect() as db: return [dict(r) for r in db.execute('SELECT c.*,count(s.id) students FROM classes c LEFT JOIN students s ON s.class_id=c.id GROUP BY c.id ORDER BY c.name')]
@app.post('/api/classes',dependencies=[Depends(auth)])
def add_class(payload:dict):
    name=str(payload.get('name','')).strip()
    if not name: raise HTTPException(400,'Class name required')
    try:
        with connect() as db: cur=db.execute('INSERT INTO classes(name) VALUES(?)',(name,)); return {'id':cur.lastrowid,'name':name}
    except Exception: raise HTTPException(409,'Class already exists')
@app.put('/api/classes/{cid}',dependencies=[Depends(auth)])
def rename_class(cid:int,payload:dict):
    name=str(payload.get('name','')).strip()
    if not name: raise HTTPException(400,'Class name required')
    try:
        with connect() as db:
            cur=db.execute('UPDATE classes SET name=? WHERE id=?',(name,cid))
            if not cur.rowcount: raise HTTPException(404,'Class not found')
    except sqlite3.IntegrityError: raise HTTPException(409,'Class already exists')
    return {'id':cid,'name':name}

@app.delete('/api/classes/{cid}',dependencies=[Depends(auth)])
def del_class(cid:int):
    with connect() as db:
        if db.execute('SELECT 1 FROM students WHERE class_id=?',(cid,)).fetchone(): raise HTTPException(409,'Class still has students')
        db.execute('DELETE FROM classes WHERE id=?',(cid,))
    return {'ok':True}

@app.get('/api/students',dependencies=[Depends(auth)])
def students(search:str=''):
    with connect() as db: return [dict(r) for r in db.execute('SELECT s.*,c.name class_name,(SELECT count(*) FROM photos p WHERE p.student_id=s.id) photo_count FROM students s JOIN classes c ON c.id=s.class_id WHERE s.name LIKE ? OR s.roll_no LIKE ? ORDER BY s.name', (f'%{search}%',f'%{search}%'))]

def validate_image(data:bytes):
    arr=np.frombuffer(data,dtype=np.uint8); im=cv2.imdecode(arr,cv2.IMREAD_COLOR)
    if im is None: return None,'Invalid image'
    if min(im.shape[:2])<80: return None,'Image is too small'
    return im,None

def enroll_photo(data:bytes):
    from .vision.engine import get_engine
    image,err=validate_image(data)
    if err:return None,err
    try: faces=get_engine().analyze(image)
    except Exception as e: return None,f'Model error: {e}'
    if len(faces)==0:return None,'No face detected'
    if len(faces)>1:return None,'Multiple faces detected; review photo'
    face=faces[0]
    if not np.isfinite(face.embedding).all():return None,'Embedding was invalid'
    return (image,face.embedding.astype(np.float32)),None

@app.post('/api/students',dependencies=[Depends(auth)])
async def add_student(name:str=Form(...),roll_no:str=Form(...),class_id:int=Form(...),division:str=Form(''),department:str=Form(''),consent:bool=Form(...),photos:list[UploadFile]=File(...)):
    if not consent: raise HTTPException(400,'Recorded consent is required')
    if not name.strip() or not roll_no.strip() or not photos: raise HTTPException(400,'Name, roll number, class and photos are required')
    if len(photos)>10: raise HTTPException(400,'Upload at most 10 photos')
    valid=[]; errors=[]
    for f in photos:
        raw=await f.read()
        if len(raw)>8*1024*1024: errors.append(f'{f.filename}: exceeds 8 MB'); continue
        result,err=enroll_photo(raw)
        if err: errors.append(f'{f.filename}: {err}')
        else: valid.append((f.filename,*result))
    if not valid: raise HTTPException(400,detail={'message':'No usable photos; student was not saved','errors':errors})
    folder=DATA/'photos'/secrets.token_hex(12); folder.mkdir(parents=True)
    try:
        with connect() as db:
            cur=db.execute('INSERT INTO students(roll_no,name,class_id,division,department,consent_at) VALUES(?,?,?,?,?,?)',(roll_no.strip(),name.strip(),class_id,division,department,datetime.now(timezone.utc).isoformat()))
            sid=cur.lastrowid
            for idx,(filename,image,embedding) in enumerate(valid):
                path=folder/f'{idx}.jpg'; cv2.imwrite(str(path),image)
                db.execute('INSERT INTO photos(student_id,path,quality) VALUES(?,?,?)',(sid,str(path.relative_to(ROOT)),None))
                db.execute('INSERT INTO embeddings(student_id,vector) VALUES(?,?)',(sid,embedding.tobytes()))
    except Exception as e:
        shutil.rmtree(folder,ignore_errors=True); raise HTTPException(409,f'Could not save student: {e}')
    rebuild_match_index()
    return {'id':sid,'accepted':len(valid),'errors':errors}

@app.delete('/api/students/{sid}',dependencies=[Depends(auth)])
def delete_student(sid:int):
    with connect() as db:
        photos=[r[0] for r in db.execute('SELECT path FROM photos WHERE student_id=?',(sid,))]
        db.execute('DELETE FROM attendance WHERE student_id=?',(sid,)); db.execute('DELETE FROM embeddings WHERE student_id=?',(sid,)); db.execute('DELETE FROM photos WHERE student_id=?',(sid,)); cur=db.execute('DELETE FROM students WHERE id=?',(sid,))
    for p in photos: (ROOT/p).unlink(missing_ok=True)
    for p in {str(Path(x).parent) for x in photos}:
        try:(ROOT/p).rmdir()
        except OSError:pass
    if not cur.rowcount: raise HTTPException(404,'Student not found')
    rebuild_match_index()
    return {'ok':True}

TEMPLATE=[{'roll_no':'CS001','name':'Example Student','class':'BSc CS S1','division':'A','consent':True,'photos':['photos/cs001_1.jpg']}]
IMPORT_PREVIEWS={}
def zip_preview(raw:bytes):
    try:z=zipfile.ZipFile(io.BytesIO(raw))
    except Exception: raise HTTPException(400,'Invalid ZIP')
    infos=z.infolist()
    if len(infos)>200 or sum(i.file_size for i in infos)>50*1024*1024: raise HTTPException(400,'ZIP exceeds limits')
    names={}
    for i in infos:
        p=PurePosixPath(i.filename)
        if p.is_absolute() or '..' in p.parts or '\\' in i.filename: raise HTTPException(400,'Unsafe ZIP path')
        names[i.filename]=i
    if 'students.json' not in names: raise HTTPException(400,'students.json is missing')
    try: entries=json.loads(z.read('students.json'))
    except Exception: raise HTTPException(400,'students.json is not valid JSON')
    if not isinstance(entries,list) or len(entries)>500: raise HTTPException(400,'Expected a JSON list with at most 500 records')
    with connect() as db: known={r[0] for r in db.execute('SELECT roll_no FROM students')}; classes={r[0] for r in db.execute('SELECT name FROM classes')}
    seen=set(); out=[]
    for i,e in enumerate(entries):
        issues=[]; roll=str(e.get('roll_no','')).strip()
        if not roll or not str(e.get('name','')).strip(): issues.append('name and roll_no required')
        if e.get('consent') is not True: issues.append('consent must be true')
        if roll in known or roll in seen: issues.append('duplicate roll number')
        seen.add(roll)
        cname=str(e.get('class','')).strip()
        if not cname: issues.append('class required')
        if not isinstance(e.get('photos'),list) or not e.get('photos'): issues.append('photos must be a non-empty list')
        accepted=[]
        for fn in e.get('photos',[]) if isinstance(e.get('photos'),list) else []:
            path=PurePosixPath(str(fn))
            info=names.get(str(path))
            if path.is_absolute() or '..' in path.parts or info is None or info.file_size>8*1024*1024 or path.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):
                issues.append(f'unsafe, missing or unsupported photo: {fn}'); continue
            image,err=validate_image(z.read(info))
            if err: issues.append(f'{fn}: {err}'); continue
            try:
                from .vision.engine import get_engine
                faces=get_engine().analyze(image)
                if len(faces)!=1: issues.append(f'{fn}: expected one face, got {len(faces)}'); continue
                accepted.append((str(fn),image,faces[0].embedding.astype(np.float32)))
            except Exception as ex: issues.append(f'{fn}: model error: {ex}')
        if not accepted: issues.append('no usable photos')
        out.append({'index':i,'roll_no':roll,'name':e.get('name',''),'class':cname,'status':'invalid' if issues else ('duplicate' if roll in known else 'valid'),'issues':issues,'photos':accepted})
    return z,out

@app.get('/api/import/template',dependencies=[Depends(auth)])
def template(): return Response(json.dumps(TEMPLATE,indent=2),media_type='application/json',headers={'Content-Disposition':'attachment; filename=students-template.json'})
@app.post('/api/import/preview',dependencies=[Depends(auth)])
async def import_preview(file:UploadFile=File(...)):
    raw=await file.read()
    if len(raw)>50*1024*1024: raise HTTPException(400,'ZIP exceeds 50 MB')
    z,items=zip_preview(raw)
    token=secrets.token_urlsafe(24); IMPORT_PREVIEWS[token]=raw
    summary=[{k:v for k,v in x.items() if k!='photos'} for x in items]
    return {'token':token,'rows':summary,'valid':sum(x['status']=='valid' for x in items),'invalid':sum(x['status']=='invalid' for x in items),'duplicate':sum(x['status']=='duplicate' for x in items)}
@app.post('/api/import/commit',dependencies=[Depends(auth)])
def import_commit(payload:dict):
    token=str(payload.get('token','')); raw=IMPORT_PREVIEWS.pop(token,None)
    if raw is None: raise HTTPException(404,'Preview expired')
    create_unknown=bool(payload.get('create_unknown_classes',False)); z,items=zip_preview(raw); result=[]
    try:
      with connect() as db:
        classes={r['name']:r['id'] for r in db.execute('SELECT * FROM classes')}
        for it in items:
            if it['status']!='valid': result.append({'roll_no':it['roll_no'],'status':'skipped'}); continue
            cname=it['class']
            if cname not in classes:
                if not create_unknown: result.append({'roll_no':it['roll_no'],'status':'skipped','error':'unknown class'}); continue
                cur=db.execute('INSERT INTO classes(name) VALUES(?)',(cname,)); classes[cname]=cur.lastrowid
            folder=DATA/'photos'/secrets.token_hex(12); folder.mkdir(parents=True)
            cur=db.execute('INSERT INTO students(roll_no,name,class_id,division,department,consent_at) VALUES(?,?,?,?,?,?)',(it['roll_no'],it['name'],classes[cname],'','',datetime.now(timezone.utc).isoformat())); sid=cur.lastrowid
            for j,(_,image,embedding) in enumerate(it['photos']):
                dest=folder/f'{j}.jpg';cv2.imwrite(str(dest),image)
                db.execute('INSERT INTO photos(student_id,path) VALUES(?,?)',(sid,str(dest.relative_to(ROOT))))
                db.execute('INSERT INTO embeddings(student_id,vector) VALUES(?,?)',(sid,embedding.tobytes()))
            result.append({'roll_no':it['roll_no'],'status':'imported'})
    finally: del raw
    rebuild_match_index()
    return {'results':result}
@app.delete('/api/import/preview/{token}',dependencies=[Depends(auth)])
def discard_import(token:str):
    IMPORT_PREVIEWS.pop(token,None)
    return {'ok':True}

@app.post('/api/sessions/start',dependencies=[Depends(auth)])
def start_session():
    with connect() as db:
        if db.execute("SELECT 1 FROM sessions WHERE status='active'").fetchone(): raise HTTPException(409,'A session is already active')
        cur=db.execute("INSERT INTO sessions(status) VALUES('active')")
    return {'id':cur.lastrowid}
@app.post('/api/sessions/stop',dependencies=[Depends(auth)])
def stop_session():
    with connect() as db: db.execute("UPDATE sessions SET status='ended',ended_at=CURRENT_TIMESTAMP WHERE status='active'")
    return {'ok':True}
@app.get('/api/sessions',dependencies=[Depends(auth)])
def sessions():
    with connect() as db:return [dict(r) for r in db.execute('SELECT * FROM sessions ORDER BY id DESC')]

@app.get('/api/attendance',dependencies=[Depends(auth)])
def attendance(day:str=''):
    with connect() as db:
        q='SELECT a.*,s.name,s.roll_no,c.name class_name FROM attendance a JOIN students s ON s.id=a.student_id JOIN classes c ON c.id=s.class_id'
        args=()
        if day:q+=' WHERE date(a.timestamp)=?';args=(day,)
        return [dict(r) for r in db.execute(q+' ORDER BY a.timestamp DESC',args)]
@app.post('/api/attendance/{aid}/review',dependencies=[Depends(auth)])
def review(aid:int,payload:dict):
    state=payload.get('status')
    if state not in ('confirmed','rejected'):raise HTTPException(400,'status must be confirmed or rejected')
    with connect() as db:
        cur=db.execute('UPDATE attendance SET status=? WHERE id=? AND status=\'pending\'',(state,aid))
        if not cur.rowcount:raise HTTPException(404,'Pending record not found')
    return {'ok':True}
@app.get('/api/attendance.csv',dependencies=[Depends(auth)])
def export_csv():
    with connect() as db:rows=db.execute('SELECT a.timestamp,s.roll_no,s.name,c.name class_name,a.confidence,a.status FROM attendance a JOIN students s ON s.id=a.student_id JOIN classes c ON c.id=s.class_id ORDER BY a.timestamp DESC').fetchall()
    out=io.StringIO();w=csv.writer(out);w.writerow(['timestamp','roll_no','name','class','confidence','status']);w.writerows([tuple(r) for r in rows])
    return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=attendance.csv'})

camera_state={'status':'stopped','camera':None,'stop':threading.Event(),'frame':None,'lock':threading.Lock(),'latest':[],'fps':0}
def camera_loop(index):
    from .vision.engine import get_engine
    from uniface import BYTETracker
    cap=cv2.VideoCapture(index);camera_state['camera']=cap
    if not cap.isOpened():cap.release();camera_state['status']='error';return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,int(CFG['vision']['width']));cap.set(cv2.CAP_PROP_FRAME_HEIGHT,int(CFG['vision']['height']))
    camera_state['status']='active';last=0; count=0; start=time.monotonic(); votes={}; unknown_seen=set(); tracker=BYTETracker(track_thresh=0.5,track_buffer=30)
    try:
      while not camera_state['stop'].is_set():
        ok,frame=cap.read()
        if not ok:camera_state['status']='disconnected';break
        frame=cv2.resize(frame,(int(CFG['vision']['width']),int(CFG['vision']['height'])))
        now=time.monotonic()
        if now-last>=max(.03,int(CFG['vision']['interval'])/30):
          try:
            faces=get_engine().analyze(frame); side=[]
            dets=np.asarray([[*map(float,f.bbox),float(f.confidence)] for f in faces],dtype=np.float32).reshape((-1,5))
            tracked=tracker.update(dets)
            for face in faces:
              best_iou=0.0; best_track=None
              x1,y1,x2,y2=map(float,face.bbox)
              for t in tracked:
                ax1,ay1,ax2,ay2,tid=map(float,t); iw=max(0,min(x2,ax2)-max(x1,ax1)); ih=max(0,min(y2,ay2)-max(y1,ay1)); inter=iw*ih; union=max(1,(x2-x1)*(y2-y1)+(ax2-ax1)*(ay2-ay1)-inter); iou=inter/union
                if iou>best_iou: best_iou=iou; best_track=int(tid)
              face.track_id=best_track
            with connect() as db: active=db.execute("SELECT id FROM sessions WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()
            for idx,face in enumerate(faces):
              sid,score=match(face.embedding); label='UNKNOWN'; track=str(face.track_id if face.track_id is not None else f'face-{idx+1}')
              if sid:
                with connect() as db: st=db.execute('SELECT name FROM students WHERE id=?',(sid,)).fetchone()
                label=st['name']
                votes.setdefault((track,sid),[]).append(score); votes[(track,sid)]=votes[(track,sid)][-5:]
                if active and len(votes[(track,sid)])>=3 and np.mean(votes[(track,sid)])>=float(CFG['vision']['threshold']):
                  with connect() as db:db.execute("INSERT OR IGNORE INTO attendance(student_id,session_id,confidence,status) VALUES(?,?,?,'pending')",(sid,active['id'],float(np.mean(votes[(track,sid)]))))
              elif active and (active['id'],track) not in unknown_seen:
                with connect() as db:db.execute('INSERT INTO review_events(session_id,track_id,label,confidence) VALUES(?,?,?,?)',(active['id'],track,'UNKNOWN',score))
                unknown_seen.add((active['id'],track))
              x1,y1,x2,y2=map(int,face.bbox);cv2.rectangle(frame,(x1,y1),(x2,y2),(35,190,110) if sid else (0,130,255),2);cv2.putText(frame,f'{label} {track} {score:.2f}',(x1,max(22,y1-8)),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,255,255),2)
              side.append({'name':label,'track_id':track,'confidence':score})
            camera_state['latest']=side
          except Exception as e:
            camera_state['status']=f'model error: {e}'
          last=now
        count+=1
        if now-start>=1:camera_state['fps']=count/(now-start);count=0;start=now
        cv2.putText(frame,f"{camera_state['fps']:.1f} FPS",(12,24),cv2.FONT_HERSHEY_SIMPLEX,.7,(255,255,255),2)
        ok,buf=cv2.imencode('.jpg',frame)
        if ok:
          with camera_state['lock']:camera_state['frame']=buf.tobytes()
    finally:cap.release();camera_state['camera']=None
    if camera_state['status']=='active':camera_state['status']='stopped'

def camera_stream():
    while camera_state['status'] in ('active','loading'):
        with camera_state['lock']: frame=camera_state['frame']
        if frame:yield b'--frame\r\nContent-Type: image/jpeg\r\n\r\n'+frame+b'\r\n'
        time.sleep(.04)
@app.post('/api/camera/start',dependencies=[Depends(auth)])
def start_camera(payload:dict|None=None):
    if camera_state['status'] in ('active','loading'):return {'status':camera_state['status']}
    index=int((payload or {}).get('index',CFG['vision']['camera_index']));camera_state['stop'].clear();camera_state['status']='loading'
    threading.Thread(target=camera_loop,args=(index,),daemon=True).start();return {'status':'loading'}
@app.post('/api/camera/stop',dependencies=[Depends(auth)])
def stop_camera():camera_state['stop'].set();camera_state['status']='stopped';return {'status':'stopped'}
@app.get('/api/camera/stream',dependencies=[Depends(auth)])
def stream():return StreamingResponse(camera_stream(),media_type='multipart/x-mixed-replace; boundary=frame')
@app.get('/api/camera/faces',dependencies=[Depends(auth)])
def camera_faces():return {'status':camera_state['status'],'fps':camera_state['fps'],'faces':camera_state['latest']}
@app.get('/api/settings',dependencies=[Depends(auth)])
def settings():return CFG['vision']
@app.put('/api/settings',dependencies=[Depends(auth)])
def update_settings(payload:dict):
    for key,lo,hi in [('threshold',0.1,0.95),('interval',1,30),('width',320,1920),('height',240,1080),('camera_index',0,10)]:
        if key in payload and not lo<=float(payload[key])<=hi:raise HTTPException(400,f'{key} outside allowed range')
    CFG['vision'].update({k:payload[k] for k in payload if k in CFG['vision']})
    (ROOT/'config.yaml').write_text(yaml.safe_dump(CFG,sort_keys=False))
    return CFG['vision']

@app.get('/api/system')
def system():
    import onnxruntime as ort
    return {'providers':ort.get_available_providers(),'model_cache':str(Path.home()/'.cache/uniface'),'weights':'SCRFD 500M + MobileFace MNET_V2; downloaded by UniFace on first use'}

@app.get('/{path:path}',include_in_schema=False)
def frontend(path:str):
    f=ROOT/'frontend/dist/index.html'
    if f.exists():return HTMLResponse(f.read_text())
    return HTMLResponse('<h1>Frontend not built</h1><p>Run scripts/setup.sh</p>',status_code=503)
