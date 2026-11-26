"""Finish review plates from generated actors, synthetic room, and non-personal inserts."""
from pathlib import Path
import textwrap
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pipeline.common import manifest
from pipeline.common.config import REPO_ROOT
from pipeline.common.runlog import sha256_file
from pipeline.visual_review import OUT, SUMMARY, candle_grade

def sheets(items):
    font=ImageFont.truetype("arial.ttf",17)
    raw=manifest.load(OUT/"manifest.json")["items"]
    if "fictional_mother" in raw and "fictional_cast" in raw:
        sheet=Image.new("RGB",(1100,260),"#191b1c")
        draw=ImageDraw.Draw(sheet)
        with Image.open(REPO_ROOT/raw["fictional_mother"]["path"]) as mom, Image.open(REPO_ROOT/raw["fictional_cast"]["path"]) as cast:
            w,h=cast.size
            tiles=[mom]+[cast.crop((x*w//2,y*h//2,(x+1)*w//2,(y+1)*h//2)) for y in range(2) for x in range(2)]
            for i,(im,name) in enumerate(zip(tiles,["Mother","Father","Son • 27","Older daughter • 29","Younger daughter • 19"])):
                sheet.paste(ImageOps.fit(im,(210,210)),(i*220+5,5))
                draw.text((i*220+8,224),name,font=font,fill="white")
        sheet.save(OUT/"fictional_family_reference.jpg",quality=95)
    if len(items)!=8:
        return
    sheet=Image.new("RGB",(1120,730),"#191b1c")
    draw=ImageDraw.Draw(sheet)
    for i,(sid,entry) in enumerate(sorted(items.items())):
        x,y=i%4*280,i//4*365
        with Image.open(REPO_ROOT/entry["path"]) as im:
            sheet.paste(ImageOps.fit(im,(272,272)),(x+4,y+4))
        draw.text((x+8,y+281),sid.upper(),fill="#ffcc83",font=font)
        draw.multiline_text((x+8,y+304),textwrap.fill(SUMMARY[i],28),font=font,fill="white")
    sheet.save(OUT/"contact_sheet.jpg",quality=94)

def finish(frames,man,required,only):
    from pipeline.blackout_preview import power_states,return_states
    from pipeline.candle import register,wax_closeup
    if "shot_02" in required or "shot_01" in required:
        on,off=power_states(frames["shot_01"])
        frames.update(shot_01=on,shot_02=off)
    if "shot_08" in frames:
        _,frames["shot_08"]=return_states(frames["shot_08"])
    for sid in ("shot_05","shot_06","shot_07"):
        if sid not in frames:
            continue
        path=frames[sid]
        with Image.open(path) as source:
            im=source.convert("RGB")
        if sid=="shot_07":
            im=wax_closeup(im)
        else:
            master=man["items"].get("shot_04")
            if master:
                im=register(im,sid,REPO_ROOT/master["path"])
        dst=path.with_name(path.stem+"_fictional_finish.png")
        im.save(dst)
        frames[sid]=candle_grade(dst) if sid=="shot_06" else dst
    review=manifest.load(OUT/"review_frames.json")
    for sid,path in frames.items():
        review["items"][sid]={"path":path.relative_to(REPO_ROOT).as_posix(),"sha256":sha256_file(path)}
    review["status"]="fictional cast awaiting creator review"
    manifest.save(OUT/"review_frames.json",review)
    sheets(review["items"])
    return frames
