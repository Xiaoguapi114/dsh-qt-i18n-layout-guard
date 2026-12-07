---
name: qt-i18n-layout-guard
description: >-
  以简体中文为基准键（canonical key）保障 Qt Widgets 项目的翻译准确性、
  双语/多语实时切换稳定性，以及翻译后的防截断、防单词显示不全、防控件遮挡。
  同时支持自定义 JSON 运行时词典（.inc）和 Qt 原生 tr()/.ts/.qm 两套后端。
  Use when translating a Chinese Qt Widgets project to English/Russian/other
  languages, fixing text truncation/broken words/widget overlap after
  localization, verifying bilingual or multilingual runtime language switching,
  or setting up offscreen pixel-level UI fit checks (default 1024x600 touch
  baseline, configurable for desktop/other resolutions).
---

# Qt 中文基准多语言与防截断布局守卫 (`qt-i18n-layout-guard`)

本 Skill 用于以**简体中文为唯一基准键（canonical key）**的 Qt Widgets 项目，建立“词条提取 → 翻译质量门禁 → 运行时切语准确性 → 布局与防断字适配 → offscreen 像素级回归”的完整闭环。

## 适用场景

- 从中文 Qt Widgets 项目构建英文、俄文、双语或多语版本。
- 修复翻译后出现的文字截断、英文/俄文单词从中间断开或显示不全、控件互相遮挡或超出屏幕。
- 审查或修复双语/多语版在运行时反复切换语言时出现的漏翻、文字漂移、动态状态回滚、业务数据被误翻或误触发信号问题。
- 为 Qt 项目建立自动化翻译校验与像素级 UI 适配回归测试。

## 硬性红线

1. **中文唯一基准键**：源码与词典主键统一为简体中文（`zh -> en`、`zh -> ru`）。若目标旧项目当前以英文为基准键，**严禁直接混用两套基准键**；必须先向用户确认是按原基准维护还是立项迁移。
2. **单一数据源**：JSON 词典方案只修改 `translations/<lang>_dictionary.json`，由脚本生成 `.inc`，严禁手改 `.inc`；Qt 原生方案只修改 `.ts`，由 `lupdate`/`lrelease` 生成 `.qm`。
3. **业务数据绝不误译**：用户名、自定义角色名、文件路径、Wi-Fi SSID、备注、序列号、数据库原值与串口协议字段严禁进入翻译器。
4. **固定 UI 文案禁用省略号掩盖截断**：`QFontMetrics::elidedText()` 只允许用于超长用户自由数据；按钮、标签、表头、枚举选项必须通过布局、换行或字号阶梯完整显示，禁止英文/俄文单词显示不全。
5. **切换语言必须往返无漂移、无副作用**：禁止“中→英→反查中”的链式回翻；切换改写界面控件必须屏蔽业务信号，且不改变已选业务原值与用户输入。

---

## 6 步标准工作流

### 第 1 步：项目盘点与参数确认

在动手修改前，先明确目标项目的 4 项基线：

1. **源码基准语言**：确认 `.ui` / `.cpp` / `.h` 是否以简体中文编写。
2. **翻译后端类型**：
   - **后端 A（自定义 JSON 运行时词典）**：维护 `translations/<lang>_dictionary.json`，编译生成 `applocalization_<lang>.inc` 并在运行时查表替换。
   - **后端 B（Qt 原生 `tr()` + `.ts/.qm`）**：源码使用 `tr("中文")` 与 `.ui` 字符串，通过 `lupdate` / `lrelease` + `QTranslator` 加载并在 `changeEvent(QEvent::LanguageChange)` 中刷新。
   - 详见 [中文基准架构与双后端规范](./references/zh_canonical_architecture.md)。
3. **语种形态**：单语外文版、双语切换版，还是多语切换版。
4. **视口与触控基线**：默认按嵌入式触屏 `1024×600`（触控高度 ≥ `48px`、最小可读字号 ≥ `14px`、`DPI=96`、`SCALE=1`）；若为其他分辨率（如 `1280×800`）或桌面可缩放窗口，按项目实际视口覆盖。

