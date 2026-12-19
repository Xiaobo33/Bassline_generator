"""哪些歌用到了这个和弦进行。

匹配的是和弦进行，不是贝斯线：这些歌的和声一样，原曲的贝斯弹法可能不同。
- 不分调：只比较和弦之间的相对关系，C Am F G 和 G Em C D 算同一个进行
- 只比较大/小/减/增：G、G7、Gmaj7 都算大和弦
- 曲库是手工整理的，没找到不代表没有歌用

歌曲主要按维基百科的进行条目核对（'50s progression、I–V–vi–IV progression、Ragtime progression 等）。
加新歌：在 PROGRESSIONS 里加一行 Song 即可。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .theory import CHORDS, LETTERS, SUPPORTED_ROOTS, SpelledPitch, parse_root, spell_chromatic, spell_interval

# 比较时把和弦归成几类
FAMILY = {
    "major": "major", "dominant7": "major", "major7": "major",
    "minor": "minor", "minor7": "minor",
    "diminished": "dim", "half-diminished7": "dim", "diminished7": "dim",
    "augmented": "aug", "sus4": "sus",
}  # fmt: skip
QUALITY_BY_SUFFIX = {chord.suffix: quality for quality, chord in CHORDS.items()}


@dataclass(frozen=True)
class Song:
    title: str
    artist: str
    year: int | None  # 查不到可靠年份时写 None
    note: str = ""  # 用在哪一段、有什么不同


@dataclass(frozen=True)
class Progression:
    id: str
    name: str
    degrees: str  # 级数写法
    charts: tuple[str, ...]  # 和弦谱，第一个是标准形式，其余是常见变体
    songs: tuple[Song, ...]
    key: str = "C"  # charts 用的调，载入练习时 walking 会回到它的主和弦


PROGRESSIONS = (
    Progression("ragtime", "Ragtime 进行", "I – VI – II – V", ("C A7 D7 G7",), (
        Song("Sweet Georgia Brown", "Ben Bernie", 1925, "从 VI 开始，每个和弦停留 4 小节"),
        Song("Salty Dog", "Rev. Gary Davis", None),
        Song("Walk Right In", "Gus Cannon", 1929),
        Song("Alice's Restaurant", "Arlo Guthrie", 1967),
    )),
    Progression("doowop", "50 年代进行（doo-wop）", "I – vi – IV – V", ("C Am F G",), (
        Song("Stand by Me", "Ben E. King", 1961, "贝斯线本身就是经典"),
        Song("Every Breath You Take", "The Police", 1983),
        Song("Blue Moon", "The Marcels", 1961),
        Song("Earth Angel", "The Penguins", 1954),
        Song("Heart and Soul", "Larry Clinton", 1938),
    )),
    Progression("1625", "1–6–2–5", "I – vi – ii – V", ("Cmaj7 Am7 Dm7 G7",), (
        Song("I Got Rhythm", "George Gershwin", 1930, "A 段，爵士 rhythm changes 的来源"),
        Song("Perfidia", "Glenn Miller", 1939),
        Song("Never Be the Same", "Christopher Cross", 1980),
        Song("Sweat (A La La La La Long)", "Inner Circle", 1992),
    )),
    Progression("6251", "五度圈 6–2–5–1", "vi – ii – V – I", ("Am7 Dm7 G7 Cmaj7",), (
        Song("Fly Me to the Moon", "Bart Howard", 1954, "开头，之后继续沿五度圈走"),
        Song("I Will Survive", "Gloria Gaynor", 1978, "开头，之后继续沿五度圈走"),
        Song("Island in the Sun", "Weezer", 2001),
        Song("It's My Life", "Talk Talk", 1984),
    )),
    Progression("251", "2–5–1", "ii – V – I", ("Dm7 G7 Cmaj7",), (
        Song("Autumn Leaves", "Joseph Kosma", 1945, "开头，整首几乎都是 2–5–1"),
        Song("Tune Up", "Miles Davis", None, "在三个调上连续做 2–5–1"),
    )),
    Progression("axis", "四和弦流行进行", "I – V – vi – IV", ("C G Am F",), (
        Song("With or Without You", "U2", 1987, "贝斯从头到尾循环这四个和弦"),
        Song("No Woman, No Cry", "Bob Marley", 1974),
        Song("Someone Like You", "Adele", 2011, "副歌"),
        Song("I'm Yours", "Jason Mraz", 2008),
    )),
    Progression("axis-minor", "四和弦进行（从 vi 开始）", "vi – IV – I – V", ("Am F C G",), (
        Song("Zombie", "The Cranberries", 1994),
        Song("Numb", "Linkin Park", 2003),
        Song("Africa", "Toto", 1982, "副歌"),
        Song("Self Esteem", "The Offspring", 1994),
        Song("One of Us", "Joan Osborne", 1995),
    ), key="Am"),
    Progression("andalusian", "安达卢西亚终止", "i – VII – VI – V", ("Am G F E",), (
        Song("Hit the Road Jack", "Ray Charles", 1961, "整首循环，很适合练 walking"),
        Song("Stray Cat Strut", "Stray Cats", 1981),
        Song("Runaway", "Del Shannon", 1961, "主歌"),
    ), key="Am"),
    Progression("canon", "卡农进行", "I – V – vi – iii – IV – I – IV – V", ("C G Am Em F C F G",), (
        Song("Canon in D", "Johann Pachelbel", None, "巴洛克时期，低音声部一直重复这 8 个音"),
        Song("Graduation (Friends Forever)", "Vitamin C", 2000),
        Song("Memories", "Maroon 5", 2019),
        Song("Basket Case", "Green Day", 1994, "略去最后的 IV"),
    )),
    Progression("royal-road", "王道进行（J-pop）", "IV – V – iii – vi", ("F G Em Am",), (
        Song("Never Gonna Give You Up", "Rick Astley", 1987, "副歌"),
        Song("I Should Be So Lucky", "Kylie Minogue", 1987),
    )),
    Progression("145", "三和弦摇滚", "I – IV – V", ("C F G", "C F G F", "C F G G"), (
        Song("La Bamba", "Ritchie Valens", 1958),
        Song("Twist and Shout", "The Beatles", 1963),
        Song("Wild Thing", "The Troggs", 1966, "V 之后回到 IV"),
    )),
    Progression("blues", "12 小节布鲁斯", "I I I I – IV IV I I – V IV I V", tuple(
        # 第 2 小节可以换到 IV（quick change），第 10 小节 IV 或 V，第 12 小节 I 或 V
        f"C7 {bar2} C7 C7 F7 F7 C7 C7 G7 {bar10} C7 {bar12}"
        for bar2 in ("C7", "F7") for bar10 in ("F7", "G7") for bar12 in ("G7", "C7")
    ), (
        Song("Johnny B. Goode", "Chuck Berry", 1958),
        Song("Hound Dog", "Elvis Presley", 1956),
        Song("Rock Around the Clock", "Bill Haley & His Comets", 1954),
    )),
)  # fmt: skip

MATCH_ORDER = ("exact", "rotation", "contains")


def find_songs(chords: list[dict]) -> dict:
    """chords 和 generate_exercise 的 chords 一样（已经检查过）。

    返回 {"matches": [...], "next": [...]}：
    - matches：匹配到的进行和歌曲。match 是 "exact" 完全一致 / "rotation" 同一循环但起点不同 /
      "contains" 是这个进行的一部分
    - next：没有匹配时，再加哪些和弦就成了常见进行
    """
    user = [(parse_root(c["root"]), c["quality"]) for c in chords]
    matches, following = [], []
    for progression in PROGRESSIONS:
        charts = [_parse_chart(chart) for chart in progression.charts]
        kinds = [kind for chart in charts if (kind := _match(user, chart))]
        if kinds:
            matches.append({**_info(progression), "match": min(kinds, key=MATCH_ORDER.index)})
            continue
        rest = next((r for chart in charts if (r := _rest(user, chart))), None)
        if rest:
            following.append({"name": progression.name, "degrees": progression.degrees, "chords": rest})
    matches.sort(key=lambda m: MATCH_ORDER.index(m["match"]))
    following.sort(key=lambda f: len(f["chords"]))
    return {"matches": matches, "next": [] if matches else following[:3]}


def catalog() -> list[dict]:
    """曲库里的全部进行，chords 可以直接拿来生成练习。"""
    return [_info(p) for p in PROGRESSIONS]


def _info(progression: Progression) -> dict:
    return {
        "id": progression.id,
        "name": progression.name,
        "degrees": progression.degrees,
        "key": progression.key,
        "chords": [{"root": root.name, "quality": quality} for root, quality in _parse_chart(progression.charts[0])],
        "songs": [vars(song) for song in progression.songs],
    }


def _parse_chart(chart: str) -> list[tuple[SpelledPitch, str]]:
    """"C Am7" → [(C, major), (A, minor7)]。"""
    result = []
    for text in chart.split():
        root, suffix = re.fullmatch(r"([A-G][#b]?)(.*)", text).groups()
        result.append((parse_root(root), QUALITY_BY_SUFFIX[suffix]))
    return result


def _shape(chords: list) -> list[tuple[int, str]]:
    """每个和弦变成 (离第一个和弦几个半音, 大小类别)，这样和调无关。"""
    first = chords[0][0].pitch_class
    return [((root.pitch_class - first) % 12, FAMILY[quality]) for root, quality in chords]


def _match(user: list, chart: list) -> str | None:
    size, target = len(chart), _shape(chart)
    if _shape(user) == target:
        return "exact"
    if len(user) == size and any(_shape(user[i:] + user[:i]) == target for i in range(1, size)):
        return "rotation"
    if any(_shape(user[i : i + size]) == target for i in range(len(user) - size + 1)):
        return "contains"
    return None


def _rest(user: list, chart: list) -> list[dict] | None:
    """user 是 chart 的开头（至少 2 个和弦）时，返回还差的和弦，移到 user 的调上。"""
    done = len(user)
    if done < 2 or done >= len(chart) or _shape(user) != _shape(chart)[:done]:
        return None
    chart_first, user_first = chart[0][0], user[0][0]
    rest = []
    for root, quality in chart[done:]:
        degree = (LETTERS.index(root.letter) - LETTERS.index(chart_first.letter)) % 7 + 1
        pitch = spell_interval(user_first, degree, root.pitch_class - chart_first.pitch_class)
        if pitch.name not in SUPPORTED_ROOTS:  # E#、Cb 这类写法换成常见的同音名
            pitch = spell_chromatic(pitch.pitch_class, "flat")
        rest.append({"root": pitch.name, "quality": quality})
    return rest
