import json
import shutil
import subprocess
import tempfile
import urllib.parse
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from .model import ModelError
from .transcript import timestamp

VIDEO_SUFFIXES = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v"}
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac"}
MEDIA_SUFFIXES = VIDEO_SUFFIXES | AUDIO_SUFFIXES


VISUAL_SCHEMA = {
    "type": "object",
    "properties": {
        "observations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "frame_index": {"type": "integer"},
                    "kind": {"type": "string"},
                    "visible_text": {"type": "string"},
                    "summary": {"type": "string"},
                    "important": {"type": "boolean"},
                    "uncertainty": {"type": "string"},
                },
                "required": ["frame_index", "kind", "visible_text", "summary",
                             "important", "uncertainty"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["observations"],
    "additionalProperties": False,
}


def is_youtube_url(value):
    parsed = urllib.parse.urlparse(str(value))
    return parsed.netloc.casefold().removeprefix("www.") in {"youtube.com", "youtu.be"}


def download_media(url, directory):
    executable = shutil.which("yt-dlp")
    if not executable:
        raise RuntimeError("yt-dlp is required for media URLs. Install the audio extra.")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    template = str(directory / "lecture.%(ext)s")
    command = [executable, "--no-playlist", "--no-progress",
               "-f", "bv*[height<=1080]+ba/b[height<=1080]", "--merge-output-format", "mp4",
               "--print", "after_move:filepath", "-o", template, url]
    result = subprocess.run(command, check=True, text=True, capture_output=True, timeout=3600)
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("yt-dlp completed without reporting the downloaded path.")
    path = Path(lines[-1])
    if not path.is_file():
        raise RuntimeError(f"Downloaded media was not found at {path}.")
    return path


def media_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, text=True, capture_output=True, timeout=60)
    return float(result.stdout.strip())


def extract_keyframes(media, output_dir, start=0, end=None, interval=20,
                      change_threshold=5.0, max_gap=120):
    media = Path(media)
    if media.suffix.casefold() not in VIDEO_SUFFIXES:
        return []
    duration = media_duration(media)
    end = min(end if end is not None else duration, duration)
    if not 0 <= start < end:
        raise ValueError("Require 0 <= start < end within the video duration.")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="lecture-frames-") as temporary:
        pattern = str(Path(temporary) / "%06d.jpg")
        command = ["ffmpeg", "-nostdin", "-v", "error", "-ss", str(start),
                   "-i", str(media), "-t", str(end - start),
                   "-vf", f"fps=1/{interval},scale=1600:-2:force_original_aspect_ratio=decrease",
                   "-q:v", "3", pattern]
        subprocess.run(command, check=True, timeout=max(600, int(end - start)))
        candidates = sorted(Path(temporary).glob("*.jpg"))
        kept = []
        previous = None
        last_kept_time = None
        for index, candidate in enumerate(candidates):
            frame_time = start + index * interval
            with Image.open(candidate) as image:
                small = image.convert("L").resize((96, 54))
                difference = (ImageStat.Stat(ImageChops.difference(previous, small)).mean[0]
                              if previous is not None else None)
                previous = small.copy()
            keep = (difference is None or difference >= change_threshold
                    or last_kept_time is None or frame_time - last_kept_time >= max_gap)
            if not keep:
                continue
            filename = f"frame-{int(frame_time):06d}.jpg"
            target = output_dir / filename
            shutil.copy2(candidate, target)
            kept.append({"time": round(frame_time, 3), "timestamp": timestamp(frame_time),
                         "path": str(target), "difference": difference})
            last_kept_time = frame_time
    return kept


def analyze_frames(model, frames, trace, output, batch_size=8, progress=None):
    observations = []
    batches = max(1, (len(frames) + batch_size - 1) // batch_size)
    for call, offset in enumerate(range(0, len(frames), batch_size), 1):
        batch = frames[offset:offset + batch_size]
        mapping = "\n".join(
            f"Image {index + 1} is the video frame at {frame['timestamp']}."
            for index, frame in enumerate(batch))
        messages = [
            {"role": "system", "content":
             "Analyze lecture frames as evidence for English study notes. Read slides, whiteboards, "
             "formulas, diagrams, and handwritten annotations. Report only visible information. "
             "Preserve mathematical symbols in LaTeX where legible. State uncertainty for blur, "
             "occlusion, or ambiguous handwriting. A lecturer standing near a board is context, "
             "not an educational claim. Return one observation for every supplied image."},
            {"role": "user", "content": mapping},
        ]
        try:
            result = model.complete(messages, VISUAL_SCHEMA, trace, call,
                                    images=[frame["path"] for frame in batch],
                                    num_ctx=getattr(model, "num_ctx", 65536),
                                    num_predict=2200, max_chars=12000)
            by_index = {item["frame_index"]: item for item in result["observations"]}
            for index, frame in enumerate(batch, 1):
                item = by_index.get(index, {"kind": "unknown", "visible_text": "",
                                            "summary": "Visual analysis omitted this frame.",
                                            "important": False, "uncertainty": "missing result"})
                observations.append({**frame, **{k: v for k, v in item.items()
                                                if k != "frame_index"}})
        except (ModelError, KeyError, TypeError, ValueError) as exc:
            for frame in batch:
                observations.append({**frame, "kind": "unavailable", "visible_text": "",
                                     "summary": "Visual analysis failed for this frame.",
                                     "important": False, "uncertainty": str(exc)})
        if progress:
            progress(f"Analyzed visual batch {call}/{batches}.")
    Path(output).write_text(json.dumps(observations, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    return observations