### 第 2 步：提取中文词条并划分“可译 / 禁译”边界

运行提取脚本扫描 `.ui`、`.cpp`、`.h`，并可与现有词典或 `.ts` 对比生成漏翻清单：

```bash
python ./scripts/extract_zh_keys.py <project_root> --out extracted_zh.json
# 对比现有词典，仅输出缺失词条
python ./scripts/extract_zh_keys.py <project_root> --dict translations/en_dictionary.json --missing-only
# 对比 Qt .ts 文件，输出缺失词条
python ./scripts/extract_zh_keys.py <project_root> --ts translations/app_en.ts --missing-only
```

同时在代码中梳理并隔离非 UI 自由数据与科学单位：
- 对显示动态业务数据的控件/单元格打标跳过（如 `_i18nSkip` / `_i18nData` / `preserveItem()`）。
- 国际标准科学单位符号（`mbar`、`psi`、`kPa`、`μm`、`ml/min`、`s`）保持原样不翻；非标中文量词（`英寸`、`芯`、`天`、`分钟`）走独立单位格式化层。

### 第 3 步：翻译与自动化词典校验

按 [翻译准确性规范](./references/translation_accuracy_rules.md) 编写或审校译文，重点遵循：
- 维护项目级术语表 `glossary.json`，锁死行业专词，禁止同词多译。
- 带参数的提示整句带 `%1/%2` 入库，禁止半句拼接；单行模板正则强制使用 `[^\r\n]*?` 防止跨行吞词。
- 同词异义使用显式上下文区分（如 `ctx::保存` 或 Qt `tr("保存", "verb")`）。

每次修改词典或 `.ts` 后**必须**运行校验脚本：

```bash
# 校验 JSON 词典（支持术语表与膨胀比检查）
python ./scripts/validate_dictionaries.py translations/en_dictionary.json --lang en --glossary translations/glossary.json
python ./scripts/validate_dictionaries.py translations/ru_dictionary.json --lang ru --glossary translations/glossary.json --max-ratio 2.4

# 校验 Qt .ts 文件
python ./scripts/validate_dictionaries.py translations/app_ru.ts --lang ru --glossary translations/glossary.json
```

若使用后端 A（JSON + `.inc`），校验通过后统一由脚本重新生成 `.inc`，再校验生成一致性：

```bash
python ./scripts/generate_i18n_inc.py --dict translations/en_dictionary.json --out applocalization_en.inc
python ./scripts/generate_i18n_inc.py --dict translations/ru_dictionary.json --out applocalization_ru.inc
```

### 第 4 步：双语 / 多语运行时语言切换审查（含切换功能必做）

只要项目存在运行时语言切换，必须逐条对照 [运行时语言切换准确性规范](./references/runtime_language_switch_rules.md) 落地：

1. **缓存中文基准键**：首次翻译前把中文原文存入控件属性或 `Qt::UserRole`，切语时一律从中文基准键查目标语言，禁止从外文反查中文。
2. **保护动态文本**：检测 `当前文本 != 上次写入译文` 即更新基准缓存；带变量的实时状态（阶段进度、倒计时、记录计数、错误详情）在 `languageChanged` / `QEvent::LanguageChange` 时用最新业务状态重新拼装。
3. **覆盖切换盲区**：同步处理 `QComboBox` 受控枚举项（业务层永远读 `UserRole` 中文原值）、`QTableWidget` 表头与受控列、自绘控件 `update()`、Qt Charts 轴与图例、含文字背景图、`QCalendarWidget`/`QDateTimeEdit` 的 `QLocale`、软键盘默认布局，以及 `QStackedWidget` 中未显示的隐藏页和 `QSettings` 持久化。
4. **屏蔽切语副作用**：批量更新控件文本与下拉框时使用 `QSignalBlocker`，防止误触发查库、标脏、下发指令或重复记录审计日志。
5. **切换后重排与回弹**：切到长语种时自动扩宽/换行/重算表头，切回中文时恢复合理尺寸并清理旧降级字号，防止畸形留白或互相遮挡。

