"""Optional FFmpeg export for freshly prepared, private lessons."""
import json
import shutil
import subprocess


def titles(data):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Microsoft YaHei,52,&H00FFFFFF,&H00FFFFFF,&H40101A26,&H80000000,1,0,0,0,100,100,0,0,1,2,0,5,95,95,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]

    def event(start, end, y, size, color, value):
        text = " ".join(value.split()).translate(str.maketrans("\\{}", "＼｛｝"))
        style = rf"{{\pos(640,{y})\fs{size}\1c&H{color}&\fad(180,160)}}"
        lines.append(f"Dialogue: 0,0:00:{start:02}.00,{end},Main,,0,0,0,,{style}{text}\n")

    for i, part in enumerate(data["segments"]):
        start = i * 10
        end = "0:01:00.00" if i == 5 else f"0:00:{start+10}.00"
        event(start, end, 68, 26, "C2EED0", f"C I V E N T H R A     /     {i+1:02}   —   06")
        event(start, end, 151, 34, "A6CEFF", data["subject"][:28])
        event(start, end, 345, 50, "FFFFFF", part["zh"])
        event(start, end, 490, 34, "F9EBDD", part["en"])
        source = data["source"]
        event(start, end, 640, 23, "DACDBD",
              f"{source['title'][:38]}    /    § {source['section']}")
    return "".join(lines)


def verify(folder, *, narration):
    """Check each output track, allowing a small AAC/frame rounding difference."""
    probe = shutil.which("ffprobe")
    if not probe:
        raise ValueError("MP4 verification needs ffprobe")
    result = subprocess.run(
        [probe, "-v", "error", "-protocol_whitelist", "file", "-show_entries",
         "stream=codec_type,start_time,duration", "-of", "json", "lesson.mp4"],
        cwd=folder, capture_output=True, check=True, timeout=30,
    )
    expected = ["audio", "video"] if narration else ["video"]
    try:
        tracks = json.loads(result.stdout)["streams"]
        if (sorted(track["codec_type"] for track in tracks) == expected
                and all(abs(float(track["start_time"])) <= 0.1
                        and abs(float(track["duration"]) - 60) <= 0.1 for track in tracks)):
            return
    except (KeyError, ValueError, TypeError, OverflowError):
        pass
    raise ValueError("Expected 60-second lesson tracks starting together")


def export(data, folder):
    exe = shutil.which("ffmpeg")
    if not exe:
        raise ValueError("MP4 needs FFmpeg with libass and libx264")
    script = folder / "overlay.ass"
    script.write_text(titles(data), encoding="utf8")
    cmd = [exe, "-nostdin", "-v", "error", "-n"]
    filters = []
    count = 0

    def media(filename):
        nonlocal count
        cmd.extend(["-protocol_whitelist", "file", "-i", filename])
        count += 1
        return count - 1

    if "video" in data["segments"][0]:
        for i, part in enumerate(data["segments"]):
            media(f"scene-{i+1:02}.mp4")
            filters.append(f"[{i}:v]scale=1280:720:force_original_aspect_ratio=increase,"
                           "crop=1280:720,setsar=1,fps=24,tpad=stop_mode=clone:stop_duration=10,"
                           f"trim=duration=10,setpts=PTS-STARTPTS[s{i}]")
        filters.append("".join(f"[s{i}]" for i in range(6)) +
                       "concat=n=6:v=1:a=0,drawbox=c=black@0.45:t=fill[base]")
    else:
        filters.append("color=c=0x10233a:s=1280x720:r=24:d=60,"
                       "drawbox=y=214:h=360:c=0x193853:t=fill[base]")
    base = "base"
    if "avatar" in data:
        idx = media("avatar.mp4")
        filters.extend([f"[{idx}:v]scale=190:180:force_original_aspect_ratio=decrease[host]",
                        "[base][host]overlay=W-w-24:18:eof_action=pass[withhost]"])
        base = "withhost"
    filters.extend(["color=c=0x70ddc2:s=1280x8:r=24:d=60[bar]",
                    f"[{base}][bar]overlay=x='W*(t/60-1)':y=H-h,ass=overlay.ass[out]"])
    if "narration" in data:
        idx = media("narration.wav")
        filters.append(f"[{idx}:a]apad[audio]")
        cmd.extend(["-map", "[audio]", "-c:a", "aac"])
    cmd.extend(["-filter_complex", ";".join(filters), "-map", "[out]", "-t", "60",
                "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", "lesson.mp4"])
    subprocess.run(cmd, cwd=folder, check=True, timeout=900)
    verify(folder, narration="narration" in data)
    script.unlink()
