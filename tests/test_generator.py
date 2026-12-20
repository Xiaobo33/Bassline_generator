import copy
import json
import random

import pytest

from bassline import (
    BASS_HIGHEST_MIDI,
    BASS_LOWEST_MIDI,
    SUPPORTED_QUALITIES,
    SUPPORTED_ROOTS,
    ExerciseInputError,
    generate_exercise,
)
from bassline.songs import catalog


def req(type_, *chords, **extra):
    """req("walking-bass", "D", "minor7", "G", "dominant7") → 请求。和弦参数两两一组：根音, 和弦类型。"""
    pairs = zip(chords[::2], chords[1::2])
    return {"type": type_, "chords": [{"root": r, "quality": q} for r, q in pairs], **extra}


def generate(type_, *chords, **extra):
    return generate_exercise(req(type_, *chords, **extra))


def pitches(ex):
    return [n.pitch for n in ex.notes]


# ---------- 和弦音 ----------


def test_chord_tones_c_major():
    ex = generate("chord-tones", "C", "major")
    assert pitches(ex) == ["C2", "E2", "G2"]
    assert [n.midi for n in ex.notes] == [36, 40, 43]
    assert [(n.bar, n.beat) for n in ex.notes] == [(1, 1), (1, 2), (1, 3)]
    assert ex.total_beats == 3


@pytest.mark.parametrize(
    ("root", "quality", "expected"),
    [
        ("C", "minor", ["C", "Eb", "G"]),
        ("E", "major", ["E", "G#", "B"]),
        ("Db", "major7", ["Db", "F", "Ab", "C"]),
        ("B", "half-diminished7", ["B", "D", "F", "A"]),
        ("C", "diminished7", ["C", "Eb", "Gb", "Bbb"]),
        ("G", "dominant7", ["G", "B", "D", "F"]),
        ("C", "augmented", ["C", "E", "G#"]),
        ("D", "sus4", ["D", "G", "A"]),
    ],
)
def test_chord_tones_spelled_by_interval(root, quality, expected):
    assert [n.name for n in generate("chord-tones", root, quality).notes] == expected


def test_octave_number_follows_letter():
    assert pitches(generate("chord-tones", "B", "augmented")) == ["B1", "D#2", "F##2"]


def test_chord_tones_progression_one_bar_per_chord():
    # 1–6–2–5：C A D G 大三，每个和弦一小节
    ex = generate("chord-tones", "C", "major", "A", "major", "D", "major", "G", "major")
    assert pitches(ex) == ["C2", "E2", "G2", "A1", "C#2", "E2", "D2", "F#2", "A2", "G1", "B1", "D2"]
    assert [n.bar for n in ex.notes] == [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4]
    assert [n.chord_symbol for n in ex.notes if n.role == "root"] == ["C", "A", "D", "G"]
    assert ex.description.startswith("C → A → D → G · 和弦音")


# ---------- 根音–五度–八度 ----------


def test_root_fifth_octave():
    assert pitches(generate("root-fifth-octave", "C", "major")) == ["C2", "G2", "C3"]
    dim = generate("root-fifth-octave", "B", "diminished")
    assert pitches(dim) == ["B1", "F2", "B2"]
    assert [n.interval for n in dim.notes] == ["1", "b5", "8"]


def test_root_fifth_octave_progression():
    ex = generate("root-fifth-octave", "C", "major", "A", "minor")
    assert pitches(ex) == ["C2", "G2", "C3", "A1", "E2", "A2"]
    assert [n.bar for n in ex.notes] == [1, 1, 1, 2, 2, 2]


def test_root_input_is_lenient():
    assert generate("chord-tones", "f♯", "minor").chords[0].symbol == "F#m"
    assert generate("chord-tones", " B♭ ", "dominant7").chords[0].symbol == "Bb7"


# ---------- walking bass ----------


def labels(ex):
    return [n.label for n in ex.notes if n.label]


