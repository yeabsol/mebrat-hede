"""One isolated, cached Colab I2V trial. No cloud inference endpoints."""
import argparse
import gc
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
from importlib.metadata import version
from datetime import datetime, timezone
from pathlib import Path

MODEL = "Lightricks/LTX-Video"
REV = "8984fa25007f376c1a299016d0957a37a2f797bb"

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--shot", default="shot_03")
    parser.add_argument("--board", type=Path, default=Path("storyboard.json"))
    parser.add_argument("--schema", type=Path, default=Path("storyboard.schema.json"))
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--frames", type=int, default=33)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--prompt")
    parser.add_argument("--out", type=Path, default=Path("motion-results"))
    args = parser.parse_args()
    from jsonschema import Draft202012Validator
    board = json.loads(args.board.read_text("utf8"))
    Draft202012Validator(json.loads(args.schema.read_text("utf8"))).validate(board)
    shot = next(s for s in board["shots"] if s["id"] == args.shot)
    if args.frames < 1 or (args.frames-1) % 8:
        parser.error("LTX frame count must be 8k + 1")
    seed = shot["seed"] if args.seed is None else args.seed
    params = dict(width=384, height=384, num_frames=args.frames, frame_rate=16,
                  num_inference_steps=30, guidance_scale=3.0, prompt=args.prompt or shot["motion"]["prompt"])
    key = dict(model=MODEL, revision=REV, params=params, seed=seed,
               frame_sha256=digest(args.image), runner_sha256=digest(Path(__file__)))
    token = hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()[:16]
    args.out.mkdir(parents=True, exist_ok=True)
    stem = args.out / (args.shot + "_" + token)
    video, metadata = stem.with_suffix(".mp4"), stem.with_suffix(".json")
    if metadata.exists() and video.exists() and json.loads(metadata.read_text())["output_sha256"] == digest(video):
        print("Cached", video)
        return
    start = time.monotonic()
    log = dict(**key, ts=datetime.now(timezone.utc).isoformat(), stage="shots",
               operation=args.shot, provider="colab_local", attempt=1, status="started")
    log_path = args.out / "motion_runs.jsonl"
    torch = None
    psutil = None
    def record(phase):
        log.update(phase=phase, ts=datetime.now(timezone.utc).isoformat(),
                   latency_s=round(time.monotonic()-start, 3),
                   disk_free_bytes=shutil.disk_usage(Path.cwd()).free)
        if psutil is not None:
            log.update(rss_bytes=psutil.Process().memory_info().rss,
                       ram_available_bytes=psutil.virtual_memory().available)
        if torch is not None and torch.cuda.is_initialized():
            log.update(cuda_free_bytes=torch.cuda.mem_get_info()[0],
                       cuda_allocated_bytes=torch.cuda.memory_allocated(),
                       peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                       peak_reserved_bytes=torch.cuda.max_memory_reserved())
        with log_path.open("a",encoding="utf8") as f:
            f.write(json.dumps(log) + "\n")
            f.flush()
            os.fsync(f.fileno())
        print(phase, {k:log[k] for k in ("latency_s","ram_available_bytes","cuda_free_bytes") if k in log},flush=True)
    record("startup")
    try:
        import psutil
        import torch
        import bitsandbytes as bnb
        from diffusers import (AutoencoderKLLTXVideo, BitsAndBytesConfig as VideoQuant,
                               FlowMatchEulerDiscreteScheduler, LTXImageToVideoPipeline,
                               LTXVideoTransformer3DModel)
        from diffusers.utils import export_to_video
        from transformers import BitsAndBytesConfig as TextQuant, T5EncoderModel, T5Tokenizer
        from huggingface_hub import snapshot_download
        from PIL import Image, ImageOps
        log["versions"] = {p:version(p) for p in ("torch","diffusers","transformers","accelerate","bitsandbytes","psutil")}
        log["python"] = sys.version
        log["cuda"] = torch.version.cuda
        log["gpu"] = torch.cuda.get_device_name()
        log["vram_bytes"] = torch.cuda.get_device_properties(0).total_memory
        log["ram_total_bytes"] = psutil.virtual_memory().total
        log["status"] = "progress"
        def component(name, cls, **kwargs):
            record("download " + name)
            snapshot = snapshot_download(MODEL, revision=REV, allow_patterns=[name+"/*"], max_workers=1)
            record("load " + name)
            obj = cls.from_pretrained(Path(snapshot)/name, local_files_only=True, **kwargs)
            if "quantization_config" in kwargs:
                layer_type = bnb.nn.Linear4bit if name=="text_encoder" else bnb.nn.Linear8bitLt
                layers = [m for m in obj.modules() if isinstance(m, layer_type)]
                if not layers or any(m.weight.device.type != "cuda" for m in layers):
                    raise RuntimeError("Missing CUDA quantized layers in " + name)
                config = getattr(obj.config, "quantization_config", None) or kwargs["quantization_config"]
                log[name] = dict(config=config.to_dict() if hasattr(config,"to_dict") else config,
                                 layer_class=layer_type.__name__,
                                 quantized_layers=len(layers), device=str(layers[0].weight.device))
            record("loaded " + name)
            return obj
        opts = dict(torch_dtype=torch.float16, low_cpu_mem_usage=True, device_map={"":0})
        tokenizer = component("tokenizer", T5Tokenizer)
        encoder = component("text_encoder", T5EncoderModel, **opts, quantization_config=TextQuant(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True))
        text_pipe = LTXImageToVideoPipeline(scheduler=None, vae=None, transformer=None,
                                            tokenizer=tokenizer, text_encoder=encoder)
        record("encode prompt")
        with torch.inference_mode():
            embeddings = text_pipe.encode_prompt(prompt=params["prompt"], device=torch.device("cuda:0"),
                                                 dtype=torch.float16)
        del text_pipe, encoder
        gc.collect()
        torch.cuda.empty_cache()
        record("released text encoder")
        transformer = component("transformer", LTXVideoTransformer3DModel, **opts,
                                quantization_config=VideoQuant(load_in_8bit=True))
        vae = component("vae", AutoencoderKLLTXVideo, **opts)
        # The upstream 512-pixel threshold skips spatial tiling on our 384px frames.
        vae.enable_tiling(tile_sample_min_height=256, tile_sample_min_width=256,
                          tile_sample_stride_height=192, tile_sample_stride_width=192)
        scheduler = component("scheduler", FlowMatchEulerDiscreteScheduler)
        pipe = LTXImageToVideoPipeline(scheduler=scheduler, vae=vae, transformer=transformer,
                                       tokenizer=tokenizer, text_encoder=None)
        with Image.open(args.image) as img:
            frame = ImageOps.fit(img.convert("RGB"), (params["width"],params["height"]))
        generator = torch.Generator(device="cpu").manual_seed(seed)
        t = time.monotonic()
        record("inference")
        def step_done(pipe, index, timestep, tensors):
            if (index+1)%5 == 0:
                record(f"denoising step {index+1}")
            return tensors
        generation = dict(params, prompt=None)
        with torch.inference_mode():
            frames = pipe(image=frame, generator=generator, prompt_embeds=embeddings[0],
                          prompt_attention_mask=embeddings[1], negative_prompt_embeds=embeddings[2],
                          negative_prompt_attention_mask=embeddings[3], callback_on_step_end=step_done,
                          callback_on_step_end_tensor_inputs=[], **generation).frames[0]
        torch.cuda.synchronize()
        log["inference_elapsed_s"] = round(time.monotonic()-t,3)
        if len(frames) != params["num_frames"]:
            raise RuntimeError("Unexpected frame count")
        tmp = stem.with_suffix(".partial.mp4")
        record("export mp4")
        export_to_video(frames, str(tmp), fps=params["frame_rate"])
        tmp.replace(video)
        log.update(status="success", output_path=video.name, output_sha256=digest(video))
    except BaseException as exc:
        log.update(status="error", error_category=type(exc).__name__, error_message=str(exc)[:400])
        log["failed_phase"] = log["phase"]
        log["traceback"] = traceback.format_exc()
        raise
    finally:
        record(log["status"])
    metadata.write_text(json.dumps(log, indent=2))
    print(video)

if __name__ == "__main__":
    main()
