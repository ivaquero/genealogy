# genealogy

用一份 CSV 家谱文件生成家族树：输出可编辑的 draw.io（`.drawio`）图表，也兼容 Graphviz DOT。只需 Python 3.14+，无第三方依赖。

## 快速开始

```bash
# 1. 生成 draw.io 图表（用 diagrams.net 或 draw.io 桌面版打开即可编辑）
python cli.py -a "Louis XIV" examples/LouisXIVfamily.csv -o examples/LouisXIVfamily.drawio

# 2. 不加 -o 时输出 DOT 文本，可交给 Graphviz 转成图片
python cli.py -a "Louis XIV" examples/LouisXIVfamily.csv | dot -Tpng -o family.png
```

- `-o` 以 `.drawio` 结尾时自动输出 draw.io 文档；其他扩展名或省略 `-o` 时输出 DOT。
- `-f drawio` / `-f dot` 可显式指定格式（写到标准输出，便于管道和重定向）。
- 不加 `-a` 时，程序自动从文件中第一个没有父母的人开始画。
- 也可以用 `uv run python cli.py ...` 运行；`python cli.py --help` 查看全部选项。

## 模块结构

| 文件           | 职责                                                                  |
| -------------- | --------------------------------------------------------------------- |
| `genealogy.py` | 数据模型（`Person`、`Household`、`Family`）与 CSV 解析，无副作用       |
| `visualize.py` | 纯渲染：`to_dot(family, ancestor)` 与 `to_drawio(family, ancestor)`（读取 `style.toml`） |
| `style.toml`   | draw.io 绘图风格：颜色、人物框、婚姻圆点、连线与布局间距                |
| `cli.py`       | 命令行入口：参数解析、文件读写、错误提示与退出码                        |

`visualize.py` 不打印、不写文件，返回完整字符串；仅生成 draw.io 时读取同目录下的 `style.toml`（出错抛出 `ValueError` 或 `TypeError`），可单独作为库调用：

```python
from genealogy import Family
from visualize import to_dot, to_drawio

fam = Family()
with open("examples/LouisXIVfamily.csv", encoding="utf-8-sig", newline="") as f:
    fam.populate_csv(f)
ancestor = fam.find_person("Louis XIV")
open("family.dot", "w", encoding="utf-8").write(to_dot(fam, ancestor))
open("family.drawio", "w", encoding="utf-8").write(to_drawio(fam, ancestor))
```

## draw.io 输出

- 每个世代占一行，父母居中于子女上方；男 `#E0EEEE`、女 `#FFE4C4`、未注明性别为白色（均可在 `style.toml` 修改）。
- 框内依次显示：姓名（加粗）、`« 头衔/姓氏»`（斜体）、生卒年、备注。
- 婚姻画成配偶之间的圆点，子女由圆点用正交连线接到下一行；全部是原生 mxfile XML，可在 draw.io 中拖动、改字、改色，并导出 PNG/SVG/PDF。
- 再婚者只占一个框，左右各连一段婚姻。
- 数据里有环（如近亲通婚）时按后代层级排布，每个人只画一次；两位配偶分属不同层级的婚姻不绘制。

### 绘图风格配置（style.toml）

draw.io 输出的颜色、框体、圆点、连线样式与布局间距都来自项目根目录（`visualize.py` 同目录）的 `style.toml`：

| 配置段              | 内容                                                       |
| ------------------- | ---------------------------------------------------------- |
| `[drawio.layout]`   | 夫妻/块/世代间距、画布留白、人物框宽高与文字尺寸估算       |
| `[drawio.box]`      | 圆角、字号、字色；`male` / `female` / `unknown` 子表为配色 |
| `[drawio.junction]` | 婚姻圆点的直径、填充色与描边色                             |
| `[drawio.marriage]` | 配偶到婚姻圆点的连线：`edgeStyle`、线色、线宽              |
| `[drawio.descent]`  | 婚姻圆点到子女的正交连线：`edgeStyle`、圆角、线色、线宽    |

直接用文本编辑器修改即可，重新运行程序后生效；缺少配置项或取值类型不对时程序会报 `error: style file: ...` 并退出。库调用时可用 `to_drawio(fam, ancestor, style_path)` 指定其他风格文件。

## CSV 格式

输入文件必须是 `.csv`：**首行表头，一行一个人**。列名不区分大小写，列顺序任意，只有 `name` 必填。