def test_walking_bass_1625_with_cadence():
    # 每个和弦都弹三和弦，第 4 拍半音进入下一个根音；最后一个和弦 G 也弹三和弦，然后回到 C 终止
    ex = generate("walking-bass", "C", "major", "A", "major", "D", "major", "G", "major")
    assert pitches(ex) == [
        "C2", "E2", "G2", "Bb1",
        "A1", "C#2", "E2", "Eb2",
        "D2", "F#2", "A2", "Ab1",
        "G1", "B1", "D2", "Db2",
        "C2",
    ]  # fmt: skip
    assert [n.bar for n in ex.notes] == [1] * 4 + [2] * 4 + [3] * 4 + [4] * 4 + [5]
    assert [c.symbol for c in ex.chords] == ["C", "A", "D", "G", "C"]
    assert labels(ex) == ["上行", "上行", "上行", "上行", "终止"]
    assert ex.notes[-1].duration == "whole"
    assert ex.description == "C → A → D → G → C · Walking bass"


def test_walking_bass_roles():
    ex = generate("walking-bass", "D", "minor", "G", "major")
    assert pitches(ex) == ["D2", "F2", "A2", "Ab1", "G1", "B1", "D2", "C#2", "D2"]
    assert [n.role for n in ex.notes[:4]] == ["root", "third", "fifth", "chromatic-approach"]
    assert ex.total_beats == 12


def test_walking_bass_downward():
    # 下行：根音在高一个八度，往下弹 根音→五度→三度
    ex = generate("walking-bass", "C", "major", "A", "major", "D", "major", "G", "major", direction="down")
    assert pitches(ex)[:8] == ["C3", "G2", "E2", "G#2", "A2", "E2", "C#2", "C#3"]
    assert [n.role for n in ex.notes[:3]] == ["root", "fifth", "third"]
    assert labels(ex) == ["下行", "下行", "下行", "下行", "终止"]


def test_walking_bass_alternate():
    ex = generate("walking-bass", "C", "major", "A", "major", "D", "major", "G", "major", direction="alternate")
    assert pitches(ex) == [
        "C2", "E2", "G2", "G#2",
        "A2", "E2", "C#2", "Eb2",
        "D2", "F#2", "A2", "Ab2",
        "G2", "D2", "B1", "Db2",
        "C2",
    ]  # fmt: skip
    assert labels(ex) == ["上行", "下行", "上行", "下行", "终止"]


def test_walking_bass_with_sevenths():
    chords = ["D", "minor7", "G", "dominant7", "C", "major7"]
    # 根音、五度、七度 + 经过音
    assert pitches(generate("walking-bass", *chords, key="C", tones="seventh")) == [
        "D2", "A2", "C3", "Ab1", "G1", "D2", "F2", "Db2", "C2", "G2", "B2", "Db2", "C2",
    ]  # fmt: skip
    # 四个和弦音，没有经过音
    up = generate("walking-bass", *chords, key="C", tones="arpeggio")
    assert pitches(up) == ["D2", "F2", "A2", "C3", "G1", "B1", "D2", "F2", "C2", "E2", "G2", "B2", "C2"]
    down = generate("walking-bass", *chords, key="C", tones="arpeggio", direction="down")
    assert pitches(down) == ["D3", "C3", "A2", "F2", "G2", "F2", "D2", "B1", "C3", "B2", "G2", "E2", "C2"]


@pytest.mark.parametrize("direction", ["up", "down", "alternate"])
@pytest.mark.parametrize("tones", ["arpeggio", "seventh"])
def test_every_chord_gets_a_full_bar_before_the_ending(direction, tones):
    # 2–5–1 的 1 也要完整走一小节，再另加一小节终止；不能只剩一个长音
    for p in catalog():
        ex = generate_exercise({"type": "walking-bass", "chords": p["chords"], "key": p["key"], "direction": direction, "tones": tones})
        bars = {}
        for n in ex.notes:
            bars.setdefault(n.bar, []).append(n)
        *walking, ending = bars.values()
        assert len(walking) == len(p["chords"]), p["name"]
        assert all(len(bar) == 4 for bar in walking), p["name"]
        assert [n.label for n in ending] == ["终止"]


@pytest.mark.parametrize("direction", ["up", "down", "alternate"])
def test_walking_bass_plays_every_tone_of_the_chord(direction):
    # 和弦写什么就弹什么：Cmaj7 要弹到 B，C 只弹 C E G
    for root in SUPPORTED_ROOTS:
        for quality in SUPPORTED_QUALITIES:
            ex = generate("walking-bass", root, quality, "C" if root != "C" else "D", "major", direction=direction)
            assert {n.name for n in ex.notes if n.bar == 1 and n.role != "chromatic-approach"} == set(ex.chords[0].tones)


