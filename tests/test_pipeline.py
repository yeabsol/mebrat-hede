"""Offline pipeline tests: validation, narration caching / selective invalidation, timing.
TTS is mocked; nothing here touches the network."""
from __future__ import annotations

import copy
import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline import storyboard
from pipeline.common import media
from pipeline.common.config import load_settings
from pipeline.stages import narration, radio_cut, timing


@pytest.fixture
def sb():
    return storyboard.load()


@pytest.fixture
def settings():
    return dataclasses.replace(load_settings(), tts_min_interval_s=0)


def fake_tts(calls, seconds=4.0):
    def synth(text):
        calls.append(text)
        return SimpleNamespace(audio_bytes=media.pcm16_to_wav(b"\x00\x00" * int(24000 * seconds)),
                               usage=None, interaction_id=None)
    return synth


# ---------------------------------------------------------------- validation
def test_storyboard_is_valid(sb):
    warnings = storyboard.validate(sb)
    assert not warnings and sb["cast"]["scope"] == "fictional_only"


def test_schema_rejects_missing_field(sb):
    del sb["shots"][0]["reason"]
    with pytest.raises(storyboard.StoryboardError):
        storyboard.validate(sb)


def test_semantic_rejects_out_of_order_ids(sb):
    sb["shots"][0]["id"], sb["shots"][1]["id"] = "shot_02", "shot_01"
    with pytest.raises(storyboard.StoryboardError, match="sequential"):
        storyboard.validate(sb)


def test_semantic_rejects_duration_over_limit(sb):
    sb["shots"][0]["planned_duration_s"] = 20
    sb["shots"][1]["planned_duration_s"] = 20
    with pytest.raises(storyboard.StoryboardError, match="outside"):
        storyboard.validate(sb)


# ---------------------------------------------------------------- narration cache
def test_narration_cache_reuse_and_selective_invalidation(sb, settings, tmp_path):
    out, runs, calls = tmp_path / "narr", tmp_path / "runs.jsonl", []
    kw = dict(synthesize=fake_tts(calls), out_dir=out, smoke_dir=tmp_path / "none", runs_file=runs)
    rep = narration.run(sb, settings, "r1", **kw)
    assert len(calls) == 8 and all(r["status"] == "generated" for r in rep.values())

    rep = narration.run(sb, settings, "r2", **kw)                 # nothing changed
    assert len(calls) == 8 and all(r["status"] == "cached" for r in rep.values())

    sb2 = copy.deepcopy(sb)
    sb2["shots"][2]["narration_am"] += " ።"                        # edit one line only
    rep = narration.run(sb2, settings, "r3", **kw)
    assert len(calls) == 9
    assert rep["shot_03"]["status"] == "generated"

    (out / "shot_05.wav").write_bytes(b"corrupt")                  # damaged artifact is detected
    rep = narration.run(sb2, settings, "r4", only="shot_05", **kw)
    assert len(calls) == 10 and list(rep) == ["shot_05"]


def _write_smoke_take(smoke_dir: Path, sb: dict, *, approved: bool) -> None:
    smoke_dir.mkdir(parents=True, exist_ok=True)
    wav = smoke_dir / "shot07_take.wav"
    wav.write_bytes(media.pcm16_to_wav(b"\x00\x00" * 24000))
    from pipeline.common.runlog import sha256_file
    (smoke_dir / "shot07_take.manifest.json").write_text(json.dumps({
        "status": "passed",
        "narration_cache_key": narration.shot_key(sb, sb["shots"][6]),
        "output_path": str(wav),
        "output_sha256": sha256_file(wav),
        "review": {"approved_for_production": approved},
    }), encoding="utf-8")


def test_approved_smoke_take_is_imported_without_request(sb, settings, tmp_path):
    smoke = tmp_path / "smoke"
    _write_smoke_take(smoke, sb, approved=True)
    calls = []
    rep = narration.run(sb, settings, "r1", only="shot_07", synthesize=fake_tts(calls),
                        out_dir=tmp_path / "narr", smoke_dir=smoke, runs_file=tmp_path / "runs.jsonl")
    assert calls == [] and rep["shot_07"]["status"] == "imported"


def test_rejected_take_is_not_imported(sb, settings, tmp_path):
    smoke = tmp_path / "smoke"
    _write_smoke_take(smoke, sb, approved=False)
    calls = []
    narration.run(sb, settings, "r", only="shot_07", synthesize=fake_tts(calls),
                  out_dir=tmp_path / "narr", smoke_dir=smoke, runs_file=tmp_path / "runs.jsonl")
    assert len(calls) == 1


