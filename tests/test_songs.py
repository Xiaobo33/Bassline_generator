import re
from pathlib import Path

import pytest

from bassline import SUPPORTED_ROOTS, generate_exercise
from bassline.songs import PROGRESSIONS, QUALITY_BY_SUFFIX, catalog, find_songs
from bassline.web_api import make_exercise, options

ROOT = Path(__file__).resolve().parents[1]


def chords(text):
    """"C Am7" → chords 列表。"""
    parts = [re.fullmatch(r"([A-G][#b]?)(.*)", t).groups() for t in text.split()]
    return [{"root": r, "quality": QUALITY_BY_SUFFIX[s]} for r, s in parts]


def found(text):
    return {m["id"]: m["match"] for m in find_songs(chords(text))["matches"]}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("C A D G", {"ragtime": "exact"}),  # 全是大三和弦，不是 1–6–2–5 的小和弦
        ("C Am F G", {"doowop": "exact"}),
        ("G Em C D", {"doowop": "exact"}),  # 换调也能认出来
        ("Cmaj7 Am7 Dm7 G7", {"1625": "exact", "6251": "rotation"}),
        ("Am F C G", {"axis-minor": "exact", "minor-pop": "exact", "axis": "rotation"}),  # 同样的和弦，大调和小调两种听法
        ("Bm7b5 E7 Am", {"minor-251": "exact"}),
        ("Dm7b5 G7 Cm7", {"minor-251": "exact"}),
        ("C F G C", {"1451": "exact", "145": "contains"}),
        ("F G C", {"451": "exact", "145": "rotation"}),
        ("F C", {"41": "exact"}),
        ("C7", {"funk": "exact"}),
        ("C7 C7 C7 C7", {"funk": "exact"}),
        ("C C C C", {}),  # 不是属七，不算 funk
        ("C G Am F", {"axis": "exact", "axis-minor": "rotation", "minor-pop": "rotation"}),  # 里面有 C G，但不冒出变格终止
        ("Dm7 G7 Cmaj7", {"251": "exact"}),
        ("C F G F", {"145": "exact"}),
        ("C A D G C", {"ragtime": "contains"}),
        ("F7 Bb7 F7 F7 Bb7 Bb7 F7 F7 C7 Bb7 F7 C7", {"blues": "exact"}),  # 网页上的布鲁斯预设
        ("F F F F Bb Bb F F C C F F", {"blues": "exact"}),
        ("C Db D Eb", {}),
        ("C", {}),
    ],
)
def test_matches(text, expected):
    assert found(text) == expected


def test_every_progression_matches_itself_in_every_key():
    for p in catalog():
        for root in SUPPORTED_ROOTS:
            shift = generate_exercise({"type": "chord-tones", "chords": [{"root": root, "quality": "major"}]}).notes[0].midi
            moved = []
            for c in p["chords"]:
                midi = generate_exercise({"type": "chord-tones", "chords": [c]}).notes[0].midi
                moved.append({"root": SUPPORTED_ROOTS_BY_PC[(midi + shift) % 12], "quality": c["quality"]})
            assert p["id"] in [m["id"] for m in find_songs(moved)["matches"] if m["match"] == "exact"]


SUPPORTED_ROOTS_BY_PC = dict(enumerate(["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]))


def test_next_chords_are_in_the_users_key():
    suggestions = {n["name"]: n["chords"] for n in find_songs(chords("G Em"))["next"]}
    assert suggestions["50 年代 Doo-wop"] == chords("C D")
    assert find_songs(chords("C Am F G"))["next"] == []  # 已经匹配就不再提示
    assert find_songs(chords("C G"))["next"]  # 只是碰巧像变格终止，还是要提示怎么接下去
    # 补上的和弦一定能用，并且补完就匹配
    for root in SUPPORTED_ROOTS:
        start = [{"root": root, "quality": "minor"}, {"root": root, "quality": "minor"}]
        assert find_songs(start) == {"matches": [], "next": []}
        for p in catalog():
            first_two = [{**c} for c in p["chords"][:2]]
            for n in find_songs(first_two)["next"]:
                assert all(c["root"] in SUPPORTED_ROOTS for c in n["chords"])
                assert find_songs(first_two + n["chords"])["matches"][0]["match"] == "exact"


def test_catalog_is_complete_and_playable():
    assert len({p.id for p in PROGRESSIONS}) == len(PROGRESSIONS)
    for p in catalog():
        assert p["songs"]
        assert p["style"]
        walk = generate_exercise({"type": "walking-bass", "chords": p["chords"], "key": p["key"]})
        assert walk.notes[-1].name == p["key"].removesuffix("m")  # 回到主和弦终止，例如 2–5–1 回到 C 而不是 Dm7


def test_web_api_includes_songs():
    data = make_exercise({"type": "chord-tones", "chords": chords("C Am F G")})
    assert data["songs"]["matches"][0]["songs"][0]["title"] == "Stand by Me"
    assert options()["progressions"] == catalog()


def test_page_loads_every_python_file():
    page = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    listed = re.findall(r'"([\w]+\.py)"', re.search(r"const PYTHON_FILES = \[(.*?)\]", page).group(1))
    assert sorted(listed) == sorted(f.name for f in (ROOT / "src" / "bassline").glob("*.py"))