def test_tones_option_only_affects_seventh_chords():
    chords = ["C", "major", "A", "minor", "D", "sus4"]
    assert generate("walking-bass", *chords, tones="seventh") == generate("walking-bass", *chords)


def test_walking_bass_approach_side():
    chords = ["C", "major", "A", "major"]
    above = generate("walking-bass", *chords, approach="above")
    below = generate("walking-bass", *chords, approach="below")
    assert pitches(above)[3] == "Bb1"  # 从上方半音进入 A，用 b 拼写
    assert pitches(below)[3] == "G#1"  # 从下方半音进入 A，用 # 拼写


def test_walking_bass_auto_approach_never_repeats_beat3():
    # E 的五度 B1 比下一个根音 D2 低，从下方 C#2 进入
    assert pitches(generate("walking-bass", "E", "major", "D", "major"))[:5] == ["E1", "G#1", "B1", "C#2", "D2"]
    # 从下方进入会是 B1（和第 3 拍重复），所以改从上方 Db2 进入 C2
    assert pitches(generate("walking-bass", "E", "major", "C", "major"))[:5] == ["E1", "G#1", "B1", "Db2", "C2"]


def test_cadence_goes_to_key_tonic():
    # 选了调号：回到调的主和弦
    ex = generate("walking-bass", "C", "major", "G", "major", key="Am")
    assert pitches(ex)[-2:] == ["Bb1", "A1"]
    assert ex.chords[-1].symbol == "Am"
    # ii–V–I 本来就结束在主和弦上：Cmaj7 走完一小节，再在它的根音上终止；谱上不重复写和弦名
    ex = generate("walking-bass", "D", "minor7", "G", "dominant7", "C", "major7", key="C")
    assert pitches(ex) == ["D2", "F2", "A2", "C3", "G1", "B1", "D2", "F2", "C2", "E2", "G2", "B2", "C2"]
    assert [c.symbol for c in ex.chords] == ["Dm7", "G7", "Cmaj7"]
    # 开头是 Cmaj7 就回到 Cmaj7，不会写成 C
    ex = generate("walking-bass", "C", "major7", "A", "minor7", "D", "minor7", "G", "dominant7", key="C")
    assert [c.symbol for c in ex.chords] == ["Cmaj7", "Am7", "Dm7", "G7", "Cmaj7"]
    # 大小调不同的不算：C 小调里出现 C7，仍然回到 Cm
    assert generate("walking-bass", "C", "dominant7", "F", "minor", key="Cm").chords[-1].symbol == "Cm"


def test_cadence_without_key_goes_to_first_chord():
    ex = generate("walking-bass", "D", "minor7", "G", "dominant7")
    assert ex.notes[-1].pitch == "D2"
    assert ex.notes[-1].label == "终止"


def walking_invariants(ex):
    """所有 walking bass 都要满足的规则。"""
    notes = ex.notes
    assert all(BASS_LOWEST_MIDI <= n.midi <= BASS_HIGHEST_MIDI for n in notes)
    assert notes[-1].label == "终止" and notes[-1].duration == "whole"
    for i, n in enumerate(notes[:-1]):
        if n.role == "chromatic-approach":
            assert abs(n.midi - notes[i + 1].midi) == 1  # 半音进入下一个根音
            assert notes[i + 1].role == "root"
            assert n.midi != notes[i - 1].midi  # 不重复第 3 拍
        if n.label == "上行":
            assert n.midi <= 39  # 上行的根音在最低的八度


def test_walking_bass_rules_for_all_chord_pairs():
    for r1 in SUPPORTED_ROOTS:
        for q1 in SUPPORTED_QUALITIES:
            for r2 in SUPPORTED_ROOTS:
                for direction in ("up", "down", "alternate"):
                    walking_invariants(generate("walking-bass", r1, q1, r2, "major", direction=direction))


