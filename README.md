# genealogy

用一份纯文本或 CSV 家谱文件，生成家族树图片。只需 Python 3.14+，无第三方依赖。

## 快速开始

```bash
# 1. 生成 DOT 描述（先看输出是否正确）
python genealogy.py -a "Louis XIV" LouisXIVfamily.txt

# 2. 转成 PNG（需要先安装 Graphviz）
python genealogy.py -a "Louis XIV" LouisXIVfamily.txt | dot -Tpng -o family.png
```

也可以用 `uv run python genealogy.py ...` 运行；不加 `-a` 时，程序自动从文件中第一个没有父母的人开始画。

CSV 文件用法相同，把文件名换成 `LouisXIVfamily.csv` 即可，格式见下文。

## 输入文件格式

规则只有三条：

1. **空行**分隔一个家庭（一段婚姻）。
2. 每个家庭先写 **2 行父母**（顶格），再写 **若干行子女**（以 Tab 缩进）。
3. `#` 开头的行是注释，空行和注释之外的顺序即亲子关系。

```text
# 父母
Louis XIV (M, birthday=1638-09-05, deathday=1715-09-01)
Marie-Thérèse d'Autriche (F)
# 子女（Tab 缩进）
	Louis de France (id=Louis1661, M, birthday=1661-11-01)
	Philippe (M, birthday=1683)

# 同一个儿子长大后再组建家庭：名字相同即同一人，用 id 更稳妥
Louis de France (id=Louis1661)
Marie Anne (F)
	Louis XV (M, id=LouisXV, birthday=1710-02-15)
```

完整示例见 [LouisXIVfamily.txt](LouisXIVfamily.txt)，等价的表格版本见 [LouisXIVfamily.csv](LouisXIVfamily.csv)。

### 人物写法

`姓名 (属性1, 属性2, ...)`，括号可省略。

| 属性           | 作用                                                 |
| -------------- | ---------------------------------------------------- |
| `M` / `F`      | 性别，仅用于区分节点底色：男浅蓝、女浅橙、未注明白色 |
| `birthday=...` | 生年/生日，显示在姓名下方                            |
| `deathday=...` | 卒年/卒日，与生日同显为 `1638-09-05 † 1715-09-01`    |
| `surname=...`  | 姓氏或称号，显示为 `« ... »`；也可写作 `title=...`  |
| `notes=...`    | 备注，追加显示在姓名下方                             |
| `id=...`       | 手动指定唯一 ID，只能含字母、数字、下划线            |
| `unique`       | 每次出现都视为不同的人（用于重名且无 id 的情况）     |

小贴士：

- 姓名中的中文可直接使用；程序会自动分配合法 ID，同名多次出现仍视为同一人。
- 姓名里写 `\n` 可在图上换行，例如 `Marie-Thérèse\nde France`。
- 中文名也可省略 `id`，但重名较多时建议显式写 `id`。

### CSV 格式

文件名以 `.csv` 结尾时按表格读取：**首行表头，一行一个人**。列名不区分大小写，只有 `name` 必填，其余列均可省略。

```csv
name,id,gender,birthday,deathday,title,spouse,father,mother
Louis XIV,,M,1638-09-05,1715-09-01,,Marie-Thérèse d'Autriche,,
Louis de France,Louis1661,M,1661-11-01,1711-04-14,,Marie Anne Christine de Bavière,Louis XIV,Marie-Thérèse d'Autriche
Marie-Thérèse de France,,F,1667,1672,la Petite Madame,,Louis XIV,Marie-Thérèse d'Autriche
```

- `id`、`birthday`、`deathday`、`title`（或 `surname`）、`notes` 等列会自动成为人物属性，含义与文本格式相同；`title`/`surname` 显示为 `« ... »`，其他自定义列（如 `unique`）也按属性处理。
- `gender` 填 `M` 或 `F`，留空表示未注明。
- `spouse`（配偶）、`father`（父）、`mother`（母）填对方的 `id` 或姓名；`father` 和 `mother` 要么都填，要么都空。被引用的人可以没有单独的行，程序会按名字自动补建。
- 同一人写多行会合并，可借此登记多位配偶（最多 2 位）；配偶关系只需任一方声明，程序自动去重。
- 空行会被跳过；内容含逗号或引号时按标准 CSV 规则用英文双引号包裹。`\n` 表示图上换行，单元格里的真实换行也会自动转换。

## 行为与限制

- 输出的 DOT 写到标准输出，可交给任意 Graphviz 布局工具（`dot`、`neato` 等）。
- 每个家庭必须恰好有 2 位父母；每个人最多有 2 位配偶，超出会报错而不输出半成品。
- 同一对父母、同一位亲属只绘制一次；数据里出现环（如近亲通婚）也能正常结束。
- 出错时只在标准错误输出 `error: ...`，退出码为 1。

## 常见问题

**画出来的人不全？**
默认从第一位无父母的人开始，且只沿子女向下绘制。用 `-a "某人姓名或id"` 指定起点；如果人物不在该起点的后代中，就不会出现。

**报错 `cannot find person`？**
`-a` 的值需与文件中的姓名或 `id` 完全一致（区分大小写和重音符号）。

**报错 `a household needs exactly 2 parents`？**
检查每个家庭块：父母必须正好两行顶格，子女必须用 Tab（不是空格）缩进开头。

**CSV 报错指向某一行？**
错误信息会带 `CSV line N`，按提示检查该行：字段数与表头列数是否一致、`gender` 是否为 `M`/`F`、`father` 与 `mother` 是否成对填写。

**没有 `dot` 命令？**
安装 Graphviz 后重试；仅生成 DOT 文本则不需要它。

## 开发与测试

```bash
uv run python -m unittest discover -s tests
ruff check .   # 使用系统环境中已安装的 ruff
```

## 致谢

本项目的创意与整体思路源自 [Adrien Verge](https://github.com/adrienverge) 的优秀开源项目 [familytreemaker](https://github.com/adrienverge/familytreemaker)。
