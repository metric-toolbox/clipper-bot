"""ASS subtitle builder — karaoke styles.

Styles:
  - tiktok : ek-ek word event, active word YELLOW, baaki white
  - classic: \\k karaoke tags — bolte hue word yellow paint hote jate hain
"""
from transcribe import Word

HIGHLIGHT = "&H0000FFFF&"   # yellow (ASS format: &HAABBGGRR)
BASE = "&H00FFFFFF&"        # white


def ts(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def esc(t: str) -> str:
    return t.replace("{", "").replace("}", "").replace("\n", " ").replace("\r", " ").strip()


def group_words(words, max_words=4, max_dur=3.0, gap=0.9):
    """Words ko chhote caption lines mein todo."""
    lines, cur = [], []
    for w in words:
        if cur and (w.start - cur[-1].end > gap
                    or len(cur) >= max_words
                    or (w.end - cur[0].start) >= max_dur):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def build_ass(words, width, height, mode="tiktok", y_ratio=0.74) -> str:
    font_size = max(36, int(height * 0.062))
    outline = max(3, int(font_size * 0.11))
    x, y = width // 2, int(height * y_ratio)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,{font_size},{BASE},{BASE},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for line in group_words(words):
        line_start = max(0.0, line[0].start - 0.05)
        line_end = line[-1].end + 0.30

        if mode == "classic":
            syllables = []
            for w in line:
                cs = max(1, int(round((w.end - w.start) * 100)))
                syllables.append(f"{{\\k{cs}}}{esc(w.text)} ")
            text = f"{{\\1c{HIGHLIGHT}\\2c{BASE}}}" + "".join(syllables)
            events.append(f"Dialogue: 0,{ts(line_start)},{ts(line_end)},Caption,,0,0,0,,{text}")
        else:  # tiktok active-word
            for i, w in enumerate(line):
                st = line_start if i == 0 else w.start
                en = line[i + 1].start if i + 1 < len(line) else line_end
                if en - st < 0.05:
                    en = st + 0.05
                parts = []
                for j, ww in enumerate(line):
                    t = esc(ww.text)
                    if j == i:
                        parts.append(f"{{\\1c{HIGHLIGHT}}}{t}{{\\1c{BASE}}}")
                    else:
                        parts.append(t)
                text = " ".join(parts)
                events.append(f"Dialogue: 0,{ts(st)},{ts(en)},Caption,,0,0,0,,{text}")

    return header + "\n".join(events) + "\n"
