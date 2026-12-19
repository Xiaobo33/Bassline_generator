# Bassline_generator

规则驱动的贝斯练习生成器（核心逻辑，无运行时依赖，Python ≥ 3.10）。

```python
from bassline import generate_exercise, ExerciseInputError

try:
    ex = generate_exercise({
        "type": "walking-bass",
        "chords": [  # 和弦进行，2–16 个
            {"root": "D", "quality": "minor7"},
            {"root": "G", "quality": "dominant7"},
            {"root": "C", "quality": "major7"},
        ],
    })
    for n in ex.notes:
        print(n.pitch, n.midi, n.duration, n.bar, n.beat, n.role)
    data = ex.to_dict()  # 可直接 json.dumps
except ExerciseInputError as e:
    print(e.code, e.field, e.message)
```

- 练习类型：`chord-tones`、`root-fifth-octave`、`walking-bass`、`combined`（前三种在同一个和弦进行上依次各走一遍）。所有练习都用 `chords` 传和弦进行，每个和弦一小节：和弦音、根音–五度–八度 1–16 个，`walking-bass` 和 `combined` 2–16 个
- walking bass（`walking-bass` / `combined`）：每个和弦弹三和弦，第 4 拍半音进入下一个和弦；最后一个和弦也弹三和弦，再回到主和弦终止（选了 `key` 用调的主和弦，否则用第一个和弦）。
  可选 `direction`：`up` 上行（默认）/ `down` 下行 / `alternate` 上下交替；可选 `tones`：`triad` 三和弦（默认）/ `seventh` 根音、五度、七度 / `arpeggio` 四个和弦音，没有经过音；可选 `approach`：`auto`（默认）/ `above` 上方半音 / `below` 下方半音
- 可选 `key`：练习所在的调，决定五线谱调号，如 `"C"`、`"Eb"`、`"Am"`、`"Cm"`；不写则不加调号，直接在音符上标升降号
- 和弦类型：`major` `minor` `diminished` `augmented` `sus4` `dominant7` `major7` `minor7` `half-diminished7` `diminished7`
- 数据结构见 `src/bassline/models.py`，指法规则见 `fingering.py`，alphaTex 导出见 `alphatex.py`

```sh
uv sync                          # 安装开发依赖（pytest）
uv run pytest                    # 运行测试
uv run python examples/demo.py   # 打印示例输出（文字）
python3 web/server.py            # 本地预览网页 http://localhost:8000（需联网加载 Pyodide 和 alphaTab）
```

## 网页

`web/index.html` 是纯静态页面：用 [Pyodide](https://pyodide.org) 在浏览器里运行 `src/bassline/` 的 Python 代码生成乐谱，
用 [alphaTab](https://alphatab.net) 显示五线谱 + TAB 并播放。不需要后端服务器，可以直接放在 GitHub Pages 上。

- 歌曲：页面底部列出用到同一和弦进行的歌（不分调），曲库在 `src/bassline/songs.py`，加歌只需加一行 `Song(...)`
- 练习内容写在网址 `#` 后面，复制链接就能分享；循环、节拍器、预备拍记在浏览器里
- 播放音色：页面上可以选 General MIDI 的 8 种贝斯（原声、指弹、拨片、无品、击勾 1/2、合成 1/2），默认指弹电贝斯
- 本地预览：`python3 web/server.py`（不能直接双击打开 index.html，浏览器不允许 file:// 页面读取 .py 文件）
- 发布：推送到 `main` 后，`.github/workflows/pages.yml` 会跑测试、组装网站（`index.html` + `bassline/*.py`）并发布。
  第一次使用前要在仓库 Settings → Pages → Source 选择 "GitHub Actions"。
- `src/bassline/` 里新增 .py 文件时，要把文件名加到 `web/index.html` 的 `PYTHON_FILES` 里。
