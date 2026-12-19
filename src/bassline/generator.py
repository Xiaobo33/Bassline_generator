"""练习生成：输入检查 + 三种练习的规则。纯函数，无随机性，相同输入得到相同输出。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, NoReturn, cast

from .fingering import assign_tabs_by_bar
from .models import (
    ApproachSide,
    BassNote,
    ChordInfo,
    ChordQuality,
    ErrorCode,
    Exercise,
    ExerciseInputError,
    ExerciseType,
    NoteDuration,
    NoteRole,
    WalkDirection,
    WalkTones,
)
from .theory import (
    BASS_HIGHEST_MIDI,
    BASS_LOWEST_MIDI,
    CHORDS,
    SUPPORTED_KEYS,
    SUPPORTED_QUALITIES,
    SUPPORTED_ROOTS,
    SpelledPitch,
    key_chord,
    lowest_root_midi,
    parse_key,
    parse_root,
    spell_chromatic,
    spell_interval,
)

BEATS_PER_BAR = 4
DURATION_BEATS: dict[NoteDuration, float] = {"whole": 4, "half": 2, "quarter": 1, "eighth": 0.5}
EXERCISE_TYPES: tuple[ExerciseType, ...] = ("chord-tones", "root-fifth-octave", "walking-bass", "combined")
MAX_CHORDS = 16  # 和弦进行最多几个和弦

# walking bass 的走法选项
WALK_DIRECTIONS: tuple[WalkDirection, ...] = ("up", "down", "alternate")
WALK_TONES: tuple[WalkTones, ...] = ("arpeggio", "seventh")
APPROACH_SIDES: tuple[ApproachSide, ...] = ("auto", "above", "below")


@dataclass(frozen=True)
class _Chord:
    """校验后的和弦：根音拼写 + 根音放在贝斯低音区的 MIDI。"""

    root: SpelledPitch
    quality: ChordQuality
    symbol: str
    root_midi: int


@dataclass(frozen=True)
class _Draft:
    """还没排上小节/拍位的音。"""

    pitch: SpelledPitch
    midi: int
    duration: NoteDuration
    chord: _Chord
    role: NoteRole
    interval: str | None
    label: str | None = None  # 谱上标注的文字，如 "上行"


@dataclass(frozen=True)
class _Walk:
    """walking bass 的走法。"""

    direction: WalkDirection
    tones: WalkTones
    approach: ApproachSide
    home: _Chord  # 终止时回到的主和弦


def generate_exercise(request: Mapping[str, Any]) -> Exercise:
    """生成一个贝斯练习。

    request 是普通 dict（可以直接来自网页 JSON），所有字段都会在运行时检查。
    输入不合法时抛出 ExerciseInputError（带 code、field、message）。
    """
    if not isinstance(request, Mapping):
        _fail("INVALID_REQUEST", "", '请求必须是一个 dict，例如 {"type": "chord-tones", "chords": [{"root": "C", "quality": "major"}]}。')
    ex_type = request.get("type")
    if ex_type not in EXERCISE_TYPES:
        _fail("UNSUPPORTED_EXERCISE_TYPE", "type", f"不支持的练习类型 {ex_type!r}。支持：{'、'.join(EXERCISE_TYPES)}。")

    key = _resolve_key(request.get("key"))
    needs_two = ex_type in ("walking-bass", "combined")  # walking bass 要从一个和弦走到下一个
    chords = _resolve_progression(request.get("chords"), 2 if needs_two else 1)
    walk = _resolve_walk(request, chords, key)

    tones = [_chord_tone_drafts(c) for c in chords]
    fifths = [_root_fifth_octave_drafts(c) for c in chords]
    if ex_type == "chord-tones":
        exercise = _exercise(ex_type, "和弦音", chords, tones)
    elif ex_type == "root-fifth-octave":
        exercise = _exercise(ex_type, "根音–五度–八度", chords, fifths)
    else:
        all_chords, walking = _walking_bass(chords, walk)
        if ex_type == "walking-bass":
            exercise = _exercise(ex_type, "Walking bass", all_chords, [walking])
        else:  # 三种练习在同一个和弦进行上依次各走一遍
            exercise = _exercise("combined", "综合练习", all_chords, [*tones, *fifths, walking])
    return replace(exercise, key=key)


# ---------- 各种练习的规则（每个和弦一小节） ----------


def _walking_bass(chords: list[_Chord], walk: _Walk) -> tuple[list[_Chord], list[_Draft]]:
    """沿着一串和弦走 walking bass，最后回到主和弦终止（每个和弦一小节）。返回 (谱上出现的全部和弦, 音符)。

    每小节从根音开始弹和弦音；只弹 3 个音时，第 4 拍用半音经过音进入下一个和弦的根音（见 _walking_tones）。
    - 上行：根音在最低的八度，往上弹
    - 下行：根音在高一个八度，往下弹
    最后一个和弦也照样弹一小节，然后进入主和弦（walk.home），在它的根音上结束（全音符）。
    如果进行本来就结束在主和弦上（如 ii–V–I），就直接在这个和弦的根音上结束。
    例：C → A → D → G（上行）：C E G Bb | A C# E Eb | D F# A Ab | G B D Db | C
    """
    if chords[-1].root.pitch_class == walk.home.root.pitch_class:  # 已经结束在主和弦上
        bar_chords, final = chords[:-1], chords[-1]
    else:
        bar_chords, final = chords, walk.home
    directions = [_bar_direction(walk.direction, i) for i in range(len(bar_chords))]
    roots = [c.root_midi + (12 if d == "down" else 0) for c, d in zip(bar_chords, directions)]
    targets = [*roots[1:], final.root_midi]  # 每小节的经过音要进入的下一个根音

    drafts: list[_Draft] = []
    for chord, direction, root_midi, target_midi in zip(bar_chords, directions, roots, targets):
        bar = _walking_tones(chord, root_midi, direction, walk.tones)
        if len(bar) < BEATS_PER_BAR:
            bar.append(_approach(chord, beat3_midi=bar[2].midi, target_midi=target_midi, side=walk.approach))
        drafts += bar
    drafts.append(_Draft(final.root, final.root_midi, "whole", final, "root", "1", label="终止"))
    return [*bar_chords, final], drafts


def _bar_direction(direction: WalkDirection, bar_index: int) -> str:
    if direction == "alternate":
        return "up" if bar_index % 2 == 0 else "down"
    return direction


def _walking_tones(chord: _Chord, root_midi: int, direction: str, tones: WalkTones) -> list[_Draft]:
    """一小节里的和弦音，从根音开始；3 个音时第 4 拍另加经过音。

    - 三和弦：根音、三度、五度
    - 七和弦：tones="arpeggio" 弹根音、三度、五度、七度（占满 4 拍，没有经过音）；
      tones="seventh" 弹根音、五度、七度
    下行时根音已在高八度，其余的音在它下面从高到低弹。
    """
    root, *upper = CHORDS[chord.quality].tones  # 上方音：三度(或四度)、五度、(七度)
    if len(upper) == 3 and tones == "seventh":
        upper = upper[1:]
    if direction == "up":
        line = [(root, root_midi), *((t, root_midi + t.semitones) for t in upper)]
    else:
        line = [(root, root_midi), *((t, root_midi - 12 + t.semitones) for t in reversed(upper))]
    bar = [
        _Draft(spell_interval(chord.root, t.degree, t.semitones), midi, "quarter", chord, t.role, t.interval)
        for t, midi in line
    ]
    bar[0] = replace(bar[0], label="上行" if direction == "up" else "下行")
    return bar


def _approach(chord: _Chord, beat3_midi: int, target_midi: int, side: ApproachSide) -> _Draft:
    """第 4 拍的半音经过音，进入 target_midi（下一个根音）。

    1. side="above" / "below"：从上方 / 下方半音进入。
       side="auto"：选离第 3 拍近的一侧（下一个根音比第 3 拍高或同音时从下方，否则从上方）。
    2. 若经过音与第 3 拍同音或超出贝斯音域，则改从另一侧进入。
    3. 下方进入的经过音用 # 拼写，上方进入的用 b 拼写（自然音优先）。
    """
    def invalid(below: bool) -> bool:
        m = target_midi + (-1 if below else 1)
        return m == beat3_midi or not BASS_LOWEST_MIDI <= m <= BASS_HIGHEST_MIDI

    from_below = target_midi >= beat3_midi if side == "auto" else side == "below"
    if invalid(from_below):
        from_below = not from_below
    midi = target_midi + (-1 if from_below else 1)
    pitch = spell_chromatic(midi, "sharp" if from_below else "flat")
    return _Draft(pitch, midi, "quarter", chord, "chromatic-approach", None)


def _chord_tone_drafts(chord: _Chord) -> list[_Draft]:
    """和弦音：从低音区根音向上依次弹出所有和弦音。"""
    return [
        _Draft(spell_interval(chord.root, t.degree, t.semitones), chord.root_midi + t.semitones, "quarter", chord, t.role, t.interval)
        for t in CHORDS[chord.quality].tones
    ]


def _root_fifth_octave_drafts(chord: _Chord) -> list[_Draft]:
    """根音–五度–八度。五度按和弦类型取 5、b5 或 #5。"""
    fifth = CHORDS[chord.quality].fifth
    return [
        _Draft(chord.root, chord.root_midi, "quarter", chord, "root", "1"),
        _Draft(spell_interval(chord.root, 5, fifth.semitones), chord.root_midi + fifth.semitones, "quarter", chord, "fifth", fifth.interval),
        _Draft(chord.root, chord.root_midi + 12, "quarter", chord, "octave", "8"),
    ]


