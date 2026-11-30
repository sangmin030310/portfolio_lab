"""Single-owner Portfolio Lab studio. Bind only to loopback."""
import base64, getpass, hashlib, json, os, re, secrets, threading, time, webbrowser, sys, uuid
from pathlib import Path
from urllib.parse import urlencode, quote
from contextlib import contextmanager
import httpx, json5, jwt, uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT=Path(__file__).resolve().parent.parent
STATE=Path(os.environ.get("LOCALAPPDATA",str(Path.home()/".local"/"share")))/"PortfolioLab"
ORIGIN="http://127.0.0.1:8765"
REPO="sangmin030310/portfolio_lab"
API="https://api.github.com/repos/"+REPO
AUTH="https://auth.openai.com"
RESOURCE="https://api.openai.com/v1"
SCOPE="openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
PASS=os.environ.get("PORTFOLIO_PASSWORD","")
GH=os.environ.get("PORTFOLIO_GITHUB_TOKEN","")
SESSIONS={}
ATTEMPTS={}
TOKENS={}
LOGIN_FAILURES=[]
LOCK=threading.RLock()
MAX_BYTES=8_000_000
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1"])

def fail(code,message): raise HTTPException(code,message)
def now(): return int(time.time())
def private_read(name, default):
    try: return json.loads((STATE/name).read_text(encoding="utf-8"))
    except FileNotFoundError: return default
def private_write(name,obj):
    STATE.mkdir(parents=True,exist_ok=True,mode=0o700)
    p=STATE/name
    tmp=STATE/(name+".tmp")
    with open(tmp,"w",encoding="utf-8") as f: json.dump(obj,f,ensure_ascii=False)
    try: os.chmod(tmp,0o600)
    except OSError: pass
    os.replace(tmp,p)
def admin(req):
    sid=req.cookies.get("portfolio_session","")
    if SESSIONS.get(sid,0)<now(): fail(401,"관리자 로그인이 필요합니다.")
    return sid
def mutation(req):
    sid=admin(req)
    if req.headers.get("origin")!=ORIGIN or req.headers.get("x-portfolio-request")!="1":
        fail(403,"허용되지 않은 요청입니다.")
    return sid
@app.middleware("http")
async def safety(req,call_next):
    try:
        if int(req.headers.get("content-length","0"))>MAX_BYTES:
            return JSONResponse({"detail":"요청 크기가 너무 큽니다."},413)
        response=await call_next(req)
    except (httpx.HTTPError, jwt.PyJWTError):
        response=JSONResponse({"detail":"외부 서비스 연결에 실패했습니다. 계정과 권한을 확인하세요."},502)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; object-src 'none'"
    return response

@app.get("/")
def home(): return FileResponse(ROOT/"admin"/"studio.html")
@app.get("/studio.js")
def js(): return FileResponse(ROOT/"admin"/"studio.js",media_type="text/javascript")
@app.get("/studio.css")
def css(): return FileResponse(ROOT/"admin"/"studio.css",media_type="text/css")
@app.get("/style.css")
def theme(): return FileResponse(ROOT/"style.css",media_type="text/css")
@app.get("/common.js")
def common(): return FileResponse(ROOT/"common.js",media_type="text/javascript")
class Login(BaseModel): password:str=Field(max_length=300)
@app.post("/api/login")
def login(req:Request,p:Login):
    if req.headers.get("origin")!=ORIGIN or req.headers.get("x-portfolio-request")!="1": fail(403,"허용되지 않은 요청입니다.")
    with LOCK:
        LOGIN_FAILURES[:]=[t for t in LOGIN_FAILURES if now()-t<300]
        if len(LOGIN_FAILURES)>=8: fail(429,"로그인 시도가 너무 많습니다. 5분 후 다시 시도하세요.")
        if not PASS or not secrets.compare_digest(p.password.encode(),PASS.encode()):
            LOGIN_FAILURES.append(now());fail(401,"비밀번호가 올바르지 않습니다.")
        LOGIN_FAILURES.clear()
        old=req.cookies.get("portfolio_session","");SESSIONS.pop(old,None)
        sid=secrets.token_urlsafe(32);SESSIONS[sid]=now()+12*3600
    out=JSONResponse({"ok":True})
    out.set_cookie("portfolio_session",sid,httponly=True,samesite="strict",max_age=12*3600,path="/")
    return out
