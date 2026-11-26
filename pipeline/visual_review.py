"""Generate the creator-review edition. All unapproved frames stay private."""
import argparse
import json
import math
import dataclasses
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import textwrap
from pipeline import storyboard
from pipeline.common import manifest
from pipeline.common.cache import canonical_hash
from pipeline.common.config import REPO_ROOT, load_settings, assert_model_allowed
from pipeline.common.media import validate_image
from pipeline.common.runlog import sha256_file, new_run_id, log_record, CACHE_HIT
from pipeline.stages.keyframes import _generate

OUT = REPO_ROOT / "private/generated/visual_review"
CAST = ("Four contemporary fictional Ethiopian/Habesha adults living in Addis Ababa. Casting board, four "
        "equal square chest-up photos in a 2x2 grid. Individual natural faces and everyday clothes. "
        "Upper left: father in his late fifties, deep brown complexion, softly hooded eyes, long cheek lines, "
        "short tight salt-and-pepper coils, olive cardigan. Upper right: son age 27, warm brown skin, broad cheeks, "
        "close tapered coily haircut, subtle moustache, navy shirt. Lower left: older daughter age 29, "
        "dark brown skin, high cheekbones, narrow chin, long neat twists, ochre blouse. Lower right: younger "
        "daughter age 19, medium brown skin, soft round cheeks, wide-set eyes and short springy curls, teal sweater. "
        "Gentle neutral expressions, consistent studio lighting, no costume or lettering.")
SUMMARY = ["Mother waits while four relatives scroll.", "TV and Wi-Fi die; phones glow.",
           "Mother rises, opens the drawer and strikes a match.", "She sets the candle on its saucer and lights it.",
           "Phones turn over; kolo comes out.", "Shadows dance as Mother tells stories.",
           "Melting wax; in darkness they see each other.", "Power returns. Conversation continues."]

