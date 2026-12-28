"""Makes every Almirah picture in this folder: uv run --no-project --with resvg-py python brand/make.py
The logo and lettering are drawn here, so there is no font or picture of anybody else's in them."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
INDIGO,MARIGOLD,PALE,WHITE="#1f2f7a","#ffc53d","#e4e9f7","#ffffff"
# a steel almirah, 64 x 64: two doors, a handle, a mirror and feet
CUPBOARD="M13 4h17.5v50H20v6h-7v-6a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4zM33.5 4H51a4 4 0 0 1 4 4v42a4 4 0 0 1-4 4v6h-7v-6H33.5zM23 23v13h3.5V23zM39.5 12v30h10V12z"
HANDLE="M23 23h3.5v13H23z"
# "almirah", 278 x 76: one pen, 9.5 wide
LETTERS=("M39.25 26V70M4.75 48a17.25 17.25 0 1 0 34.5 0a17.25 17.25 0 1 0-34.5 0M57.75 6V70M76.25 26V70M76.25 43.25a12.5 12.5 0 0 1 25 0V70"
 "M101.25 43.25a12.5 12.5 0 0 1 25 0V70M144.75 26V70M144.75 8V18M163.25 26V70M163.25 43.25a12.5 12.5 0 0 1 12.5-12.5h4.5"
 "M225 26V70M190.500 48a17.25 17.25 0 1 0 34.5 0a17.25 17.25 0 1 0-34.5 0M243.5 6V70M243.5 45.25a14.5 14.5 0 0 1 29 0V70")
def logo(x,y,size,color,handle=""):
    return f'<g transform="translate({x} {y}) scale({size/64})"><path fill="{color}" fill-rule="evenodd" d="{CUPBOARD}"/>'+(f'<path fill="{handle}" d="{HANDLE}"/>' if handle else "")+"</g>"
def name(x,y,height,color):
    return f'<path transform="translate({x} {y}) scale({height/76})" fill="none" stroke="{color}" stroke-width="9.5" d="{LETTERS}"/>'
def text(x,y,size,color,words,weight=400): return f'<text x="{x}" y="{y}" font-family="Helvetica Neue, Arial, sans-serif" font-size="{size}" font-weight="{weight}" fill="{color}">{words}</text>'
def svg(w,h,inside): return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Almirah">{inside}</svg>\n'
def bubble(x,y,w,h,fill): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="{fill}"/>'
def card(w,h):   # what a family member sees: ask, and the paper arrives. Made up.
    x,t=w-440,(h-330)//2
    return svg(w,h,f'<rect width="{w}" height="{h}" fill="{INDIGO}"/>'+logo(57,h/2-164,104,MARIGOLD)+name(181,h/2-154,84,WHITE)
      +text(72,h/2+18,40,WHITE,"Your family’s documents,",500)+text(72,h/2+68,40,WHITE,"one message away.",500)+text(72,h/2+126,24,"#c3cdf2","Locked at home. No cloud AI ever reads them.")
      +bubble(x+64,t,276,68,MARIGOLD)+text(x+88,t+44,26,INDIGO,"dad’s car insurance")
      +bubble(x,t+92,340,238,WHITE)+f'<rect x="{x+16}" y="{t+108}" width="308" height="142" rx="8" fill="{PALE}"/>'
      +"".join(f'<rect x="{x+44}" y="{t+134+i*24}" width="{n}" height="8" rx="4" fill="#9fafe0"/>' for i,n in enumerate((120,210,180,140)))
      +text(x+24,t+286,24,INDIGO,"Car insurance.pdf",500)+text(x+24,t+314,18,"#4d5785","For Dad"))
FILES={"logo.svg":svg(64,64,logo(0,0,64,INDIGO,MARIGOLD)),
 "header-light.svg":svg(390,84,logo(0,2,80,INDIGO,MARIGOLD)+name(96,4,76,INDIGO)),
 "header-dark.svg":svg(390,84,logo(0,2,80,MARIGOLD)+name(96,4,76,WHITE)),
 "whatsapp-picture.svg":svg(640,640,f'<rect width="640" height="640" fill="{INDIGO}"/>'+logo(160,160,320,MARIGOLD)),
 "linkedin.svg":card(1200,627),"github-preview.svg":card(1280,640)}
if __name__=="__main__":
    import resvg_py
    for f,s in FILES.items():
        if f.startswith(("logo","header")): (HERE/f).write_text(s)
        else: (HERE/f.replace(".svg",".png")).write_bytes(bytes(resvg_py.svg_to_bytes(svg_string=s,font_dirs=["/System/Library/Fonts","/usr/share/fonts"])))
