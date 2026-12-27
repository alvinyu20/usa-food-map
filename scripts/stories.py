"""Read data/stories.txt. Every script that needs a story gets it from here."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHEN = re.compile(r"(?:(?:Early|Mid|Late|Around|From|After|Since|By)[ -])?\d{4}s?")


def decade(label):
    """The first year a label could mean, to check it against the timeline: Late 1800s is 1870 or later."""
    y = int(re.search(r"\d{4}", label)[0])
    century = label.endswith("00s") and y < 2000  # the 2000s are a decade here
    if century and label.startswith("Mid-"):
        return range(y + 40, y + 70)
    if century and label.startswith("Late"):
        return range(y + 70, y + 100)
    return range(y, y + (100 if century else 10 if label.endswith("s") else 1))


def stories():
    """One dict per line: who, places, text, source, trails, years and where (for the timeline), short [[when, what]], home."""
    out = []
    for line in (ROOT / "data/stories.txt").read_text().splitlines():
        if not line.strip() or line[0] == "#":
            continue
        who, places, text, source, *more = [x.strip() for x in line.split(" | ")]
        tag = lambda mark: next((x[1:].strip() for x in more if x[0] == mark), "")
        years, _, where = tag("@").partition("~")
        years = years or (re.findall(r"\b(?:1[5-9]|20)\d\d", text) or ["-"])[0]
        assert tag(">"), f"no short version: {text}"
        short = []
        for part in tag(">").split("; "):
            when, colon, what = part.partition(": ")
            short.append([when, what] if colon and WHEN.fullmatch(when) else ["", part])
            assert len(short[-1][1]) <= 40, f"too long for a list: {part}"
        waves = [] if years == "-" else [int(y) for y in years.split(",")]
        assert len(short) == max(len(waves), 1), f"needs one short version for each of {years}: {tag('>')}"
        for (when, _), y in zip(short, waves):
            assert not when or y in decade(when) or {y // 10} & {x // 10 for x in decade(when)}, f"{when} isn't {y}: {text}"
        out.append({"who": who.split(", "), "places": places.split(", "), "text": text, "source": source, "trails": next((x.split(",") for x in more if x[0] not in "@>^"), []),
                    "years": waves, "where": where, "short": short, "home": tag("^")})
    return out
