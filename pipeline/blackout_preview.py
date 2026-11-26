"""Locked-camera lighting studies. Coordinates are registered to the selected 1024px masters."""
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageOps
from pipeline import storyboard
from pipeline.common.config import REPO_ROOT, load_settings
from pipeline.common.manifest import load
from pipeline.common.runlog import sha256_file
from pipeline.stages.radio_cut import build_srt
from pipeline.visual_review import OUT

ON_HASH="ae10d237231d573a5cb94ebc31eef58a935ac861690fa7c4a596ffdb4b78116d"
RETURN_HASH="a2981362456563e2654050d9c6722c2a1be6f35eb6a3c000d30ae5b0eb2d5f71"
CANDLE=(519,650)
PHONES=[[(287,622),(310,599),(319,599),(301,620)],[(413,604),(427,581),(443,576),(434,590)],[(682,579),(714,598),(718,605),(689,588)],[(748,599),(756,599),(767,618),(760,616)]]
TV=[(752,398),(982,360),(988,552),(942,552),(915,534),(909,499),(901,463),(883,440),(860,430),(841,430),(822,440),(807,452),(797,472),(786,445),(767,437),(752,437)]
OFF_SOURCES=[TV]

def with_router(im, powered):
    """Place the same wall-mounted router and shelf above the TV in both room views."""
    im=im.copy()
    d=ImageDraw.Draw(im)
    d.polygon([(865,354),(943,342),(953,345),(953,349),(865,363),(855,359)],fill=(64,60,49))
    d.line([(872,349),(871,327)], fill=(53,53,46),width=3)
    d.line([(932,340),(934,317)], fill=(47,48,42),width=3)
    d.polygon([(865,348),(927,338),(939,341),(875,352)],fill=(59,61,55))
    d.polygon([(875,352),(939,341),(939,349),(875,359)],fill=(31,34,30))
    d.polygon([(865,348),(875,352),(875,359),(865,355)],fill=(40,42,36))
    if powered:
        for x,y in [(882,354),(889,353),(896,352)]:
            d.ellipse((x-1,y-1,x+2,y+1),fill=(79,246,125))
    return im


def mask(size, polygons, feather=0):
    matte = Image.new("L", size)
    draw = ImageDraw.Draw(matte)
    for poly in polygons:
        draw.polygon(poly, fill=255)
    return matte.filter(ImageFilter.GaussianBlur(feather)) if feather else matte

def power_states(path):
    if sha256_file(path) != ON_HASH:
        return path,path  # Unregistered variants can be reviewed as stills.
    with Image.open(path) as source:
        on = source.convert("RGB")
    # Practical indicators must read even in the scaled review encode.
    on = with_router(on,True)
    phones = mask(on.size,PHONES,0.65)
    dark = ImageOps.colorize(ImageOps.grayscale(on), (2,4,9), (32,41,55))
    spill = mask(on.size,PHONES,19).point(lambda v:min(160,v*8))
    dark = Image.composite(on,dark,ImageChops.lighter(phones,spill))
    # Turn off indicator emission as well as global illumination.
    off_router=ImageOps.colorize(ImageOps.grayscale(with_router(on,False)),(2,4,9),(32,41,55))
    dark.paste(off_router.crop((853,313,958,365)), (853,313))
    dark = Image.composite(Image.new("RGB",on.size,(6,9,13)),dark,mask(on.size,OFF_SOURCES,1.25))
    before, after = OUT/"shot01_power_on.png", OUT/"shot02_power_off.png"
    on.save(before)
    dark.save(after)
    return before,after

def return_states(path):
    if sha256_file(path) != RETURN_HASH:
        return path,path  # Keep new review layouts intact until masks are registered.
    with Image.open(path) as source:
        on = source.convert("RGB")
    from pipeline.candle import register
    plates = load(OUT/"manifest.json")["items"]
    if "shot_04" in plates:
        on = register(on, "shot_08", REPO_ROOT/plates["shot_04"]["path"])
    # Candle falloff and a dim existing flame are visible before the mains returns.
    small = Image.new("L",(128,128))
    from math import exp
    cx,cy = CANDLE
    small.putdata([int(14+172*exp(-(((x-cx/8)/30)**2+((y-cy/8)/23)**2)))
                   for y in range(128) for x in range(128)])
    warm = Image.merge("RGB",tuple(ch.point(lambda v,k=k:int(v*k)) for ch,k in zip(on.split(),(1,.77,.50))))
    dark = Image.composite(warm,Image.new("RGB",on.size),small.resize(on.size,Image.Resampling.BICUBIC))
    glow=Image.new("L",on.size)
    ImageDraw.Draw(glow).ellipse((cx-6,cy-12,cx+6,cy+10),fill=255)
    dark=Image.composite(on,dark,glow.filter(ImageFilter.GaussianBlur(2)))
    before = OUT/"shot08_before_return.png"
    dark.save(before)
    normal=OUT/"shot08_power_restored.png"
    with_router(on,True).save(normal)
    return before,normal

def clip(first, second, start, end, switch, title, mix, timing):
    relative = OUT.relative_to(REPO_ROOT)
    subs = relative/(title+".srt")
    # Same production subtitle segmentation; move its clock by the audio excerpt offset.
    rows = [dict(r,narration_start_s=r["narration_start_s"]-start)
            for r in timing["shots"] if start <= r["narration_start_s"] < end]
    (REPO_ROOT/subs).write_text(build_srt(storyboard.load(),{"shots":rows},42),encoding="utf8")
    vf = (f"[0:v][1:v]overlay=enable='gte(t,{switch-start:.4f})',scale=720:720,"
          f"subtitles=filename='{subs.as_posix()}':force_style='FontName=Arial,FontSize=12,MarginV=12,Outline=1.2'[v]")
    subprocess.run([load_settings().ffmpeg_path,"-v","error","-y","-loop","1","-framerate","30","-i",str(first),
                    "-loop","1","-framerate","30","-i",str(second),"-ss",str(start),"-i",str(mix),
                    "-filter_complex",vf,"-map","[v]","-map","2:a","-t",str(round(end-start,3)),
                    "-c:a","aac","-b:a","192k","-c:v","libx264","-crf","17","-pix_fmt","yuv420p",
                    "-movflags","+faststart",str(OUT/(title+".mp4"))],cwd=REPO_ROOT,check=True)

def main():
    items=load(OUT/"manifest.json")["items"]
    mix=load(REPO_ROOT/"outputs/final/manifest.json")["items"]["mix"]
    sound=REPO_ROOT/mix["path"]
    if sha256_file(sound)!=mix["sha256"]:
        raise ValueError("Production mix hash mismatch")
    timing=json.loads((REPO_ROOT/"outputs/timing/timing.json").read_text())
    before,after=power_states(REPO_ROOT/items["shot_01"]["path"])
    clip(before,after,0,timing["shots"][2]["start_s"],mix["sfx_s"]["hum_end/click"],"shot02_blackout_preview",sound,timing)
    dim,normal=return_states(REPO_ROOT/items["shot_08"]["path"])
    # Technical pre-roll exposes the same composition before the switch at 72.5s.
    clip(dim,normal,timing["shots"][7]["start_s"]-1,timing["end_card_start_s"],mix["sfx_s"]["switch"],"shot08_return_preview",sound,timing)

if __name__=="__main__":
    main()