### 第 5 步：组件大小调整与防截断/防断字布局改造

严格按 [防截断与防遮挡布局规范](./references/layout_antitruncation_rules.md) 调整 UI，按优先级执行：

1. **布局治本**：移除不必要的 `setFixedWidth`/`maximumSize`，改用 `QGridLayout`/`QHBoxLayout` 弹性分配 + `setMinimumWidth` + `QSizePolicy::MinimumExpanding`；拥挤单行工具栏改为两行网格；弹窗约束在屏幕可用区内并按需包 `QScrollArea`。
2. **四级自适应**：
   - ① 用 `QFontMetrics::horizontalAdvance()` + 图标/下拉箭头宽 + 样式表左右 `padding`/`border` 计算真实最小宽度；
   - ② 长文案 `QLabel` 开 `setWordWrap(true)`，固定方格按钮在词条内通过 `\n` 按完整单词断行，确保**任何英文/俄文单词都不被拦腰截断**；
   - ③ 固定卡片实在放不下时阶梯降字号（触屏不低于 `14px`）；
   - ④ 仅对超长用户自由数据使用 `elidedText(..., Qt::ElideRight)`。
3. **表格与下拉框专项**：短列 `ResizeToContents`，长列 `Stretch` + `wordWrap(true)` + 行高 `ResizeToContents`；`QComboBox` 启用 `AdjustToMinimumContentsLengthWithIcon`，校验文本区宽度时必须扣除下拉箭头。

### 第 6 步：offscreen 像素级自动化检测与往返回归

参考 [ui_fit_smoke_template.cpp](./examples/ui_fit_smoke_template.cpp) 将像素级 UI 检测接入项目测试套件，在固定渲染环境（`QT_QPA_PLATFORM=offscreen`、`QT_SCALE_FACTOR=1`、`QT_FONT_DPI=96`、目标分辨率如 `1024×600`）下运行：

- **漏翻检查**：外文状态下全量扫描可见控件、表头和下拉项，断言 0 汉字残留；中文状态下断言 0 意外英文回退。
- **文本越界检查**：通过 `QStyle::subElementRect` / `subControlRect` 取出真实文本绘制区，校验宽与高均不溢出。
- **单词显示不全检查**：对多行/换行文本既校验 `boundingRect` 总高度不裁剪，又逐个校验每个独立外文单词宽度不超过容器内容区宽度。
- **遮挡与出界检查**：检查同父容器内可见兄弟控件是否存在非预期几何重叠，以及是否超出父容器或屏幕边界。
- **多轮往返切换检查**（双语/多语版）：至少执行 2 轮 `zh -> en -> zh`（或 `zh -> en -> ru -> zh`），断言动态状态、已填表单、自由数据与下拉框底层业务值 100% 保持不变。
- **截图留档**：导出 `<lang>-<PageName>.png` 做最终目视复核。

---

## 交付验收清单

向用户交付结果前，确认以下 5 项全部满足：

- [ ] `validate_dictionaries.py` 通过（0 占位符错误、0 空译文、0 汉字残留、0 术语冲突）。
- [ ] JSON 方案已重新生成 `.inc`（或 `.ts` 已重新编译 `.qm`），源码与生成物一致。
- [ ] 所有受控业务数据、路径、用户名、科学单位均未被误翻。
- [ ] 双语/多语版完成 ≥ 2 轮往返切语验证，所有隐藏页、动态标签、下拉业务值、图表/背景图、日历和布局回弹均正常。
- [ ] offscreen 像素级测试 0 越界、0 单词显示不全、0 控件遮挡、0 出界，并已复核各语言关键页面截图。
