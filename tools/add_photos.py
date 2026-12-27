"""새 풀이 사진 넣기. 좌표는 모두 원본 사진 기준 %(왼쪽 위 0,0 / 오른쪽 아래 100,100)입니다.
  grid  원본 결과.png                         좌표를 읽을 눈금 그림
  book  쪽 원본                               아이가 푼 책 한 쪽
  note  원본 쪽[,쪽...]                       공책 한 장(여러 쪽에 연결), m1·m2·…는 그 단원의 책 쪽수 없는 공책
  reg   쪽 번호=x0,y0,x1,y1 ...               책 사진에서 문제를 누르는 칸
  crop  키 원본 x0,y0,x1,y1 틀린줄x0,y0,x1,y1 [book]   문제별 풀이 조각(뒤에 book이면 책에 쓴 답)
"""
import sys,os,json
from PIL import Image,ImageOps,ImageDraw,ImageFont
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))+'/'
op=lambda f:ImageOps.exif_transpose(Image.open(f)).convert('RGB')
J=lambda f:json.load(open(R+f,encoding='utf8'))
def W(f,o): json.dump(o,open(R+f,'w',encoding='utf8'),ensure_ascii=False)
box=lambda s:[float(v) for v in s.split(',')]
def save(m,name,w,q):
    if m.width>w: m=m.resize((w,round(m.height*w/m.width)))
    m.save(R+'img/'+name,quality=q);return [name,m.width,m.height]
def nxt(pre):
    n=[int(f[len(pre):-4]) for f in os.listdir(R+'img') if f.startswith(pre) and f[len(pre):-4].isdigit()]
    return f'{pre}{max(n,default=0)+1:02d}.jpg'
def main(a):
    c=a[0]
    if c=='grid':
        m=op(a[1]);m=m.resize((1000,round(m.height*1000/m.width)));s=Image.new('RGB',(1040,m.height+24),'white');s.paste(m,(40,24));d=ImageDraw.Draw(s);F=ImageFont.load_default(18)
        for i in range(20):
            y=24+m.height*i//20;d.line([30,y,1040,y],fill=(120,180,255));d.text((0,y-9),str(i*5),fill='red',font=F)
            x=40+i*50;d.line([x,24,x,s.height],fill=(190,215,255));d.text((x-8,2),str(i*5),fill='red',font=F)
        s.save(a[2]);return
    if c=='crop':
        k,b,w=a[1],box(a[3]),box(a[4]);m=op(a[2]);P=J('photos.json')
        r=save(m.crop([round(v*(m.width if i%2==0 else m.height)/100) for i,v in enumerate(b)]),P[k]['f'] if k in P else nxt('p'),900,80)
        X,Y=b[2]-b[0],b[3]-b[1];s=[(w[0]-b[0])/X,(w[1]-b[1])/Y,(w[2]-w[0])/X,(w[3]-w[1])/Y]
        assert all(0<=v<=1 for v in s) and s[0]+s[2]<=1.001 and s[1]+s[3]<=1.001,'틀린 줄이 자른 조각 밖에 있어요'
        P[k]=dict(f=r[0],w=r[1],h=r[2],s=[round(v,4) for v in s],pg=int(len(a)>5 and a[5]=='book'));W('photos.json',P);print(k,P[k]);return
    B=J('book.json')
    if c=='book':
        p=a[1];B['kid'][p]=save(op(a[2]),f'book{p}.jpg',1200,74);q=R+f'pages/p{int(p):03d}.jpg'
        
        if os.path.exists(q): B['key'][p]=save(op(q),f'key{p}.jpg',1200,90)
        else: m=op(a[2]);m.resize((1000,round(m.height*1000/m.width))).save(q,quality=80);print('깨끗한 책 사진이 없어 푼 책 사진을 홈페이지 쪽 사진으로 썼어요(정답 책 버튼은 숨김)')
        B['note'].setdefault(p,[])
    elif c=='note':
        r=save(op(a[1]),nxt('note'),1200,74)
        for p in a[2].split(','): (B['mis'].extend([] for _ in range(int(p[1:])-len(B['mis']))) or B['mis'][int(p[1:])-1] if p[0]=='m' else B['note'].setdefault(p,[])).append(r)
        print(r[0])
    elif c=='reg':
        for t in a[2:]:
            n,v=t.split('=');v=box(v);B['reg'][f'{a[1]}-{n}']=[round(x/100,4) for x in(v[0],v[1],v[2]-v[0],v[3]-v[1])]
    else: raise SystemExit(__doc__)
    W('book.json',B)
if __name__=='__main__': main(sys.argv[1:]) if len(sys.argv)>1 else print(__doc__)
