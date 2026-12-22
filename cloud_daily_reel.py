"""Cloud Daily Reel Generator & Telegram Delivery (laptop-OFF GitHub Actions).

Reads REEL_RULES.md + MASTER_LAUNCH_SCHEDULE.md, generates a brand-new 50-65s
multi-act dark-cinema lore script + 6 unique 9:16 keyframes via GEMINI_API_KEY,
renders with edge_tts + Pillow + FFmpeg (1080x1920, H.264/AAC), updates
MASTER_LAUNCH_SCHEDULE.md, and sends the finished MP4 + caption straight to
your phone via Telegram Bot API.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

import edge_tts
import requests
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
RULES_PATH = ROOT / "REEL_RULES.md"
SCHED_PATH = ROOT / "MASTER_LAUNCH_SCHEDULE.md"
WORK_DIR = ROOT / "work" / "cloud_run"
OUT_DIR = ROOT / "out" / "ig_random_shyt0"

W, H = 1080, 1920
FPS = 30


def find_font(bold: bool = False, serif: bool = False) -> str:
    if serif:
        cands = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            r"C:\Windows\Fonts\georgiab.ttf" if bold else r"C:\Windows\Fonts\georgia.ttf",
        ]
    else:
        cands = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        ]
    for p in cands:
        if Path(p).exists():
            return p
    return ""


def load_font(size: int, bold: bool = False, serif: bool = False) -> ImageFont.FreeTypeFont:
    path = find_font(bold=bold, serif=serif)
    return ImageFont.truetype(path, size) if path else ImageFont.load_default()


def generate_script(client: genai.Client, rules_text: str, schedule_text: str) -> dict:
    recent_tail = schedule_text[-3500:] if len(schedule_text) > 3500 else schedule_text
    prompt = f"""You are a viral dark-cinema Instagram Reels scriptwriter for @random_shyt0.

STRICT RULES (never violate any rule):
{rules_text}

RECENTLY SCHEDULED / ALREADY USED TOPICS (never repeat these):
{recent_tail}

Create ONE brand-new 50-65 second deep multi-act lore breakdown Reel for @random_shyt0 (dark prestige TV, sci-fi, cyberpunk, MCU/Doctor Doom lore, House of the Dragon, The Walking Dead, Blade Runner, Dune, Severance, Dark, etc.).

CRITICAL CONSTRAINTS:
- ZERO questions anywhere in the narration, chapter titles, or caption! Do NOT end with "Would you...?", "Agree?", "Drop your take", or any question mark. End on a chilling factual payoff or seamless loop statement.
- NEVER write "FAN THEORY" anywhere. Use editorial labels like "THE MYSTERY", "CLUE ONE", "CLUE TWO", "THE HIDDEN LINK", "THE PAYOFF".
- Target 145-165 spoken words total across 6 scenes (each scene 22-28 words).
- Every scene must have a completely UNIQUE dark cinematic photorealistic vertical 9:16 image prompt (no text overlays, no watermarks, no studio logos, no movie posters).

