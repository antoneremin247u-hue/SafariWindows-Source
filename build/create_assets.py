from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pathlib import Path
import math

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
ASSETS.mkdir(parents=True, exist_ok=True)

FONT_REG = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
FONT_BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

def rounded_mask(size, radius):
    m=Image.new('L',size,0)
    ImageDraw.Draw(m).rounded_rectangle((0,0,size[0]-1,size[1]-1),radius=radius,fill=255)
    return m

def make_icon(size=1024):
    im=Image.new('RGBA',(size,size),(0,0,0,0))
    # Rounded blue app tile with a deep gradient.
    grad=Image.new('RGBA',(size,size))
    px=grad.load()
    for y in range(size):
        t=y/(size-1)
        for x in range(size):
            radial=max(0,1-math.sqrt(((x-size*.28)/(size*.95))**2+((y-size*.16)/(size*.95))**2))
            r=int(9+18*t+radial*16)
            g=int(27+50*t+radial*65)
            b=int(55+92*t+radial*95)
            px[x,y]=(r,g,b,255)
    mask=rounded_mask((size,size),int(size*.23))
    im.paste(grad,(0,0),mask)
    d=ImageDraw.Draw(im,'RGBA')
    # Outer glass ring
    cx=cy=size/2
    r=size*.34
    d.ellipse((cx-r,cy-r,cx+r,cy+r),outline=(220,238,255,225),width=int(size*.022))
    d.ellipse((cx-r*.91,cy-r*.91,cx+r*.91,cy+r*.91),outline=(106,175,237,150),width=int(size*.008))
    # Cardinal ticks
    for angle in range(0,360,45):
        a=math.radians(angle)
        r1=r*.84; r2=r*.96
        x1=cx+math.sin(a)*r1; y1=cy-math.cos(a)*r1
        x2=cx+math.sin(a)*r2; y2=cy-math.cos(a)*r2
        d.line((x1,y1,x2,y2),fill=(218,237,255,210),width=max(2,int(size*.012)))
    # Compass needle, two opposing arms
    def point(angle, length):
        a=math.radians(angle)
        return (cx+math.sin(a)*length, cy-math.cos(a)*length)
    north=point(24,r*.72); south=point(204,r*.72)
    left=point(114,r*.13); right=point(294,r*.13)
    d.polygon([north,left,south,right],fill=(230,241,255,235))
    d.polygon([north,left,(cx,cy)],fill=(250,252,255,255))
    d.polygon([south,right,(cx,cy)],fill=(89,168,245,255))
    d.ellipse((cx-size*.045,cy-size*.045,cx+size*.045,cy+size*.045),fill=(245,249,255,255),outline=(29,83,138,255),width=int(size*.012))
    # Subtle upper highlight
    highlight=Image.new('RGBA',(size,size),(0,0,0,0))
    hd=ImageDraw.Draw(highlight)
    hd.arc((size*.13,size*.13,size*.87,size*.87),195,335,fill=(255,255,255,75),width=int(size*.012))
    im=Image.alpha_composite(im,highlight)
    return im

icon=make_icon(1024)
icon.resize((512,512),Image.Resampling.LANCZOS).save(ASSETS/'SafariWindows_icon.png')
icon.save(ASSETS/'SafariWindows.ico',format='ICO',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])

# Installer banner with the same brand language.
W,H=492,942
banner=Image.new('RGB',(W,H))
p=banner.load()
for y in range(H):
    t=y/(H-1)
    for x in range(W):
        radial=max(0,1-math.sqrt(((x-W*.46)/(W*.8))**2+((y-H*.29)/(H*.7))**2))
        p[x,y]=(int(8+5*t+8*radial),int(18+13*t+35*radial),int(36+21*t+64*radial))
# Ambient glow
layer=Image.new('RGBA',(W,H),(0,0,0,0))
d=ImageDraw.Draw(layer)
d.ellipse((45,75,455,485),fill=(37,117,196,46))
layer=layer.filter(ImageFilter.GaussianBlur(70))
banner=Image.alpha_composite(banner.convert('RGBA'),layer)
# Logo, scaled and shadowed
logo=icon.resize((248,248),Image.Resampling.LANCZOS)
shadow=Image.new('RGBA',(W,H),(0,0,0,0))
shadow.alpha_composite(Image.new('RGBA',(248,248),(0,0,0,90)),(122,173))
shadow=shadow.filter(ImageFilter.GaussianBlur(24))
banner=Image.alpha_composite(banner,shadow)
banner.alpha_composite(logo,(122,150))
d=ImageDraw.Draw(banner)
# Thin decorative rules and text
d.rounded_rectangle((72,470,420,472),radius=1,fill=(125,184,235,105))
for i in range(5):
    x=95+i*75
    d.ellipse((x,532,x+4,536),fill=(125,184,235,150))
headline=font(FONT_BOLD,39)
sub=font(FONT_REG,22)
small=font(FONT_REG,17)
def centered(y,text,f,fill):
    box=d.textbbox((0,0),text,font=f)
    d.text(((W-(box[2]-box[0]))/2,y),text,font=f,fill=fill)
centered(590,'SAFARI',headline,(245,249,255,255))
centered(640,'WINDOWS',headline,(118,190,255,255))
centered(714,'A calmer way to browse',sub,(194,213,235,240))
# Bottom details
for y in [820,834,848]:
    d.line((140,y,352,y),fill=(107,149,194,55),width=1)
centered(883,'CLASSIC  •  PRIVATE  •  PERSONAL',small,(132,163,196,230))
banner.convert('RGB').save(ASSETS/'installer_banner.png',quality=95)

mark=icon.resize((256,256),Image.Resampling.LANCZOS)
mark.save(ASSETS/'installer_mark.png')
print('Assets created:')
for f in sorted(ASSETS.iterdir()):
    print(f.name, f.stat().st_size)
