"""Match the white pillar and porcelain saucer to Shot 04, in plate coordinates."""
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from .common.runlog import sha256_file

MASTER = "4f961993e4e788f8360d9b2750808a47513f1badcb837d48be6544d60117a5c3"
PLACEMENT = {"shot_05": (273,374,117,1.0), "shot_06": (539,653,46,.99), "shot_08": (520,658,47,.98)}
WAX=[(438,759),(440,751),(452,747),(482,744),(511,744),(548,746),(565,751),(568,758),(567,942),(552,951),(483,952),(438,945)]
SAUCER=[(341,922),(348,912),(373,901),(415,895),(451,890),(560,890),(600,896),(633,903),(654,913),(660,922),(654,935),(632,949),(596,967),(558,977),(502,980),(456,977),(417,971),(375,950),(346,934)]

def register(frame, shot, master):
    if sha256_file(master) != MASTER:
        return frame  # New synthetic layout requires fresh prop registration.
    cx, top, width, burn = PLACEMENT[shot]
    with Image.open(master) as src:
        prop=src.convert("RGB")
    mask=Image.new("L",prop.size)
    draw=ImageDraw.Draw(mask)
    if shot != "shot_05":
        draw.polygon(SAUCER,fill=255)
    draw.polygon(WAX,fill=255)
    # The serving shot already has a saucer and a foreground hand crossing the wax.
    bounds=(340,743,662,981)
    size=(round(322*width/130), round(238*width/130*burn))
    prop=prop.crop(bounds).resize(size,Image.Resampling.LANCZOS)
    alpha=mask.crop(bounds).resize(size,Image.Resampling.LANCZOS)
    if shot=="shot_08":
        prop=ImageOps.colorize(ImageOps.grayscale(prop),(51,49,45),(250,246,232))
    elif shot=="shot_06":
        prop=Image.merge("RGB",tuple(ch.point(lambda v,g=g:round(v*g)) for ch,g in zip(prop.split(),(.87,.66,.47))))
    x=cx-round((502-340)*width/130)
    out=frame.copy()
    out.paste(prop,(x,top),alpha)
    if shot=="shot_05":
        hand=Image.new("L",frame.size)
        ImageDraw.Draw(hand).polygon([(216,604),(233,583),(262,571),(295,554),(318,550),
                                     (343,553),(364,562),(370,627),(207,639)],fill=255)
        out=Image.composite(frame,out,hand.filter(ImageFilter.GaussianBlur(1)))
    return out

def wax_closeup(frame):
    # Anchor the foot and saucer. Extend the wax up into the black negative space.
    # Retain this plate's real drip, wick, and flame rather than inventing new detail.
    top,foot=435,766
    new_top=foot-round(286*1.59)
    delta=top-new_top
    out=frame.copy()
    out.paste(frame.crop((0,delta,1024,top)),(0,0))
    out.paste(frame.crop((0,top,1024,foot)).resize((1024,foot-new_top),Image.Resampling.LANCZOS),(0,new_top))
    return out