def _exercise(ex_type: ExerciseType, name: str, chords: list[_Chord], sections: list[list[_Draft]]) -> Exercise:
    """给音符排上 index、小节、拍位和弦位。每一段都从新的一小节开始（不满的小节由 alphaTex 导出时补休止符）。"""
    notes: list[BassNote] = []
    beat = 0.0  # 排到第几拍了
    for drafts in sections:
        beat = -(-beat // BEATS_PER_BAR) * BEATS_PER_BAR  # 进到下一小节的开头（已在开头则不动）
        placed: list[tuple[_Draft, float]] = []
        bars: dict[int, list[int]] = {}  # 小节号 → 这一小节各音的 MIDI，用来按小节选弦位
        for d in drafts:
            placed.append((d, beat))
            bars.setdefault(int(beat // BEATS_PER_BAR), []).append(d.midi)
            beat += DURATION_BEATS[d.duration]
        for (d, start), tab in zip(placed, assign_tabs_by_bar(list(bars.values()))):
            octave = d.pitch.octave_at(d.midi)
            notes.append(BassNote(
                index=len(notes),
                name=d.pitch.name,
                octave=octave,
                pitch=f"{d.pitch.name}{octave}",
                midi=d.midi,
                duration=d.duration,
                beats=DURATION_BEATS[d.duration],
                bar=int(start // BEATS_PER_BAR) + 1,
                beat=start % BEATS_PER_BAR + 1,
                start_beat=start,
                chord_symbol=d.chord.symbol,
                role=d.role,
                interval=d.interval,
                tab=tab,
                label=d.label,
            ))
    return Exercise(
        type=ex_type,
        description=f"{_symbols(chords)} · {name}",
        time_signature=(BEATS_PER_BAR, 4),
        chords=tuple(_chord_info(c) for c in chords),
        total_beats=beat,
        notes=tuple(notes),
    )


def _symbols(chords: list[_Chord]) -> str:
    return " → ".join(c.symbol for c in chords)


# ---------- 辅助函数 ----------


def _resolve_chord(value: object, field: str) -> _Chord:
    if not isinstance(value, Mapping):
        _fail("INVALID_REQUEST", field, f'缺少和弦 {field}，应为 {{"root": "C", "quality": "major"}} 这样的 dict。')
    root_text = value.get("root")
    root = parse_root(root_text) if isinstance(root_text, str) else None
    if root is None:
        _fail("INVALID_ROOT", f"{field}.root", f"无法识别的根音 {root_text!r}。支持：{'、'.join(SUPPORTED_ROOTS)}。")
    quality = value.get("quality")
    if quality not in SUPPORTED_QUALITIES:
        _fail("UNSUPPORTED_QUALITY", f"{field}.quality", f"不支持的和弦类型 {quality!r}。支持：{'、'.join(SUPPORTED_QUALITIES)}。")
    q = cast(ChordQuality, quality)
    return _Chord(root, q, root.name + CHORDS[q].suffix, lowest_root_midi(root))


def _resolve_progression(value: object, min_chords: int) -> list[_Chord]:
    """和弦进行：min_chords ~ MAX_CHORDS 个和弦组成的列表。"""
    if not isinstance(value, list) or not min_chords <= len(value) <= MAX_CHORDS:
        _fail(
            "INVALID_REQUEST",
            "chords",
            f'chords 应为 {min_chords}–{MAX_CHORDS} 个和弦组成的列表'
            + ("（walking bass 要从一个和弦走到下一个，至少 2 个）" if min_chords == 2 else "")
            + '，例如 [{"root": "C", "quality": "major"}, {"root": "A", "quality": "minor"}]。',
        )
    return [_resolve_chord(chord, f"chords[{i}]") for i, chord in enumerate(value)]


def _resolve_walk(request: Mapping[str, Any], chords: list[_Chord], key: str | None) -> _Walk:
    """walking bass 的走法。主和弦：选了调号用调的主和弦，否则用进行的第一个和弦。"""
    def choice(field: str, allowed: tuple[str, ...], default: str) -> Any:
        value = request.get(field, default)
        if value not in allowed:
            _fail("INVALID_REQUEST", field, f"不支持的 {field}：{value!r}。支持：{'、'.join(allowed)}。")
        return value

    if key:
        root, quality = key_chord(key)
        home = _Chord(root, quality, root.name + CHORDS[quality].suffix, lowest_root_midi(root))
        # 进行里有同根音、同大小调性的和弦就用它：Cmaj7 开头就回到 Cmaj7，而不是 C
        third = CHORDS[quality].tones[1]
        home = next((c for c in chords if c.root == root and CHORDS[c.quality].tones[1] == third), home)
    else:
        home = chords[0]
    return _Walk(
        direction=choice("direction", WALK_DIRECTIONS, "up"),
        tones=choice("tones", WALK_TONES, "arpeggio"),
        approach=choice("approach", APPROACH_SIDES, "auto"),
        home=home,
    )


def _resolve_key(value: object) -> str | None:
    """key 可选：没写返回 None；写了必须是 SUPPORTED_KEYS 之一。"""
    if value is None:
        return None
    key = parse_key(value) if isinstance(value, str) else None
    if key is None:
        _fail("INVALID_KEY", "key", f"无法识别的调 {value!r}。大调写根音（如 \"Eb\"），小调加 m（如 \"Cm\"）。支持：{'、'.join(SUPPORTED_KEYS)}。")
    return key


def _chord_info(c: _Chord) -> ChordInfo:
    tones = tuple(spell_interval(c.root, t.degree, t.semitones).name for t in CHORDS[c.quality].tones)
    return ChordInfo(symbol=c.symbol, root=c.root.name, quality=c.quality, tones=tones)


def _fail(code: ErrorCode, field: str, message: str) -> NoReturn:
    raise ExerciseInputError(code, field, message)