def candle_grade(path):
    """Tighten the group composition and relight from the candle on the table."""
    graded = OUT / (path.stem + "_candle_v1.jpg")
    if graded.exists():
        return graded
    with Image.open(path) as source:
        width, height = source.size
        cropped = source.crop((width//16, height//8, width-width//16, height)).convert("RGB")
        warmth = Image.merge("RGB", tuple(channel.point(lambda v, k=k: min(255,round(v*k)))
                                  for channel,k in zip(cropped.split(),(1.17,.84,.59))))
        # A smooth radial falloff retains expressions and darkens the wall above the actors.
        matte = Image.new("L", (100,100))
        matte.putdata([int(36 + 195 * math.exp(-((x-51)**2/1500 + (y-65)**2/1000)))
                       for y in range(100) for x in range(100)])
        light = matte.resize(cropped.size,Image.Resampling.BICUBIC)
        Image.composite(warmth, Image.new("RGB",cropped.size), light).resize(
            source.size,Image.Resampling.LANCZOS).save(graded,quality=95)
    return graded

def run(only=None, *, raw=False):
    sb = storyboard.load()
    storyboard.validate(sb)
    settings = dataclasses.replace(load_settings(), max_attempts=1)
    model = settings.image_model
    assert_model_allowed(model, settings)
    run_id = new_run_id()
    man_path = OUT / "manifest.json"
    man = manifest.load(man_path)
    def make(item, prompt, seed, refs=()):
        key = canonical_hash([2, model, prompt, seed, 1024, [sha256_file(p) for p in refs]])
        entry = man["items"].get(item)
        if manifest.is_valid(entry, key, validate_image):
            path = REPO_ROOT / entry["path"]
            log_record(run_id=run_id, call_type=CACHE_HIT, stage="keyframes", operation=item,
                       model=model, provider="cloudflare", status="cache_hit", output_path=path,
                       output_sha256=entry["sha256"], counts_against_quota=False)
            return path
        candidate = OUT/(item+"_"+key[:12]+".jpg")
        if entry is None and candidate.exists():
            from pipeline.common.runlog import read_records
            digest=sha256_file(candidate)
            if any(r.get("output_sha256")==digest and r.get("status")=="success" and r.get("operation")==item for r in read_records()):
                validate_image(candidate)
                man["items"][item]=manifest.entry_for(candidate,key)
                manifest.save(man_path,man)
                return candidate
        result = _generate(item, prompt, seed, 1024, list(refs), OUT / (item+"_"+key[:12]),
                           settings, model, run_id, None)
        path = result["path"]
        man["items"][item] = manifest.entry_for(path, key, seed=seed)
        manifest.save(man_path, man)
        print(item, "generated", flush=True)
        return path

    shots = {s["id"]:s for s in sb["shots"]}
    required = set(shots) if only is None else {only}
    if required & {"shot_01","shot_02","shot_06"}:
        required.add("shot_08")
    if "shot_02" in required:
        required.add("shot_01")
    frames = {}
    if required & {"shot_01","shot_02","shot_04","shot_06","shot_08"}:
        mom = make("fictional_mother", sb["cast"]["mother"], 47111)
    if "shot_08" in required:
        cast = make("fictional_cast", CAST, 2003)
        env = sb["environment_reference"]
        room = make("room",env["prompt"],env["seed"])
        scene = shots["shot_08"]
        prompt = ("One cinematic photograph in the room from image 2. Seat EXACTLY FIVE different Ethiopian adults side by side in a shallow arc around the wooden coffee table. "
                  "Image 0 shows the invented mother wearing burgundy, seated on the left. The four different adults from image 1 are the other four people, retain their respective clothes. "
                  "All five faces clearly separated. Ceiling fixture visibly on. Family talking, TV right, curtains closed. "
                  "White pillar candle on a white porcelain saucer in the middle of the table, bowl of kolo on its right and a green-rimmed white cup on its left. "
                  + scene["visual"]["image_prompt"])
        layout = make("fictional_layout",prompt,scene["seed"],[mom,cast,room])
        prompt = ("Edit image 0, preserve its room, props and five seats. From left to right: mother in burgundy with short afro; "
                  "29-year-old woman with long twists in ochre; grey-haired father wearing olive; "
                  "19-year-old DAUGHTER in a bright TEAL SWEATER, short springy curls from bottom right of image 1; "
                  "27-year-old son in navy with close fade. Three women, two men. Replace the grey-shirted fourth figure with the young woman. "
                  "Exactly five. Coffee table with four face-down dark phones, candle on white saucer, kolo bowl, cup.")
        frames["shot_08"] = make("shot_08",prompt,scene["seed"],[layout,cast])
    for sid in sorted(required - {"shot_02","shot_08"}):
        shot = shots[sid]
        refs = []
        if sid in ("shot_01","shot_06"):
            refs = [frames["shot_08"]]
            prompt = ("Edit this fictional ensemble. Keep the five adults, seats, outfits, room, TV and ceiling fixture. "
                      + shot["visual"]["image_prompt"])
            if sid=="shot_01":
                prompt += " The four people to the right of Mother now look DOWN, each using their OWN individual phone. Separate their hands. Blue-white screens illuminate their faces. Mother alone looks up. Remove all food, cups and candles."
        elif sid=="shot_04":
            refs=[mom]
            prompt=("Side profile of the fictional woman from image 0, burgundy shawl, touching a match to the wick. "
                    "White pillar candle body about 1.6 times as tall as wide, resting on a shallow white saucer, coffee table bare otherwise. "
                    + shot["visual"]["image_prompt"])
        else:
            style = "Night interior, very tight cinematic photographic insert, dark negative space, no visible window or sofa."
            prompt = f"{shot['visual']['image_prompt']} {style} . One exposure. No collage."
        frames[sid]=make(sid,prompt,shot["seed"],refs)
    if raw:
        return frames
    from pipeline.fictional_finish import finish
    return finish(frames,man,required,only)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--shot", choices=[f"shot_{i:02d}" for i in range(1,9)])
    parser.add_argument("--raw",action="store_true")
    args=parser.parse_args()
    run(args.shot,raw=args.raw)