def test_long_progressions():
    rng = random.Random(0)
    for _ in range(300):
        n = rng.randint(2, 16)
        chords = [x for _ in range(n) for x in (rng.choice(SUPPORTED_ROOTS), rng.choice(SUPPORTED_QUALITIES))]
        options = {"direction": rng.choice(["up", "down", "alternate"]), "approach": rng.choice(["auto", "above", "below"]), "tones": rng.choice(["arpeggio", "seventh"])}
        walking_invariants(generate("walking-bass", *chords, **options))


# ---------- 全部结合 ----------


def test_combined_runs_each_exercise_over_the_progression():
    ex = generate("combined", "C", "major", "F", "major")
    assert pitches(ex) == [
        "C2", "E2", "G2", "F1", "A1", "C2",  # 和弦音：第 1–2 小节
        "C2", "G2", "C3", "F1", "C2", "F2",  # 根音–五度–八度：第 3–4 小节
        "C2", "E2", "G2", "Gb1", "F1", "A1", "C2", "B1", "C2",  # walking bass：第 5–7 小节，回到 C 终止
    ]  # fmt: skip
    assert [n.bar for n in ex.notes] == [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 5, 6, 6, 6, 6, 7]
    assert [n.index for n in ex.notes] == list(range(21))
    assert ex.total_beats == 28
    assert [c.symbol for c in ex.chords] == ["C", "F", "C"]


# ---------- 其他 ----------


def test_deterministic_and_json_serializable():
    request = req("walking-bass", "Eb", "major7", "C", "minor7")
    a = generate_exercise(request)
    assert a == generate_exercise(copy.deepcopy(request))
    json.dumps(a.to_dict(), ensure_ascii=False)


@pytest.mark.parametrize(
    ("request_", "code", "field"),
    [
        (None, "INVALID_REQUEST", ""),
        ({"type": "scale"}, "UNSUPPORTED_EXERCISE_TYPE", "type"),
        ({"type": "chord-tones"}, "INVALID_REQUEST", "chords"),
        (req("chord-tones"), "INVALID_REQUEST", "chords"),  # 0 个和弦
        (req("walking-bass", "C", "major"), "INVALID_REQUEST", "chords"),  # walking bass 只有 1 个和弦
        ({"type": "walking-bass", "chords": "C G"}, "INVALID_REQUEST", "chords"),
        (req("chord-tones", *["C", "major"] * 17), "INVALID_REQUEST", "chords"),  # 超过 16 个
        (req("chord-tones", "E#", "major"), "INVALID_ROOT", "chords[0].root"),
        (req("chord-tones", "H", "major"), "INVALID_ROOT", "chords[0].root"),
        (req("chord-tones", "C", "maj9"), "UNSUPPORTED_QUALITY", "chords[0].quality"),
        (req("walking-bass", "C", "major", 42, "major"), "INVALID_ROOT", "chords[1].root"),
        (req("chord-tones", "C", "major", key="D#"), "INVALID_KEY", "key"),  # 9 个升号，没有标准调号
        (req("chord-tones", "C", "major", key="C major"), "INVALID_KEY", "key"),
        (req("chord-tones", "C", "major", key=1), "INVALID_KEY", "key"),
        (req("walking-bass", "C", "major", "G", "major", direction="sideways"), "INVALID_REQUEST", "direction"),
        (req("walking-bass", "C", "major", "G", "major", approach="up"), "INVALID_REQUEST", "approach"),
        (req("walking-bass", "C", "major", "G", "major", tones="ninth"), "INVALID_REQUEST", "tones"),
    ],
)
def test_invalid_input(request_, code, field):
    with pytest.raises(ExerciseInputError) as info:
        generate_exercise(request_)
    assert (info.value.code, info.value.field) == (code, field)
    assert info.value.message


def test_error_messages_are_helpful():
    with pytest.raises(ExerciseInputError, match="支持：major"):
        generate("chord-tones", "C", "x")
    with pytest.raises(ExerciseInputError, match="至少 2 个"):
        generate("walking-bass", "C", "major")


def test_key_is_optional():
    assert generate("chord-tones", "C", "major").key is None
    assert generate("chord-tones", "C", "major", key="c").key == "C"
    assert generate("chord-tones", "F#", "minor", key="F♯m").key == "F#m"
