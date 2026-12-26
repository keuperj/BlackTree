"""Read pdfTeX SyncTeX word endpoints in top-left PDF points (72/inch)."""
import re


def source_boxes(data,files):
    tags={};page=0;last=0;boxes={};unit=1;mag=1000;ox=oy=0
    counts={f:d['text'].count('\n')+1 for f,d in files.items()}
    for row in data.decode(errors='replace').splitlines():
        if row.startswith('Input:'):
            _,tag,path=row.split(':',2);name=path.rsplit('/./',1)[-1].removeprefix('./')
            if name in counts: tags[tag]=name
        elif row.startswith(('Unit:','Magnification:','X Offset:','Y Offset:')):
            key,val=row.split(':');val=int(val)
            if key=='Unit': unit=val
            elif key=='Magnification': mag=val
            elif key=='X Offset': ox=val
            else: oy=val
        elif row.startswith('{') and row[1:].isdigit(): page=int(row[1:]);last=0
        elif row.startswith('}'): page=0
        elif page:
            m=re.match(r'([xgkh(])([0-9]+),(\d+)(?:,\d+)?:([-\d]+),([-\d]+)(?::([-\d]+))?',row)
            if not m: continue
            kind,tag,line,x,y,width=m.groups();x=int(x);y=int(y);line=int(line);f=tags.get(tag)
            scale=unit*mag/1000/65781.76
            if kind=='x' and f and 0<line<=counts[f]:
                left=min(x,max(last,x-int(220/scale)));key=(page,f,line,y)
                x1=(left+ox)*scale;x2=(x+ox)*scale
                if key in boxes: boxes[key][0]=min(boxes[key][0],x1);boxes[key][1]=max(boxes[key][1],x2)
                else: boxes[key]=[x1,x2,(y+oy)*scale]
            last=x+(int(width or 0) if kind=='h' else 0)
    return [[page,f,line,round(a,2),round(y-9,2),round(max(2,b-a),2),12] for (page,f,line,_),(a,b,y) in boxes.items()]