# ---------------------------------------------------------------- timing + subtitles
def test_timing_extends_never_truncates(sb):
    items = {s["id"]: {"duration_s": 4.0} for s in sb["shots"]}
    items["shot_02"] = {"duration_s": 9.0}                         # longer than planned 7 s
    t = timing.compute(sb, items)
    row = next(r for r in t["shots"] if r["id"] == "shot_02")
    assert row["duration_s"] >= 0.6 + 9.0 + 0.9
    assert t["total_s"] == pytest.approx(sum(r["duration_s"] for r in t["shots"]) + 3)


def test_timing_rejects_film_over_90s(sb):
    items = {s["id"]: {"duration_s": 12.0} for s in sb["shots"]}
    with pytest.raises(timing.TimingError):
        timing.compute(sb, items)


def test_subtitle_cues_fit_two_lines():
    cues = radio_cut.subtitle_cues("Without anyone saying a word, our phones go face-down on the table. "
                                   "The bowl of kolo comes out, and we all gather around.", 1.0, 7.0)
    assert len(cues) >= 2
    assert all(len(c[2].split("\n")) <= 2 for c in cues)
    assert cues[0][0] == 1.0 and abs(cues[-1][1] - 8.0) < 1e-6


def test_long_sentence_split_to_two_lines():
    text = ("Every evening, a familiar silence fills our home. We share the same room. My mother sits on "
            "the sofa, but we are each absorbed in our own phones and screens.")
    cues = radio_cut.subtitle_cues(text, 0.6, 10.7)
    assert all(len(c[2].split("\n")) <= 2 for c in cues)
    assert all(len(line) <= 42 for c in cues for line in c[2].split("\n"))


def test_keyframes_selective_cache(sb, settings, tmp_path):
    from pipeline.stages import keyframes
    calls = []

    def factory(item, prompt, seed, size, ref):
        def gen():
            calls.append(item)
            buf = __import__("io").BytesIO()
            __import__("PIL.Image").Image.new("RGB", (64, 64)).save(buf, format="PNG")
            return SimpleNamespace(image_bytes=buf.getvalue(), request_id="x")
        return gen
    kw = dict(out_dir=tmp_path / "kf", runs_file=tmp_path / "runs.jsonl", generate_factory=factory)
    rep = keyframes.run(sb, settings, "r1", **kw)
    assert sorted(calls) == ["env_reference", *[s["id"] for s in sb["shots"]]]
    keyframes.run(sb, settings, "r2", **kw)
    assert len(calls) == 9                                     # all cached
    sb2 = copy.deepcopy(sb)
    sb2["shots"][4]["visual"]["image_prompt"] += " Slightly wider."
    keyframes.run(sb2, settings, "r3", **kw)
    assert calls[-1] == "shot_05" and len(calls) == 10          # only the edited shot


def test_colab_merge_is_idempotent_and_keeps_actual_seeds(tmp_path):
    from pipeline import merge_colab
    src = tmp_path / "colab_runs.jsonl"
    (tmp_path / "a.wav").write_bytes(media.pcm16_to_wav(b"\x00\x00" * 4800))
    src.write_text(json.dumps({"ts": "2026-11-25T19:39:40+00:00", "stage": "music", "provider": "ace_step_local",
                               "model": "ACE-Step-1.5/turbo+lm-0.6B", "operation": "score", "seed": 1975,
                               "params": {}, "latency_s": 9.2, "gpu_minutes": 2.1, "status": "success",
                               "outputs": [{"path": "a.wav", "seed": 123}]}) + "\n", encoding="utf-8")
    runs = tmp_path / "runs.jsonl"
    assert merge_colab.merge([src], runs) == {"added": 1, "skipped_duplicates": 0}
    assert merge_colab.merge([src], runs) == {"added": 0, "skipped_duplicates": 1}
    rec = json.loads(runs.read_text(encoding="utf-8").splitlines()[0])
    assert rec["seed"] == [123] and rec["params"]["requested_seed"] == 1975
    assert rec["params"]["lm_configured"] == "lm-0.6B"


def test_gathering_continuity_preserves_total_duration(sb):
    from pipeline.stages import shots
    items = {s["id"]: {"duration_s": 4.0} for s in sb["shots"]}
    items["shot_05"] = {"duration_s": 8.12}
    t = timing.compute(sb, items)
    vdur = shots.visual_durations(sb, t)
    assert vdur["shot_05"] == 6.7
    assert vdur["shot_06"] == 13.0
    assert sum(vdur.values()) + t["end_card_duration_s"] == pytest.approx(t["total_s"])
