"""오답 클리닉 점검: python3 tools/check_clinic.py
자료가 형식을 지키는지, 화면(clinic.html)이 승인된 모양 그대로인지, 브라우저에서 모든 문제가 열리는지 봅니다.
사용자가 화면 변경을 직접 요청해 고친 때에만: python3 tools/check_clinic.py --approve
"""
import json,os,sys,re,hashlib,glob,threading,functools,http.server
from PIL import Image
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))+'/';LOCK=R+'tools/clinic.lock'
J=lambda f:json.load(open(R+f,encoding='utf8'));E=[]
def ck(ok,m):
    if not ok:E.append(m)
sha=hashlib.sha256(open(R+'clinic.html','rb').read()).hexdigest()
if '--approve' in sys.argv: open(LOCK,'w').write(sha+'\n');print('지금 화면을 기준으로 정했어요.')
ck(open(LOCK).read().strip()==sha,'clinic.html이 승인된 화면과 달라요. 요청받은 변경이 아니면 git checkout clinic.html로 되돌리세요.')
D=J('clinic.json');A=J('analysis.json');P=J('photos.json');B=J('book.json');Q=J('pages.json')['pages'];RP=J('report.json')
C={c['key']:c for c in D['cases']};ALL={f"{p['page']}-{q['no']}" for p in Q for q in p['problems']}
ck(set(P)==set(C),f'사진이 없는 오답: {set(C)-set(P)} / 오답이 없는 사진: {set(P)-set(C)}')
ck(set(B['reg'])==ALL,f'누르는 칸이 없는 문제: {sorted(ALL-set(B["reg"]))[:9]}')
seen={i['k'] for t in RP['types'] for i in t['items']};ck(seen==ALL,f'정답률에 빠진 문제: {sorted(ALL-seen)[:9]}')
for k,c in C.items():
    ck(len(c['hints'])==2 and all(h['q'] and h['s'] for h in c['hints']),k+': 힌트 2개와 해결 방법')
    ck(len(c['twins'])==2,k+': 쌍둥이 2개');ck(any(x[0]=='!' for x in c['steps']),k+': 틀린 줄(!)');ck(c['why'] and c['do'] and c['fix'],k+': 이유·고칠 점·바른 풀이')
    a=A.get(c.get('rel') or k,{});ck(a.get('twin') and (c.get('hard') or a.get('applied')),k+': 유형 문제·조금 어려운 문제')
    h=P.get(k,{}).get('h',[]);ck(len(h)==2,k+': 힌트 자리 2곳(tools/marks.py)')
    for x in h:
        ck(0<len(x['n'])<=14,k+f': 메모는 14자까지 "{x["n"]}"');b=x['b'];ck(min(b)>=0 and b[2]>0 and b[3]>0 and b[0]+b[2]<=1.001 and b[1]+b[3]<=1.001,k+': 힌트 칸이 사진 밖')
    if len(h)==2: ck((h[0]['a'],h[0]['b'],h[0]['n'])!=(h[1]['a'],h[1]['b'],h[1]['n']),k+': 힌트 1과 2가 같아요')
use={p['f'] for p in P.values()}|{p['a']['f'] for p in P.values() if 'a' in p}|{x[0] for g in('kid','key') for x in B[g].values()}|{x[0] for g in(*B['note'].values(),*B['mis']) for x in g}
for f in use:
    if not os.path.exists(R+'img/'+f): E.append('사진 파일 없음 '+f)
    elif len(Image.open(R+'img/'+f).getexif()): E.append('촬영 정보가 남음 '+f)
print(f'자료: 문제 {len(ALL)} · 오답 {len(C)} · 사진 {len(use)}')
try: from playwright.sync_api import sync_playwright
except ImportError: sync_playwright=None;E.append('브라우저 점검을 못 했어요(playwright 없음)')
if sync_playwright:
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
    s=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(H,directory=R));threading.Thread(target=s.serve_forever,daemon=True).start()
    with sync_playwright() as p:
        x=sorted(glob.glob('/opt/pw-browsers/chromium-*/chrome-linux*/chrome'))
        try:b=p.chromium.launch()
        except Exception:b=p.chromium.launch(executable_path=x[-1])
        g=b.new_page(viewport=dict(width=390,height=844));g.on('pageerror',lambda e:E.append('화면 오류 '+str(e)));g.goto(f'http://127.0.0.1:{s.server_port}/clinic.html');g.wait_for_selector('.hs')
        E+=g.evaluate('''async()=>{const w=ms=>new Promise(r=>setTimeout(r,ms)),bad=[],D=await(await fetch('clinic.json')).json(),Q=await(await fetch('pages.json')).json(),C={},S=document.querySelector('#s');D.cases.forEach(c=>C[c.key]=c);
        for(const k of[...Q.pages.flatMap(p=>p.problems.map(q=>p.page+'-'+q.no)),...Object.keys(C).filter(k=>k[0]==='m')]){location.hash=k;await w(25);const c=C[k];if(/undefined|NaN|\\[\\[/.test(S.innerText))bad.push(k+': 빈 값');if(S.scrollWidth>390)bad.push(k+': 옆으로 넘침');if(S.querySelectorAll('.t').length!==(c?4:2))bad.push(k+': 연습 문제 수');if(!c)continue;
          if([...S.querySelectorAll('.tb button')].map(b=>b.textContent).join('|')!=='힌트 1|힌트 2|왜 틀렸나|나란히 보기')bad.push(k+': 버튼 4개');let pv='';
          for(const t of[0,1,2,3]){S.querySelector('.tb [data-tab="'+t+'"]').click();const f=S.querySelector('#pn .ph'),i=f&&f.querySelector('i');if(!i){bad.push(k+': 표시 없음 '+t);continue}await f.querySelector('img').decode().catch(()=>bad.push(k+': 사진 안 열림'));if(t<2){const n=f.querySelector('.nt'),z=f.querySelector('img').src+i.getAttribute('style')+n.textContent;if(z===pv)bad.push(k+': 힌트를 눌러도 그대로');pv=z;const q=n.getBoundingClientRect(),v=i.getBoundingClientRect(),r=f.getBoundingClientRect();if(q.right>r.right+2||q.left<r.left-2)bad.push(k+': 메모가 사진 밖');if(Math.min(q.bottom,v.bottom)-Math.max(q.top,v.top)>3&&Math.min(q.right,v.right)>Math.max(q.left,v.left))bad.push(k+': 메모가 칸을 가림');if(!S.querySelector('#pn .typ'))bad.push(k+': 내 풀이 과정')}}
          c.twins.forEach((t,i)=>{const f=S.querySelectorAll('.t form')[i];f.querySelector('input').value=t.a;f.requestSubmit();if(!f.nextElementSibling.textContent.includes('맞았'))bad.push(k+': 쌍둥이 채점')})}
        return bad}''');b.close()
    s.shutdown()
print('통과' if not E else '고칠 곳 %d\n- '%len(E)+'\n- '.join(E[:40]));sys.exit(bool(E))