@app.post("/api/logout")
def logout(req:Request):
    SESSIONS.pop(mutation(req),None)
    out=JSONResponse({"ok":True});out.delete_cookie("portfolio_session",path="/");return out
@app.get("/api/status")
def status(req:Request):
    admin(req)
    return {"github":bool(GH),"ai":bool(TOKENS.get("access_token") and TOKENS.get("sharing")),"account":TOKENS.get("email",""),"site":"https://sangmin030310.github.io/portfolio_lab/"}

def gh(method,path,**kw):
    if not GH: fail(503,"서버를 실행할 때 GitHub 토큰을 설정하세요.")
    r=httpx.request(method,API+path,headers={"Authorization":"Bearer "+GH,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"},timeout=30,**kw)
    if r.status_code in (409,422): fail(409,"GitHub 원본이 바뀌었거나 요청이 거부되었습니다. 새로고침하고 비교하세요.")
    if not r.is_success: fail(502,"GitHub 요청 실패 ("+str(r.status_code)+"). 저장소 권한과 토큰을 확인하세요.")
    return r.json()
def encode(data): return "window.PORTFOLIO = "+json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+";\n"
def validate(d):
    if not isinstance(d,dict) or set(d)!={"profile","entries"}: fail(400,"포트폴리오 구조가 올바르지 않습니다.")
    p=d["profile"]; es=d["entries"]
    keys={"name","role","school","headline","intro","github","email","skills"}
    if not isinstance(p,dict) or not set(p)<=keys or not isinstance(es,list) or len(es)>500: fail(400,"프로필 또는 기록 형식 오류")
    if not all(isinstance(p.get(k,""),str) and len(p.get(k,""))<=20000 for k in keys-{"skills"}): fail(400,"프로필 형식 오류")
    if not p.get("name","").strip() or not p.get("headline","").strip(): fail(400,"이름과 메인 문구가 필요합니다.")
    def strings(v): return isinstance(v,list) and len(v)<=100 and all(isinstance(x,str) and len(x)<=200 for x in v)
    if not strings(p.get("skills")): fail(400,"기술 목록 형식 오류")
    seen=set()
    for e in es:
        if not isinstance(e,dict) or not set(e)<={"id","type","title","subtitle","date","status","tags","theme","body","cover","link","video"}: fail(400,"기록 형식 오류")
        if not all(isinstance(v,str) for k,v in e.items() if k!="tags") or not strings(e.get("tags")): fail(400,"기록 텍스트 형식 오류")
        i=e.get("id","")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",i) or i in seen: fail(400,"기록 ID 오류")
        seen.add(i)
        if e.get("type") not in {"project","post","activity","credential"} or not e.get("title","").strip() or not e.get("body","").strip(): fail(400,"유형, 제목과 본문을 확인하세요.")
        if len(e["title"])>150 or len(e["body"])>150000: fail(400,"제목 또는 본문이 너무 깁니다.")
        for k in ("link","video"):
            if e.get(k) and not re.match(r"^https?://",e[k],re.I): fail(400,"링크는 HTTP/HTTPS만 허용됩니다.")
        if e.get("cover") and not re.match(r"^(https?://|data:image/(png|jpeg|webp|gif);base64,)",e["cover"],re.I): fail(400,"이미지 주소 형식 오류")
    if len(encode(d).encode())>MAX_BYTES-100000: fail(413,"데이터가 너무 큽니다. 이미지 용량을 줄이세요.")
    return d
def parse_source(s):
    m=re.fullmatch(r"\s*window\.PORTFOLIO\s*=\s*(.*?)\s*;\s*",s,re.S)
    if not m: fail(502,"공개 data.js 형식을 읽을 수 없습니다.")
    try: obj=json5.loads(m[1])
    except ValueError: fail(502,"공개 data.js 데이터 형식 오류")
    return validate(obj)
def published(ref="main"):
    f=gh("GET","/contents/data.js?ref="+quote(ref,safe=""))
    if f.get("encoding")=="base64": raw=base64.b64decode(f["content"]).decode("utf-8")
    else:
        # Large files require the raw media type; never follow an arbitrary URL.
        r=httpx.get(API+"/contents/data.js",params={"ref":ref},headers={"Authorization":"Bearer "+GH,"Accept":"application/vnd.github.raw+json"},timeout=30)
        if not r.is_success: fail(502,"GitHub 원본 파일을 읽지 못했습니다.")
        raw=r.text
    return {"sha":f["sha"],"data":parse_source(raw)}
@app.get("/api/public")
def get_public(req:Request):
    admin(req);return published()
@app.get("/api/draft")
def get_draft(req:Request):
    admin(req)
    with LOCK: return private_read("draft.json",None)
class Draft(BaseModel):
    data:dict
    base:str=Field(pattern=r"^[0-9a-f]{40}$")
    revision:str=Field(max_length=80)
def save_draft(p):
    validate(p.data)
    old=private_read("draft.json",None)
    if (old or {}).get("revision","")!=p.revision: fail(409,"다른 탭에서 초안이 수정됐습니다. 백업 후 다시 불러오세요.")
    d={"data":p.data,"base":p.base,"revision":secrets.token_hex(16),"saved":now()}
    private_write("draft.json",d);return d
@app.post("/api/draft")
def draft(req:Request,p:Draft):
    mutation(req)
    with LOCK:return save_draft(p)
class Publish(Draft):
    confirm:bool=False
@app.post("/api/publish")
def publish(req:Request,p:Publish):
    mutation(req)
    if not p.confirm: fail(400,"공개 확인이 필요합니다.")
    validate(p.data)
    with LOCK:
        old=private_read("draft.json",None)
        if (old or {}).get("revision","")!=p.revision: fail(409,"초안 버전이 바뀌었습니다.")
        latest=published()
        if latest["sha"]!=p.base: fail(409,"공개본이 바뀌었습니다. 변경 내용을 비교한 후 병합하세요.")
        if latest["data"]==p.data: return {"unchanged":True,"sha":latest["sha"]}
        result=gh("PUT","/contents/data.js",json={"message":"Update portfolio content from private studio","content":base64.b64encode(encode(p.data).encode()).decode(),"sha":p.base,"branch":"main"})
        d={"data":p.data,"base":result["content"]["sha"],"revision":secrets.token_hex(16),"saved":now()}
        # The remote commit succeeded even if local snapshot cannot be written.
        warning=""
        try: private_write("draft.json",d)
        except OSError: warning="GitHub 저장은 완료했지만 로컬 초안 저장에 실패했습니다. 다시 불러오세요."
        return {"sha":d["base"],"revision":d["revision"],"commit":result["commit"]["sha"],"warning":warning}
@app.get("/api/history")
def history(req:Request):
    admin(req)
    return [{"sha":x["sha"],"message":x["commit"]["message"],"date":x["commit"]["committer"]["date"]} for x in gh("GET","/commits?sha=main&path=data.js&per_page=20")]
@app.get("/api/history/{ref}")
def historical(req:Request,ref:str):
    admin(req)
    if not re.fullmatch(r"[0-9a-f]{40}",ref):fail(400,"잘못된 버전")
    return published(ref)

def oauth_post(fields):
    r=httpx.post(AUTH+"/api/accounts/oauth/token",data=fields,timeout=30)
    if not r.is_success: fail(502,"ChatGPT 인증 또는 갱신 실패. 다시 연결하세요.")
    return r.json()
@app.post("/api/ai/connect")
def connect(req:Request):
    sid=mutation(req)
    with LOCK:
        meta=private_read("identity.json",{})
        if not meta.get("host"):
            meta["host"]="urn:uuid:"+str(uuid.uuid4());private_write("identity.json",meta)
        state=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64)
        ATTEMPTS.clear()
        ATTEMPTS[state]={"sid":sid,"nonce":nonce,"verifier":verifier,"expires":now()+300,"client":meta.get("client"),"sub":meta.get("sub")}
        params={"client_id":meta.get("client","dynamic_agent_client"),"ext_agent_host_id":meta["host"],"redirect_uri":ORIGIN+"/auth/callback","response_type":"code","scope":SCOPE,"resource":RESOURCE,"state":state,"nonce":nonce,"code_challenge_method":"S256","code_challenge":base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")}
        if not meta.get("client"):params["agent_name_hint"]="Portfolio Lab Studio"
        return {"url":AUTH+"/api/accounts/authorize?"+urlencode(params)}
@app.get("/auth/callback")
def callback(state:str="",code:str="",client_id:str="",error:str=""):
    with LOCK:
        a=ATTEMPTS.pop(state,None)
        if not a or a["expires"]<now() or SESSIONS.get(a["sid"],0)<now(): fail(400,"인증 요청이 만료되었습니다. 다시 시도하세요.")
        if error or not code: fail(400,"ChatGPT 연결이 취소되었습니다.")
        cid=a["client"] or client_id
        if not cid or cid=="dynamic_agent_client" or (client_id and a["client"] and client_id!=a["client"]): fail(400,"ChatGPT 클라이언트 등록 오류")
        t=oauth_post({"grant_type":"authorization_code","client_id":cid,"code":code,"code_verifier":a["verifier"],"redirect_uri":ORIGIN+"/auth/callback","resource":RESOURCE})
        discovery=httpx.get(AUTH+"/.well-known/openid-configuration",timeout=15);discovery.raise_for_status()
        config=discovery.json()
        if config.get("issuer")!=AUTH or not config.get("jwks_uri","").startswith(AUTH+"/"): fail(502,"인증 서버 설정 오류")
        token=t.get("id_token","")
        key=jwt.PyJWKClient(config["jwks_uri"],timeout=15).get_signing_key_from_jwt(token)
        claims=jwt.decode(token,key.key,algorithms=["RS256","ES256"],audience=cid,issuer=AUTH,options={"require":["exp","sub","iat","nonce"]})
        if claims["nonce"]!=a["nonce"] or (a["sub"] and claims["sub"]!=a["sub"]): fail(400,"ChatGPT 계정 확인 실패")
        scope=t.get("scope","").split()
        sharing="chatgpt.tokens.use.direct" in scope and "resource.invoke" in scope
        meta=private_read("identity.json",{});meta.update({"client":cid,"sub":claims["sub"]});private_write("identity.json",meta)
        TOKENS.clear();TOKENS.update({"access_token":t.get("access_token"),"refresh_token":t.get("refresh_token"),"expires":now()+int(t.get("expires_in",300)),"client":cid,"email":claims.get("email") or "ChatGPT 계정","sharing":sharing})
    return RedirectResponse("/",303)
def access_token():
    with LOCK:
        if not TOKENS.get("sharing") or not TOKENS.get("access_token"): fail(401,"ChatGPT 계정을 연결하고 플랜 사용 권한을 허용하세요.")
        if TOKENS["expires"]<=now()+60:
            if not TOKENS.get("refresh_token"): fail(401,"ChatGPT 계정을 다시 연결하세요.")
            t=oauth_post({"grant_type":"refresh_token","client_id":TOKENS["client"],"refresh_token":TOKENS["refresh_token"],"resource":RESOURCE})
            if "scope" in t and not {"resource.invoke","chatgpt.tokens.use.direct"}<=set(t["scope"].split()):
                TOKENS["sharing"]=False;fail(401,"ChatGPT 플랜 권한을 다시 허용하세요.")
            TOKENS.update({"access_token":t["access_token"],"refresh_token":t.get("refresh_token",TOKENS["refresh_token"]),"expires":now()+int(t.get("expires_in",300))})
        return TOKENS["access_token"]
@app.post("/api/ai/disconnect")
def disconnect(req:Request):
    mutation(req)
    with LOCK:
        warning=""
        try:
            if TOKENS.get("refresh_token"):
                cfg=httpx.get(AUTH+"/.well-known/openid-configuration",timeout=15);cfg.raise_for_status()
                uri=cfg.json().get("revocation_endpoint","")
                if not uri.startswith(AUTH+"/"):raise ValueError()
                r=httpx.post(uri,data={"token":TOKENS["refresh_token"],"token_type_hint":"refresh_token","client_id":TOKENS["client"]},timeout=15)
                if not r.is_success: raise ValueError()
        except (httpx.HTTPError,ValueError):warning="서버 권한 해지는 확인되지 않았습니다. ChatGPT 설정에서 연결을 관리하세요."
        finally:TOKENS.clear()
        return {"warning":warning}
@app.get("/api/ai/models")
def models(req:Request):
    admin(req)
    r=httpx.get(RESOURCE+"/models",headers={"Authorization":"Bearer "+access_token()},timeout=30)
    if not r.is_success:fail(502,"ChatGPT 모델 목록 조회 실패")
    return [{"id":m["slug"],"name":m.get("display_name",m["slug"])} for m in r.json().get("models",[]) if m.get("visibility")=="list" and m.get("slug")]
FOUR_WALLS = """모든 답변에 '네 개의 벽' 원칙을 적용한다.
① 최선: 목적과 조건을 파악하고 가장 적합한 해결책을 선택한다.
② 반박 지점: 근거가 약한 주장을 제거하고 중요한 문제점과 한계를 답변 하단에 제시한다.
③ 정확성: 사실과 추정을 구분하고 확인하지 않은 내용을 단정하지 않는다.
④ 같은 실수 방지: 이전에 지적받은 오류와 수정사항을 점검하고 동일한 문제가 반복되지 않도록 한다.
항상 객관적인 평가를 우선하며 불필요한 동의를 피한다. 네 가지 검토는 내부적으로 수행하고 결론과 해결책을 먼저 제시한다."""
def attachment_path(key):
    if not re.fullmatch(r"[0-9a-f]{32}",key):fail(400,"첨부 ID 오류")
    return STATE/"chat_images"/(key+".jpg")
class ImageUpload(BaseModel):
    image:str=Field(max_length=1400000)
@app.post("/api/chat-image")
def upload_chat_image(req:Request,p:ImageUpload):
    mutation(req)
    try:raw=base64.b64decode(p.image,validate=True)
    except (ValueError,TypeError):fail(400,"이미지 형식 오류")
    if not raw.startswith(b"\xff\xd8\xff") or not raw.endswith(b"\xff\xd9") or len(raw)>1000000:
        fail(400,"1MB 이하 JPEG 이미지로 변환해 주세요.")
    with LOCK:
        folder=STATE/"chat_images";folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        if sum(x.stat().st_size for x in folder.glob("*.jpg"))+len(raw)>100_000_000:
            fail(413,"로컬 이미지 저장 한도 100MB에 도달했습니다.")
        key=secrets.token_hex(16);path=attachment_path(key);path.write_bytes(raw)
        try:os.chmod(path,0o600)
        except OSError:pass
    return {"id":key}
@app.get("/api/chat-image/{key}")
def get_chat_image(req:Request,key:str):
    admin(req);p=attachment_path(key)
    if not p.is_file():fail(404,"이미지를 찾을 수 없습니다.")
    return FileResponse(p,media_type="image/jpeg")
def image_part(key):
    p=attachment_path(key)
    if not p.is_file():fail(400,"저장된 이미지를 찾을 수 없습니다.")
    return {"type":"input_image","image_url":"data:image/jpeg;base64,"+base64.b64encode(p.read_bytes()).decode(),"detail":"auto"}

class AIRequest(BaseModel):
    model:str=Field(min_length=1,max_length=100)
    instruction:str=Field(min_length=1,max_length=12000)
    current:dict
    history:list[dict]=Field(default_factory=list,max_length=8)
    mode:str=Field(default="work",pattern=r"^(chat|work)$")
    include_current:bool=False
    effort:str=Field(default="auto",pattern=r"^(auto|low|medium|high)$")
    four_walls:bool=True
    custom_prompt:str=Field(default="",max_length=4000)
    images:list[str]=Field(default_factory=list,max_length=3)
@app.post("/api/ai/rewrite")
def rewrite(req:Request,p:AIRequest):
    mutation(req)
    if len(json.dumps(p.current,ensure_ascii=False))>180000: fail(400,"AI에 전달할 글이 너무 깁니다.")
    current={k:v for k,v in p.current.items() if k in {"title","subtitle","body","tags","name","role","school","headline","intro","skills"}} if p.mode=="work" or p.include_current else {}
    profile="name" in current
    expected="name, role, school, headline, intro, skills" if profile else "title, subtitle, body, tags"
    instructions=(
        "당신은 학생의 개인 기술 블로그를 함께 만드는 대화형 AI입니다. "
        "사용자의 질문에는 한국어로 자연스럽고 구체적으로 답하세요. 필요한 정보가 부족하면 질문하고, 아이디어를 논의하거나 개념을 설명하고, 글의 구조와 방향을 함께 정하세요. "
        "질문, 설명, 검토, 의견 요청에는 글을 수정하지 말고 proposal을 null로 반환하세요. "
        "명시적으로 초안 작성, 내용 추가, 글 수정, 편집 반영을 요청한 때만 proposal에 필요한 변경을 넣으세요. "
        "현재 글과 이전 대화를 참고하되 제공되지 않은 본인의 실적, 실험 결과, 역할이나 수치를 꾸미지 마세요. 일반 기술 지식과 예제는 실제 경험과 구분하세요. "
        "직접 게시하거나 외부 작업을 실행할 권한은 없습니다. "
        "출력은 JSON 객체 하나만 사용하세요: {\"reply\":\"사용자에게 보여 줄 자연스러운 대화 답변(Markdown 가능)\",\"proposal\":null}. "
        "편집 제안이 있을 때만 proposal을 객체로 바꾸고 허용 필드만 사용하세요: "+expected+". "
        "tags, skills는 문자열 배열, 다른 필드는 문자열입니다. 변경할 필요가 없는 필드는 생략하세요. reply는 항상 사용자에게 읽히는 답변이어야 합니다."
    )
    if p.mode=="chat":
        instructions+="\n일반 대화 모드입니다. 현재 글이 제공되면 참고하여 질문과 검토에 답하되 편집안을 만들지 마세요. proposal은 반드시 null입니다."
    else:
        instructions+="\n글 작업 모드입니다. 현재 글의 수정·작성 요청을 처리하고, 사용자의 검토를 위해 편집 제안을 반환할 수 있습니다."
    if p.four_walls:instructions+="\n"+FOUR_WALLS
    if p.custom_prompt:instructions+="\n사용자 추가 작성 선호:\n"+p.custom_prompt
    if p.images:instructions+="\n첨부된 이미지는 실제 입력입니다. 볼 수 있는 내용만 근거로 답하세요."
    context=json.dumps({"current":current,"history":[{"role":h.get("role"),"content":str(h.get("content",""))[:15000]} for h in p.history],"request":p.instruction},ensure_ascii=False)
    if len(context)>220000:fail(400,"대화 내용이 너무 깁니다.")
    image_keys=list(dict.fromkeys(p.images))
    # A limited number of recent attachments are re-sent for follow-up questions.
    for h in reversed(p.history):
        if not isinstance(h.get("images"),list):continue
        for key in h["images"]:
            if isinstance(key,str) and key not in image_keys and len(image_keys)<3:image_keys.append(key)
    parts=[{"type":"input_text","text":context}]
    parts.extend(image_part(key) for key in image_keys)
    payload={"model":p.model,"instructions":instructions,"input":[{"role":"user","content":parts}],"store":False,"stream":True}
    if p.effort!="auto":payload["reasoning"]={"effort":p.effort}
    text_parts=[];completed=False
    with httpx.stream("POST",RESOURCE+"/responses",headers={"Authorization":"Bearer "+access_token()},json=payload,timeout=httpx.Timeout(120,connect=15)) as r:
        if not r.is_success:
            if r.status_code==400 and (p.effort!="auto" or image_keys):fail(400,"선택한 모델이 추론 강도 또는 이미지 입력을 지원하지 않을 수 있습니다. 기본 강도 또는 다른 모델로 다시 시도하세요.")
            fail(502,"ChatGPT 요청 실패 ("+str(r.status_code)+"). 모델 또는 플랜 사용 한도를 확인하세요.")
        for line in r.iter_lines():
            if not line.startswith("data: "):continue
            value=line[6:]
            if value=="[DONE]":continue
            try:event=json.loads(value)
            except ValueError:continue
            kind=event.get("type")
            if kind=="response.output_text.delta":text_parts.append(event.get("delta",""))
            elif kind=="response.completed":completed=True
            elif kind in {"response.failed","response.incomplete","error"}:fail(502,"AI 응답이 완료되지 않았습니다. 사용 한도와 연결을 확인하세요.")
    if not completed:fail(502,"AI 응답 스트림이 중단되었습니다.")
    raw="".join(text_parts).strip()
    raw=re.sub(r"^"+chr(96)*3+r"(?:json)?\s*|\s*"+chr(96)*3+r"$","",raw,flags=re.I)
    result=parse_chat_response(raw,profile)
    if p.mode=="chat":result["proposal"]=None
    return result

def parse_chat_response(raw,profile=False):
    allowed={"name","role","school","headline","intro","skills"} if profile else {"title","subtitle","body","tags"}
    try: obj=json.loads(raw)
    except ValueError: return {"text":raw,"reply":raw,"proposal":None}
    if not isinstance(obj,dict): return {"text":raw,"reply":raw,"proposal":None}
    # Older or malformed output must never become an automatic edit.
    reply=obj.get("reply")
    if not isinstance(reply,str) or not reply.strip():
        return {"text":"답변 형식이 올바르지 않습니다. 다시 질문해 주세요.","reply":"답변 형식이 올바르지 않습니다. 다시 질문해 주세요.","proposal":None}
    candidate=obj.get("proposal")
    proposal=None
    if isinstance(candidate,dict):
        proposal={}
        for k,v in candidate.items():
            if k not in allowed:continue
            if k in {"tags","skills"}:
                if isinstance(v,list) and len(v)<=100 and all(isinstance(x,str) and len(x)<=200 for x in v):proposal[k]=v
            elif isinstance(v,str) and len(v)<=({"title":150,"subtitle":250,"body":150000}.get(k,20000)):proposal[k]=v
        proposal=proposal or None
    return {"text":reply,"reply":reply,"proposal":proposal}

class ChatTurn(BaseModel):
    role: str=Field(pattern=r"^(user|assistant)$")
    content: str=Field(max_length=16000)
    context: str=Field(default="",max_length=16000)
    images:list[str]=Field(default_factory=list,max_length=3)
class ChatHistory(BaseModel):
    turns: list[ChatTurn]=Field(max_length=200)
@app.get("/api/chats")
def list_chats(req:Request):
    admin(req)
    with LOCK:
        chats=private_read("chat_history.json",{})
        return [{"id":key,"title":next((str(t.get("content",""))[:80] for t in turns if t.get("role")=="user"),"새 대화"),"count":len(turns)} for key,turns in reversed(list(chats.items())) if turns]
def chat_key(key):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",key):fail(400,"대화 ID 형식 오류")
    return key
@app.get("/api/chat/{key}")
def get_chat(req:Request,key:str):
    admin(req)
    with LOCK:
        return private_read("chat_history.json",{}).get(chat_key(key),[])
@app.post("/api/chat/{key}")
def save_chat(req:Request,key:str,p:ChatHistory):
    mutation(req)
    key=chat_key(key)
    with LOCK:
        all_chats=private_read("chat_history.json",{})
        if not p.turns:all_chats.pop(key,None)
        else:
            for t in p.turns:
                for ref in t.images:
                    if not attachment_path(ref).is_file():fail(400,"첨부 이미지가 없습니다.")
            all_chats.pop(key,None)
            all_chats[key]=[t.model_dump() for t in p.turns]
            # Never silently delete older conversations.
            if len(all_chats)>500 or len(json.dumps(all_chats,ensure_ascii=False).encode())>50_000_000:
                fail(413,"대화 저장 한도에 도달했습니다. 불필요한 대화를 삭제한 후 다시 시도하세요.")
        private_write("chat_history.json",all_chats)
    return {"ok":True}

if __name__=="__main__":
    background="--background" in sys.argv
    if os.name=="nt" and (not PASS or not GH):
        try:
            from keyring.backends.Windows import WinVaultKeyring
            vault=WinVaultKeyring()
            PASS=PASS or vault.get_password("PortfolioLab","admin") or ""
            GH=GH or vault.get_password("PortfolioLab","github") or ""
        except Exception:
            if background: raise SystemExit("Windows credential store unavailable. Run setup_admin.bat.")
    if background and (not PASS or not GH): raise SystemExit("Setup required. Run setup_admin.bat.")
    if not PASS:
        while len(PASS)<10: PASS=getpass.getpass("Studio admin password (at least 10 characters, input hidden): ")
    if not GH: GH=getpass.getpass("Fine-grained GitHub token for portfolio_lab (input hidden): ").strip()
    if not GH: raise SystemExit("GitHub token is required.")
    print("Portfolio Lab Studio: "+ORIGIN)
    if not background: threading.Timer(1.5,lambda:webbrowser.open(ORIGIN)).start()
    uvicorn.run(app,host="127.0.0.1",port=8765,access_log=False)