Return ONLY valid JSON with this exact schema:
{{
  "slug": "short_snake_case_id",
  "title": "Short editorial title",
  "account": "@random_shyt0",
  "campaign": "Organic Growth (Dark Cinema Lore)",
  "upload_time_ist": "21:30 PM IST",
  "caption": "2 short punchy declarative lines (NO question marks) + 5 relevant hashtags",
  "scenes": [
    {{
      "chapter": "THE MYSTERY",
      "narration": "Spoken sentence(s) for this scene.",
      "youtube_query": "short 4-6 word YouTube search for real dark cinematic footage matching this scene",
      "image_prompt": "Photorealistic vertical 9:16 dark cinematic movie still description, moody lighting, zero text or logos."
    }}
  ]
}}
Include exactly 6 scenes, each with a DIFFERENT youtube_query so cuts come from multiple different sources."""

    text_models = ["gemini-4-hydrogen", "gemini-3.5-flash-lite"]
    last_err = None
    for model_name in text_models:
        for attempt in range(2):
            try:
                print(f"[script] Trying {model_name} (attempt {attempt + 1})...")
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.85,
                    ),
                )
                data = json.loads(resp.text)
                if len(data.get("scenes", [])) < 4:
                    raise RuntimeError(f"Unexpected script schema: {list(data.keys())}")
                data["caption"] = data["caption"].replace("?", ".")
                return data
            except Exception as exc:
                last_err = exc
                print(f"[script] {model_name} failed: {type(exc).__name__}: {str(exc)[:180]}")
    raise RuntimeError(f"All text models failed: {last_err}")


def make_atmospheric_canvas(prompt: str, out_path: Path, scene_idx: int) -> Path:
    """Fallback dark-cinema vertical backdrop when image-gen quota returns 429."""
    palettes = [
        ((10, 14, 24), (42, 18, 28), (180, 130, 50)),
        ((8, 18, 22), (18, 48, 56), (90, 175, 190)),
        ((16, 10, 18), (58, 20, 32), (210, 95, 65)),
        ((10, 16, 14), (24, 52, 42), (120, 200, 145)),
        ((14, 12, 22), (46, 30, 68), (165, 135, 220)),
        ((18, 14, 10), (54, 34, 18), (225, 165, 70)),
    ]
    c_top, c_mid, c_accent = palettes[scene_idx % len(palettes)]
    img = Image.new("RGB", (W, H), c_top)
    draw = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        if t < 0.55:
            u = t / 0.55
            col = tuple(int(c_top[k] * (1 - u) + c_mid[k] * u) for k in range(3))
        else:
            u = (t - 0.55) / 0.45
            col = tuple(int(c_mid[k] * (1 - u) + c_top[k] * u) for k in range(3))
        draw.line([(0, y), (W, y)], fill=col)
    # Soft moody cinematic spotlight glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = W // 2 + (scene_idx % 2 * 120 - 60), int(H * 0.42)
    for r in range(420, 40, -18):
        alpha = int(18 * (1 - r / 420) ** 1.3)
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(c_accent[0], c_accent[1], c_accent[2], alpha))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    img.save(out_path, quality=94)
    return out_path


def generate_pollinations_image(prompt: str, out_path: Path, scene_idx: int) -> bool:
    """Free real AI dark-cinema image fallback (no API key or billing needed).
    Crops the bottom 8% to remove any corner badge before resizing to 1080x1920."""
    q = urllib.parse.quote(
        f"{prompt.strip()} vertical 9:16, dramatic chiaroscuro cinema lighting, "
        "35mm film grain, moody dark atmosphere, no text, no watermark, no logos"
    )
    for attempt in range(2):
        seed = random.randint(1000, 999999) + scene_idx * 17
        url = f"https://image.pollinations.ai/prompt/{q}?width=768&height=1440&nologo=true&seed={seed}"
        try:
            r = requests.get(url, timeout=60)
            if r.ok and "image" in r.headers.get("content-type", "") and len(r.content) > 10000:
                out_path.write_bytes(r.content)
                img = Image.open(out_path).convert("RGB")
                iw, ih = img.size
                # Crop bottom 8% cleanly to strip any corner watermark
                img = img.crop((0, 0, iw, int(ih * 0.92)))
                iw, ih = img.size
                target_ratio = W / H
                if iw / ih > target_ratio:
                    nw = int(ih * target_ratio)
                    left = (iw - nw) // 2
                    img = img.crop((left, 0, left + nw, ih))
                else:
                    nh = int(iw / target_ratio)
                    top = (ih - nh) // 2
                    img = img.crop((0, top, iw, top + nh))
                img = img.resize((W, H), Image.Resampling.LANCZOS)
                img.save(out_path, quality=94)
                print(f"[image] Pollinations generated scene {scene_idx + 1} ({len(r.content)} bytes).")
                return True
        except Exception as exc:
            print(f"[image] Pollinations attempt {attempt + 1} failed: {type(exc).__name__}: {str(exc)[:120]}")
    return False


def generate_keyframe(client: genai.Client, prompt: str, out_path: Path, scene_idx: int = 0) -> tuple[Path, bool]:
    full_prompt = (
        f"{prompt.strip()} Vertical 9:16 framing, dramatic chiaroscuro cinema lighting, "
        "shallow depth of field, 35mm film grain, photorealistic. "
        "No text, no words, no watermarks, no logos."
    )
    for model_name in ("gemini-nano-banana-3", "gemini-nano-banana-2.1"):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(aspect_ratio="9:16"),
                ),
            )
            imgs = [
                p.inline_data
                for cand in (resp.candidates or [])
                for p in (cand.content.parts or [])
                if getattr(p, "inline_data", None)
            ]
            if not imgs:
                continue
            out_path.write_bytes(imgs[0].data)
            img = Image.open(out_path).convert("RGB")
            if img.size != (W, H):
                iw, ih = img.size
                target_ratio = W / H
                if iw / ih > target_ratio:
                    nw = int(ih * target_ratio)
                    left = (iw - nw) // 2
                    img = img.crop((left, 0, left + nw, ih))
                else:
                    nh = int(iw / target_ratio)
                    top = (ih - nh) // 2
                    img = img.crop((0, top, iw, top + nh))
                img = img.resize((W, H), Image.Resampling.LANCZOS)
                img.save(out_path, quality=94)
            return out_path, True
        except Exception as exc:
            print(f"[image] {model_name} unavailable: {type(exc).__name__}: {str(exc)[:140]}")
    if generate_pollinations_image(prompt, out_path, scene_idx):
        return out_path, False
    print(f"[image] Using atmospheric dark-cinema fallback canvas for scene {scene_idx + 1}.")
    return make_atmospheric_canvas(prompt, out_path, scene_idx), False


async def synthesize_scene_tts(text: str, mp3_path: Path) -> tuple[float, list[dict]]:
    voices = ["en-US-AndrewNeural", "en-US-ChristopherNeural", "en-US-GuyNeural"]
    last_err = None
    for voice in voices:
        for attempt in range(2):
            try:
                comm = edge_tts.Communicate(text, voice=voice, rate="+6%", pitch="-5Hz", boundary="WordBoundary")
                words: list[dict] = []
                with mp3_path.open("wb") as f:
                    async for chunk in comm.stream():
                        if chunk["type"] == "audio":
                            f.write(chunk["data"])
                        elif chunk["type"] == "WordBoundary":
                            start_s = chunk["offset"] / 10_000_000.0
                            dur_s = chunk["duration"] / 10_000_000.0
                            words.append({"w": chunk["text"], "s": start_s, "e": start_s + dur_s})
                if mp3_path.exists() and mp3_path.stat().st_size > 1000:
                    dur = float(
                        subprocess.check_output(
                            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(mp3_path)],
                            text=True,
                        ).strip()
                    )
                    return dur, words
            except Exception as exc:
                last_err = exc
                print(f"[tts] {voice} attempt {attempt + 1} failed: {type(exc).__name__}: {str(exc)[:140]}")
                await asyncio.sleep(2 * (attempt + 1))
    raise RuntimeError(f"All TTS voices failed: {last_err}")


def ass_time(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{(cs // 6000) % 60:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"


def esc_ass(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


def build_ass(scene_timings: list[dict], total_dur: float, ass_path: Path) -> Path:
    sans_font = "DejaVu Sans" if Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf").exists() else "Arial"
    serif_font = "DejaVu Serif" if Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf").exists() else "Georgia"
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Chapter,{serif_font},44,&H00E8E8E8,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,4,0,1,3,2,8,60,60,180,1",
        f"Style: Cap,{sans_font},62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,1,0,1,5,3,2,70,70,360,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for st in scene_timings:
        ch = esc_ass(st["chapter"].upper())
        lines.append(f"Dialogue: 2,{ass_time(st['start'])},{ass_time(st['end'])},Chapter,,0,0,0,,{{\\fad(250,250)}}{ch}")
        words = st["words"]
        chunk: list[dict] = []
        chunks: list[list[dict]] = []
        for w in words:
            chunk.append(w)
            if len(chunk) >= 3 or w["w"][-1:] in ".!,:;":
                chunks.append(chunk)
                chunk = []
        if chunk:
            chunks.append(chunk)
        for ci, ch_words in enumerate(chunks):
            next_s = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else st["end"] - st["start"]
            for k, w in enumerate(ch_words):
                ws = st["start"] + w["s"]
                we = st["start"] + (ch_words[k + 1]["s"] if k + 1 < len(ch_words) else min(w["e"] + 0.14, next_s))
                if we <= ws + 0.02:
                    continue
                parts = []
                for j, x in enumerate(ch_words):
                    txt = esc_ass(x["w"].upper())
                    parts.append("{\\c&H00D4FF&}" + txt + "{\\c&HFFFFFF&}" if j == k else txt)
                lines.append(f"Dialogue: 1,{ass_time(ws)},{ass_time(we)},Cap,,0,0,0,,{' '.join(parts)}")
    ass_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ass_path


def make_vignette(path: Path) -> Path:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Darken top & bottom bands smoothly for readable typography
    for y in range(420):
        alpha = int(175 * (1 - y / 420) ** 1.6)
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    for y in range(H - 680, H):
        alpha = int(205 * ((y - (H - 680)) / 680) ** 1.4)
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    img.save(path)
    return path


def download_youtube_segment(query: str, out_mp4: Path, target_dur: float, used_ids: set[str]) -> bool:
    """Download a unique short moving clip from YouTube via yt-dlp, skipping intros/outros
    and avoiding previously used video IDs. Mutes original audio and formats as 1080x1920."""
    raw_dir = WORK_DIR / "yt_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    search = f"ytsearch4:{query}"
    try:
        meta_out = subprocess.check_output(
            [
                "yt-dlp", "--dump-json", "--no-playlist", "--flat-playlist",
                search,
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
    except Exception as exc:
        print(f"[yt] search failed for '{query}': {type(exc).__name__}: {str(exc)[:100]}")
        return False

    candidates = []
    for line in meta_out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            info = json.loads(line)
        except Exception:
            continue
        vid = info.get("id")
        dur = info.get("duration") or 0
        if not vid or vid in used_ids:
            continue
        if 20 <= dur <= 600:
            candidates.append((vid, dur))

    for vid, dur in candidates:
        raw_path = raw_dir / f"{vid}.mp4"
        url = f"https://www.youtube.com/watch?v={vid}"
        try:
            print(f"[yt] Downloading unique clip {vid} ({dur:.0f}s) for '{query}'...")
            subprocess.run(
                [
                    "yt-dlp", "-f", "bestvideo[height<=720][ext=mp4]/best[height<=720][ext=mp4]/best[height<=720]",
                    "--no-playlist", "--socket-timeout", "20", "-o", str(raw_path), url,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=90,
            )
            if not raw_path.exists() or raw_path.stat().st_size < 50_000:
                continue
            # Skip first 12% and last 18% to avoid studio intros, watermarks, and end cards
            safe_start = max(2.0, dur * 0.12)
            safe_end = max(safe_start + target_dur + 1.0, dur * 0.82)
            if safe_end - safe_start < target_dur:
                safe_start = 0.0
            vf = (
                f"scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},fps={FPS},format=yuv420p"
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-ss", f"{safe_start:.2f}", "-i", str(raw_path),
                    "-t", f"{target_dur:.3f}", "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", str(out_mp4),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=90,
            )
            used_ids.add(vid)
            try:
                raw_path.unlink(missing_ok=True)
            except Exception:
                pass
            print(f"[yt] Cut {target_dur:.1f}s from YouTube video {vid} (muted, 1080x1920).")
            return True
        except Exception as exc:
            print(f"[yt] failed on {vid}: {type(exc).__name__}: {str(exc)[:100]}")
            raw_path.unlink(missing_ok=True)
    return False


def render_reel(script: dict, out_mp4: Path) -> float:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = genai.Client()

    scene_mp4s: list[Path] = []
    scene_mp3s: list[Path] = []
    scene_timings: list[dict] = []
    cursor = 0.0
    image_api_available = True
    used_yt_ids: set[str] = set()

    for i, sc in enumerate(script["scenes"]):
        img_path = WORK_DIR / f"scene_{i}.jpg"
        mp3_path = WORK_DIR / f"scene_{i}.mp3"
        seg_mp4 = WORK_DIR / f"scene_{i}.mp4"
        print(f"[scene {i+1}/{len(script['scenes'])}] Synthesizing TTS...")
        dur, words = asyncio.run(synthesize_scene_tts(sc["narration"], mp3_path))
        pad_dur = dur + 0.32
        frames = max(int(round(pad_dur * FPS)), 30)

        yt_query = sc.get("youtube_query") or sc.get("chapter") or script["title"]
        print(f"[scene {i+1}/{len(script['scenes'])}] Fetching unique YouTube clip: '{yt_query}'...")
        got_video = download_youtube_segment(yt_query, seg_mp4, pad_dur, used_yt_ids)

        if not got_video:
            print(f"[scene {i+1}/{len(script['scenes'])}] YouTube unavailable — generating fallback image...")
            if image_api_available:
                _, ok = generate_keyframe(client, sc["image_prompt"], img_path, scene_idx=i)
                if not ok:
                    image_api_available = False
            else:
                if not generate_pollinations_image(sc["image_prompt"], img_path, i):
                    make_atmospheric_canvas(sc["image_prompt"], img_path, i)

            if i % 2 == 0:
                zp = f"zoompan=z='min(zoom+0.0009,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"
            else:
                zp = f"zoompan=z='if(lte(zoom,1.0),1.12,max(1.001,zoom-0.0009))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"

            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(img_path), "-vf", f"{zp},format=yuv420p",
                    "-t", f"{pad_dur:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", str(seg_mp4),
                ],
                check=True,
            )
        scene_mp4s.append(seg_mp4)
        scene_mp3s.append(mp3_path)
        scene_timings.append({"chapter": sc["chapter"], "start": cursor, "end": cursor + pad_dur, "words": words})
        cursor += pad_dur

    total_dur = cursor
    # Concatenate video & audio tracks
    v_list = WORK_DIR / "v_list.txt"
    v_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in scene_mp4s) + "\n", encoding="utf-8")
    v_raw = WORK_DIR / "video_raw.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(v_list), "-c", "copy", str(v_raw)], check=True)

    a_inputs = []
    for p in scene_mp3s:
        a_inputs += ["-i", str(p)]
    a_filter = "".join(f"[{i}:a]apad=pad_dur=0.32[a{i}];" for i in range(len(scene_mp3s)))
    a_filter += "".join(f"[a{i}]" for i in range(len(scene_mp3s))) + f"concat=n={len(scene_mp3s)}:v=0:a=1[vo]"
    vo_wav = WORK_DIR / "vo.wav"
    subprocess.run(["ffmpeg", "-y", *a_inputs, "-filter_complex", a_filter, "-map", "[vo]", "-ar", "44100", "-ac", "2", str(vo_wav)], check=True)

    vig_png = make_vignette(WORK_DIR / "vignette.png")
    ass_path = build_ass(scene_timings, total_dur, WORK_DIR / "captions.ass")
    ass_esc = ass_path.as_posix().replace(":", r"\:")

    # Dark evolving sub-drone mixed quietly under narration + progress bar + ASS captions
    fc = (
        f"[0:v][1:v]overlay=0:0[v1];"
        f"[v1]ass='{ass_esc}'[v2];"
        f"[v2]drawbox=x=0:y={H-12}:w='iw*(t/{total_dur:.3f})':h=12:color=#FFD400@0.92:t=fill[vout];"
        f"aevalsrc=0.045*sin(2*PI*55*t)+0.028*sin(2*PI*82.4*t)+0.015*sin(2*PI*110*t+sin(t)):d={total_dur:.3f}:s=44100[drone];"
        f"[2:a]loudnorm=I=-14:TP=-1.5:LRA=11[vo];"
        f"[vo][drone]amix=inputs=2:duration=first:weights=1 0.35[aout]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(v_raw), "-i", str(vig_png), "-i", str(vo_wav),
            "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{total_dur:.3f}",
            str(out_mp4),
        ],
        check=True,
    )
    final_dur = float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(out_mp4)],
            text=True,
        ).strip()
    )
    return final_dur


def append_schedule(script: dict, mp4_path: Path, duration: float) -> None:
    today_ist = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M IST")
    entry = (
        f"\n### Cloud Render — {today_ist} — `{mp4_path.name}` ({duration:.1f}s)\n"
        f"- **Account:** {script['account']} · **Campaign:** {script['campaign']} · **Best Time:** {script['upload_time_ist']}\n"
        f"- **Title:** {script['title']}\n"
        f"```text\n{script['caption'].strip()}\n```\n"
    )
    with SCHED_PATH.open("a", encoding="utf-8") as f:
        f.write(entry)


def send_telegram(script: dict, mp4_path: Path, duration: float) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[telegram] Skipped (TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set).")
        return

    caption = (
        f"🎬 NEW REEL READY ({duration:.1f}s)\n"
        f"Account: {script['account']}\n"
        f"Campaign: {script['campaign']}\n"
        f"Upload Time: {script['upload_time_ist']}\n\n"
        f"Caption (copy-paste):\n{script['caption'].strip()}"
    )
    # Telegram sendVideo caption limit is 1024 chars
    if len(caption) > 1000:
        caption = caption[:997] + "..."

    size_mb = mp4_path.stat().st_size / (1024 * 1024)
    print(f"[telegram] Sending {mp4_path.name} ({size_mb:.1f} MB) to chat {chat_id}...")
    with mp4_path.open("rb") as vf:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideo",
            data={"chat_id": chat_id, "caption": caption, "supports_streaming": "true"},
            files={"video": (mp4_path.name, vf, "video/mp4")},
            timeout=180,
        )
    if not r.ok:
        raise RuntimeError(f"Telegram sendVideo failed ({r.status_code}): {r.text}")
    print("[telegram] Sent video + caption notification successfully!")


def main() -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")
    rules_text = RULES_PATH.read_text(encoding="utf-8") if RULES_PATH.exists() else ""
    sched_text = SCHED_PATH.read_text(encoding="utf-8") if SCHED_PATH.exists() else ""

    client = genai.Client()
    print("[1/4] Generating deep-lore script via Gemini...")
    script = generate_script(client, rules_text, sched_text)
    slug = re.sub(r"[^a-z0-9_]+", "_", script["slug"].lower()).strip("_")[:40]
    date_tag = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).strftime("%Y%m%d")
    out_mp4 = OUT_DIR / f"ig_cloud_{date_tag}_{slug}.mp4"

    print(f"[2/4] Rendering {out_mp4.name} ({len(script['scenes'])} unique scenes)...")
    duration = render_reel(script, out_mp4)
    print(f"[3/4] Rendered {out_mp4} ({duration:.2f}s, {out_mp4.stat().st_size / 1024 / 1024:.1f} MB)")

    append_schedule(script, out_mp4, duration)
    print("[4/4] Sending Telegram notification + MP4 to phone...")
    send_telegram(script, out_mp4, duration)
    print("DONE!")


if __name__ == "__main__":
    main()
