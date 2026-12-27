"""Print helpers. All y positions below are measured from the top in points."""
import os
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

fonts=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
for name,win,linux in [('R','segoeui','DejaVuSans'),('B','segoeuib','DejaVuSans-Bold'),('M','consola','DejaVuSansMono')]:
    path=fonts/(win+'.ttf')
    if not path.exists():
        path=Path('/usr/share/fonts/truetype/dejavu')/(linux+'.ttf')
    pdfmetrics.registerFont(TTFont(name,str(path)))

W,H=612,852
L,R=42,570
N='#132B46'
T='#046C65'
INK='#1B314A'
MUT='#4F647A'
CORAL='#B44233'
LIGHT='#EDF3F7'
MINT='#E5F6F1'
WHITE='#FFFFFF'
RULE='#D7E1EB'


def width(s,sz=10,font='R'):
    return pdfmetrics.stringWidth(str(s),font,sz)


def wrap(s,limit,sz,font):
    lines=[]
    for line in s.splitlines():
        current=''
        for word in line.split(' '):
            if width(current+' '+word,sz,font)>limit and current:
                lines.append(current)
                current=''
            while width(word,sz,font)>limit:
                n=int(len(word)*limit/width(word,sz,font))
                while width(word[:n],sz,font)>limit:
                    n-=1
                lines.append(word[:n])
                word=word[n:]
            current=(current+' '+word) if current else word
        lines.append(current)
    return lines


class Book:
    def __init__(self,path,title,private=False):
        Path(path).parent.mkdir(exist_ok=True,parents=True)
        self.c=Canvas(str(path),pagesize=(W,H),invariant=1)
        self.c.setAuthor('Bhuvankumar Patri')
        self.c.setTitle(title)
        self.private=private
        self.p=0

    def rect(self,x,y,w,h,fill,r=0):
        self.c.setFillColor(HexColor(fill))
        self.c.roundRect(x,H-y-h,w,h,r,fill=1,stroke=0)

    def text(self,x,y,s,sz=10,font='R',color=INK,right=False):
        s=str(s)
        x=x-width(s,sz,font) if right else x
        assert x>=15 and x+width(s,sz,font)<=W-15,(self.p,x,y,s)
        self.c.setFillColor(HexColor(color))
        self.c.setFont(font,sz)
        self.c.drawString(x,H-y,s)

    def para(self,y,s,sz=11,lead=16,x=L,w=528,color=INK,font='R'):
        for line in wrap(s,w,sz,font):
            self.text(x,y,line,sz,font,color)
            y+=lead
        return y

    def page(self,part,title,subtitle=''):
        if self.p:
            self.c.showPage()
        self.p+=1
        self.c.bookmarkPage('p'+str(self.p))
        self.c.addOutlineEntry(title,'p'+str(self.p))
        self.rect(L,29,23,23,N,7)
        self.c.setFillColor(HexColor('#87E1CC'))
        self.c.circle(L+11,H-40.5,7,fill=1,stroke=0)
        self.c.setFillColor(HexColor(N))
        self.c.circle(L+14,H-38,6,fill=1,stroke=0)
        self.text(74,44,'ZIPPTO'+'    /    NIGHT OWL',10,'B',N)
        self.text(R,44,part.upper(),9,'B',T,True)
        self.rect(L,64,528,1,RULE)
        size=min(25,525/width(title,1,'B'))
        self.text(L,101,title,size,'B',N)
        if subtitle:
            end=self.para(124,subtitle,10.7,15,color=MUT)
            assert end<=157,(self.p,end)
        self.rect(L,803,528,1,RULE)
        foot='Private review copy    /    Interview preparation' if self.private else 'Bhuvankumar Patri    /    India AI Open     •     Data Analyst, Build'
        self.text(L,822,foot,8.6,'R',MUT)
        self.text(R,822,f'ZIPPTO    /    {self.p:02}',8.6,'B',T,True)

    def heading(self,y,s):
        self.text(L,y,s,14,'B',N)

    def note(self,y,title,body,h=84):
        self.rect(L,y,528,h,MINT,9)
        self.text(L+15,y+22,title,11,'B',T)
        end=self.para(y+40,body,10.3,14,L+15,496,INK)
        assert end-10<=y+h,(self.p,title,end,y+h)

    def table(self,y,headers,rows,cols,rh=26,sz=10,em=(),left=(0,)):
        assert sum(cols)==528
        for i,row in enumerate([headers]+rows):
            highlight=i in em
            self.rect(L,y,528,rh,N if i==0 else MINT if highlight else LIGHT if i%2 else WHITE)
            x=L
            for j,(s,col) in enumerate(zip(row,cols,strict=True)):
                f='B' if (i==0 or highlight) else 'R'
                color=WHITE if i==0 else (T if highlight else INK)
                align=j not in left
                fs=min(sz if i else sz-.4,(col-13)/max(.01,width(str(s),1,f)))
                assert fs>=7.35,(self.p,s,fs)
                self.text(x+col-7 if align else x+7,y+rh/2+fs*.35,s,fs,f,color,align)
                x+=col
            y+=rh
        self.rect(L,y,528,.7,RULE)
        return y

    def stats(self,y,items):
        self.rect(L,y,528,77,N,10)
        w=528/len(items)
        for i,(number,label) in enumerate(items):
            x=L+16+i*w
            if i:
                self.rect(x-16,y+14,1,49,'#3D5470')
            self.text(x,y+34,number,18,'B',WHITE)
            self.text(x,y+55,label,9,'R','#B7E6DF')

    def save(self):
        self.c.save()

