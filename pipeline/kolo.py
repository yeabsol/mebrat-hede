"""Registered tabletop prop from the photographed Shot 05 review plate."""
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from pipeline.common.runlog import sha256_file

REFERENCE = "012b7722cf3bcb795bf4a1c365143697a588109c737a54a7c3f5b776e452fbac"
# Centre of each bowl base, measured relative to the candle base in its shot.
MARKS = {"shot_06": ((544,686),(77,21),112), "shot_08": ((524,739),(72,18),103)}

def place(frame, reference, shot):
    if sha256_file(reference) != REFERENCE:
        raise ValueError("Register the updated Shot 05 bowl before placing it.")
    # The server's thumb hides the right edge. Reflect the unobstructed half
    # of the shallow white bowl to reconstruct its rim, base and grain texture.
    with Image.open(reference) as source:
        half=source.convert("RGB").crop((506,375,674,566))
    bowl=Image.new("RGB",(336,191))
    bowl.paste(half,(0,0))
    bowl.paste(ImageOps.mirror(half),(168,0))
    left=[(168,2),(140,4),(102,8),(70,16),(42,27),(21,42),(6,57),(2,69),
          (5,85),(16,103),(34,123),(51,142),(70,158),(96,172),(128,183),(168,189)]
    mask=Image.new("L",bowl.size)
    ImageDraw.Draw(mask).polygon(left+[(335-x,y) for x,y in reversed(left)],fill=255)
    (cx,cy),(dx,dy),width=MARKS[shot]
    base=(cx+dx,cy+dy)
    height=round(width*.44)
    size=(width,height)
    bowl=bowl.resize(size,Image.Resampling.LANCZOS)
    gains=(.88,.61,.40) if shot=="shot_06" else (1.05,1.06,1.07)
    bowl=Image.merge("RGB",tuple(ch.point(lambda n,g=g:min(255,round(n*g))) for ch,g in zip(bowl.split(),gains)))
    alpha=mask.resize(size,Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(.35))
    x,y=base
    shadow=Image.new("L",frame.size)
    ImageDraw.Draw(shadow).ellipse((x-width*.38,y-8,x+width*.43,y+3),fill=137)
    result=Image.composite(Image.new("RGB",frame.size,(28,17,11)),frame,shadow.filter(ImageFilter.GaussianBlur(3)))
    result.paste(bowl,(x-width//2,y-height),alpha)
    # The green-rimmed cup enters with the bowl. Keep its mark on the other
    # side of the candle in both family wides, clear of the face-down phones.
    with Image.open(reference) as source:
        cup = source.convert("RGB").crop((800,554,1014,748))
    silhouette = Image.new("L",cup.size)
    outline = ImageDraw.Draw(silhouette)
    outline.polygon([(3,44),(6,29),(24,14),(48,7),(80,5),(108,10),(137,20),
                     (151,32),(157,49),(178,49),(197,55),(207,68),(207,89),
                     (198,108),(177,125),(145,141),(139,157),(126,174),
                     (98,185),(66,187),(41,179),(25,165),(14,141)],fill=255)
    outline.polygon([(155,70),(179,72),(185,78),(184,90),(175,103),(148,122)],fill=0)
    width = 56 if shot == "shot_06" else 51
    size = (width,round(width*.90))
    cup = cup.resize(size,Image.Resampling.LANCZOS)
    cup = Image.merge("RGB",tuple(ch.point(lambda v,g=g:min(255,round(v*g))) for ch,g in zip(cup.split(),gains)))
    x,y = (cx-round(width*1.6),cy+round(width*.75))
    contact = Image.new("L",frame.size)
    ImageDraw.Draw(contact).ellipse((x+3,y-4,x+width-7,y+1),fill=115)
    result = Image.composite(Image.new("RGB",frame.size,(30,20,15)),result,contact.filter(ImageFilter.GaussianBlur(2)))
    result.paste(cup,(x,y-size[1]),silhouette.resize(size,Image.Resampling.LANCZOS))
    return result


def preview_introduction():
    """Render only Shot 05, cutting from devices to the bowl on the Amharic serving cue."""
    import json
    from pipeline import storyboard
    from pipeline.blackout_preview import clip
    from pipeline.common.config import REPO_ROOT
    from pipeline.common.manifest import load
    from pipeline.visual_review import OUT
    board = storyboard.load()
    storyboard.validate(board)
    continuity = board["kolo_continuity"]
    shot_id = continuity["introduced_in"]
    shot = next(s for s in board["shots"] if s["id"] == shot_id)
    timing = json.loads((REPO_ROOT/"outputs/timing/timing.json").read_text("utf8"))
    row = next(r for r in timing["shots"] if r["id"] == shot_id)
    offset = continuity["offset_in_narration_s"]
    if continuity["spoken_cue_am"] not in shot["narration_am"] or not 0 <= offset < row["narration_duration_s"]:
        raise ValueError("Recheck the serving cue against the narration")
    ref = REPO_ROOT/load(OUT/"review_frames.json")["items"][shot_id]["path"]
    mix = load(REPO_ROOT/"outputs/final/manifest.json")["items"]["mix"]
    sound = REPO_ROOT/mix["path"]
    if (sha256_file(REPO_ROOT/load(OUT/"manifest.json")["items"][shot_id]["path"]) != REFERENCE
            or sha256_file(ref) != load(OUT/"review_frames.json")["items"][shot_id]["sha256"]
            or sha256_file(sound) != mix["sha256"]):
        raise ValueError("Registered Shot 05 frame or mix changed")
    insert = OUT/"shot05_phones_insert.png"
    with Image.open(ref) as im:
        im.crop((14,509,503,998)).resize(im.size,Image.Resampling.LANCZOS).save(insert)
    clip(insert,ref,row["start_s"],row["start_s"]+row["duration_s"],
         row["narration_start_s"]+offset,"shot05_kolo_preview",sound,timing)

if __name__ == "__main__":
    preview_introduction()
