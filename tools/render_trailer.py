"""Optional media authoring tool: Pillow, ImageMagick, Liberation fonts, FFmpeg.

Run python tools/render_trailer.py. Set FFMPEG to override the encoder path.
The site build uses the finished MP4/poster and needs none of these tools.
"""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'docs/assets'
SIZE = (1280, 720)
FPS = 24
SHOTS = [
    ('THE SHARED DRAFT', ['One paper.', 'Many authors.'], ['A LaTeX workspace for people', 'and their agents.'], 'workspace', (0, 0, 1500, 920), 4),
    ('WRITE / COMPILE', ['From source', 'to page.'], ['Edit the experiment. Compile the PDF.', 'Jump between the two.'], 'workspace', (660, 45, 1500, 835), 5),
    ('INSPECT / ATTRIBUTE', ['Who wrote', 'this line?'], ['Inspect a passage to see its author', 'and declared human contribution.'], 'provenance', (0, 0, 639, 615), 6),
    ('COMMENT / REVIEW', ['Keep the note', 'with the text.'], ['Anchor a question to a passage.', 'The note follows the edit.'], 'comments', (0, 0, 297, 420), 6),
    ('SELF-HOST BLACKTREE', ['Your paper.', 'Your server.'], ['Bring your coauthors. Connect an agent.', 'Keep the history in Git.'], None, None, 5),
]


@lru_cache(None)
def font(size, face):
    path = subprocess.check_output(['fc-match', '-f', '%{file}', 'Liberation '+face], text=True)
    return ImageFont.truetype(path, size)


def logo():
    data = subprocess.check_output(['convert', str(ROOT/'blacktree/static/BackTree-on-white.svg'), '-resize', '250x250', 'png:-'])
    return Image.open(BytesIO(data)).convert('RGB')


def render():
    tree = logo(); banner = ImageOps.invert(tree).resize((48,48), Image.Resampling.LANCZOS)
    encoder = os.environ.get('FFMPEG', 'ffmpeg')
    cmd = [encoder,'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r',str(FPS),'-i','-',
           '-an','-c:v','libx264','-preset','fast','-threads','3','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(ASSETS/'blacktree-film.mp4')]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        previous = None
        for i,(tag,title,caption,name,box,seconds) in enumerate(SHOTS):
            base = Image.new('RGB', SIZE, 'white');d = ImageDraw.Draw(base)
            d.rectangle((0,0,1280,65),fill='black');base.paste(banner,(40,8))
            def text(x,y,value,size=26,face='Sans',color='black'):
                d.text((x,y),value,font=font(size,face),fill=color)
            text(100,10,'BlackTree',36,'Serif','white');text(1000,22,'A WORKSPACE FILM',20,'Sans','white')
            text(52,163,f'0{i+1}   /   '+tag,21);d.line((52,205,474,205),fill='black',width=2)
            for k,line in enumerate(title):text(52,234+76*k,line,72,'Serif')
            for k,line in enumerate(caption):text(54,447+38*k,line,25)
            text(52,648,'BLACKTREE   /   COLLABORATIVE LATEX',17)
            if name:
                source=Image.open(ASSETS/(name+'.webp')).convert('RGB').crop(box)
            else:
                base.paste(tree,(779,172));text(728,457,'Get BlackTree',55,'Serif');text(676,545,'keuperj.github.io/BlackTree/',30)
            for j in range(seconds*FPS):
                frame=base.copy();fd=ImageDraw.Draw(frame);t=j/(seconds*FPS-1)
                if name:
                    w,h=source.size;z=1+.07*t;cw,ch=w/z,h/z;left=(w-cw)*.55;top=(h-ch)*.24
                    view=source.crop((left,top,left+cw,top+ch));view.thumbnail((694,499),Image.Resampling.LANCZOS)
                    x=900-view.width//2;y=363-view.height//2
                    fd.rectangle((x-2,y-2,x+view.width+1,y+view.height+1),fill='#222');frame.paste(view,(x,y))
                for n in range(len(SHOTS)):
                    x=947+54*n;fd.rectangle((x,662,x+44,666),fill='#d4d4d4')
                    if n<=i:fd.rectangle((x,662,x+int(44*(1 if n<i else t)),666),fill='black')
                if i==0 and j==FPS:frame.save(ASSETS/'blacktree-film-poster.webp',quality=92)
                output=Image.blend(previous,frame,(j+1)/8) if previous and j<8 else frame
                proc.stdin.write(output.tobytes())
            previous=frame
        proc.stdin.close()
        if proc.wait():raise SystemExit('Video encoding failed')
    subprocess.run([encoder, '-v', 'error', '-y', '-i', str(ASSETS/'blacktree-film.mp4'),
                    '-an', '-c:v', 'libvpx-vp9', '-b:v', '0', '-crf', '33', '-row-mt', '1',
                    '-threads', '4', '-cpu-used', '5', str(ASSETS/'blacktree-film.webm')], check=True)
    make_gif(encoder)


def make_gif(encoder):
    # A shared palette and no dithering keep the static type and backgrounds stable.
    filters = ('fps=6,scale=800:450:flags=lanczos,split[a][b];'
               '[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=none:diff_mode=rectangle')
    subprocess.run([encoder, '-v', 'error', '-y', '-i', str(ASSETS/'blacktree-film.mp4'),
                    '-filter_complex', filters, '-loop', '0', str(ASSETS/'blacktree-film.gif')], check=True)


if __name__=='__main__':render()