```csv
name,id,gender,birthday,deathday,title,spouse,father,mother
Louis XIV,,M,1638-09-05,1715-09-01,,Marie-Thérèse d'Autriche,,
Louis de France,Louis1661,M,1661-11-01,1711-04-14,,Marie Anne Christine de Bavière,Louis XIV,Marie-Thérèse d'Autriche
Marie-Thérèse de France,,F,1667,1672,la Petite Madame,,Louis XIV,Marie-Thérèse d'Autriche
```

完整示例见 [examples/LouisXIVfamily.csv](examples/LouisXIVfamily.csv)。

### 各列含义

| 列                      | 作用                                                    |
| ----------------------- | ------------------------------------------------------- |
| `name`                  | 姓名，必填                                              |
| `id`                    | 唯一 ID，只能含字母、数字、下划线；不填则按姓名自动生成 |
| `gender`                | `M` 或 `F`，决定节点底色；留空为未注明                  |
| `birthday` / `deathday` | 生年、卒年，同显为 `1638-09-05 † 1715-09-01`            |
| `title`（或 `surname`） | 头衔、称号或姓氏，显示为 `« ... »`                      |
| `notes`                 | 备注，显示在姓名下方                                    |
| `spouse`                | 配偶，填对方的 `id` 或姓名                              |
| `father` / `mother`     | 父、母，填对方的 `id` 或姓名；要么都填，要么都空        |

补充规则：

- `id`、`birthday`、`deathday`、`title`、`notes` 等列都是人物属性；其他非空的自定义列（如 `unique`）同样会成为属性。
- `spouse`、`father`、`mother` 引用的人可以没有单独的行，程序会按名字自动补建；引用时写 `id` 最稳妥。
- 同一人写多行会合并，可借此登记多位配偶（最多 2 位）；配偶关系只需任一方声明，程序自动去重。
- 空行会被跳过；内容含逗号或引号时按标准 CSV 规则用英文双引号包裹。
- 姓名中的中文可直接使用；`\n` 表示图上换行，单元格里的真实换行也会自动转换。
- 以 UTF-8 保存，带不带 BOM 均可（可直接用 Excel 编辑后导出）。

## 命令行选项

| 选项             | 作用                                                          |
| ---------------- | ------------------------------------------------------------- |
| `-a 姓名或id`    | 从该人开始向下画；省略则取第一个没有父母的人                  |
| `-f dot\|drawio` | 输出格式，缺省为 `dot`；`-o` 以 `.drawio` 结尾时自动为 drawio |
| `-o 文件`        | 写入文件而不是标准输出；内容先在内存中生成，出错不留半成品    |

## 行为与限制

- 仅支持 `.csv` 文件，其他扩展名会报错退出。
- 省略 `-o` 时输出到标准输出：默认是 DOT，可交给任意 Graphviz 布局工具（`dot`、`neato` 等）。
- 每个家庭必须恰好有 2 位父母（`father` 与 `mother` 成对填写）；每个人最多有 2 位配偶，超出会报错而不输出半成品。
- 同一对父母、同一位亲属只绘制一次；数据里出现环（如近亲通婚）也能正常结束。
- 出错时只在标准错误输出 `error: ...`，退出码为 1，标准输出保持干净。

## 常见问题

**画出来的人不全？**
默认从第一位无父母的人开始，且只沿子女向下绘制。用 `-a "某人姓名或id"` 指定起点；如果人物不在该起点的后代中，就不会出现。

**报错 `cannot find person`？**
`-a` 的值需与文件中的姓名或 `id` 完全一致（区分大小写和重音符号）。

**CSV 报错指向某一行？**
错误信息会带 `CSV line N`，按提示检查该行：字段数与表头列数是否一致、`gender` 是否为 `M`/`F`、`father` 与 `mother` 是否成对填写。

**draw.io 文件怎么打开 / 怎么导出图片？**
用 [diagrams.net](https://app.diagrams.net)（网页版，无需安装）或 draw.io 桌面版打开 `.drawio`；需要图片时在 draw.io 里导出 PNG/SVG/PDF。

**旧的 txt 家谱还能用吗？**
不再支持，输入文件必须以 `.csv` 结尾，内容按上表改写为一行一人即可。

**没有 `dot` 命令？**
只用 draw.io 输出时不需要 Graphviz；想把 DOT 转 PNG 再安装 Graphviz。

## 开发与测试

```bash
uv run python -m unittest discover -s tests
ruff check .
```

## 致谢

本项目的创意与整体思路源自 [Adrien Verge](https://github.com/adrienverge) 的优秀开源项目 [familytreemaker](https://github.com/adrienverge/familytreemaker)。
