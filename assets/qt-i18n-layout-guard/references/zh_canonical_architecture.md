# 中文基准架构与双后端落地规范

本文档定义以**简体中文为基准键（canonical key）**的多语言架构，同时覆盖两种常见 Qt Widgets 实现路径。

---

## 1. 统一核心原则：以中文为唯一基准键

- **界面源码基准**：`.ui` 文件与 C++ 代码中的固定界面文案统一使用规范的简体中文（如 `"设备信息"`、`"校准有效期：%1 天后到期"`）。
- **数据库与协议稳定值**：若项目历史数据库以中文存枚举值（如 `"超级管理员"`、`"通过"`、`"聚醚砜"`、`"水"`），则显示层与存储层天然对齐，无需二次反向猜词；若数据库存英文/数字编码（如 `"PASSED"`、`1`），则建立明确的 `code -> 中文基准键 -> 目标语` 单向映射函数，**不要让显示文本直接耦合数据库查询条件**。
- **词典方向**：词典映射一律为 `简体中文 -> 目标语言`（如 `en_dictionary.json`、`ru_dictionary.json`）。中文模式下直接返回基准键（或经极少数规范化别名），非中文模式下按当前语种查对应词典。
- **旧英文基准项目提醒**：若待维护项目当前源码已是英文基准，应先与用户确认是否迁移；**禁止在同一工程里混用“部分中文键 + 部分英文键”**，否则极易出现双语回切漏翻和缓存失配。

---

## 2. 后端 A：自定义 JSON 运行时词典（嵌入式 `.inc`）

适合大量动态创建控件、历史页面未全面包 `tr()`、或希望免部署外部 `.qm` 文件的嵌入式 Qt Widgets 项目。

### 2.1 文件组织

```text
project/
├── translations/
│   ├── glossary.json          # 行业术语表（中文 -> {en, ru, ...}）
│   ├── en_dictionary.json     # 英文词典（简体中文 -> English）
│   └── ru_dictionary.json     # 俄文词典（简体中文 -> Русский）
├── applocalization.h
├── applocalization.cpp
├── applocalization_en.inc     # 由 generate_i18n_inc.py 自动生成，禁止手改
└── applocalization_ru.inc     # 由 generate_i18n_inc.py 自动生成，禁止手改
```

### 2.2 关键实现要点

1. **查表与模板匹配**：
   - 先做 `QHash<QString, QString>` 精确命中（`O(1)`）。
   - 未命中时再匹配含 `%1/%2` 的模板表：模板按固定字面量长度**降序**排列，避免短模板抢匹配；
   - **单行模板正则必须使用 `([^\r\n]*?)`**，仅当模板源串本身包含 `\n` 时才允许 `(.*?)`，彻底杜绝单行模板跨行吞掉第二行状态文本；
   - 固定字面量字符数过短的模板（如 `< 2` 个中文字符且无明确分隔符）不得加入自动模板匹配，防止误伤自由数据。
   - 多行拼接文本在整段未命中时按 `\n` 逐行翻译并保留原换行结构与首尾空白。
2. **控件树自动应用与基准缓存**：
   - 安装 `QApplication` 事件过滤器拦截 `QEvent::Show` / `QEvent::Polish`（可配合低频安全兜底刷新），在 `applyOne(QWidget *)` 中统一处理控件文本。
   - 首次改写前在对象属性 `_i18nSource_<field>` 写入中文基准键，同时记录 `_i18nLast_<field>` 和 `_i18nLang_<field>`。
3. **显式保护边界 API**：
   - `setSkipLocalization(QObject *)`（属性 `_i18nSkip`）：整棵子树跳过自动翻译（例如语言选择弹窗中的 `"简体中文"` / `"English"` / `"Русский"` 按钮）。
   - `markDataWidget(QWidget *)`（属性 `_i18nData`）：动态数据标签（当前登录用户名、Wi-Fi SSID、IP、批号、序列号、文件路径）永不翻译。
   - `localizeCombo(QComboBox *)`：仅对显式 opt-in 的固定枚举下拉框生效，并在 `Qt::UserRole + N` 保存中文业务原值；提供 `comboCanonicalText(combo)`、`setComboCanonicalText(combo, zh)` 供业务代码读写，禁止业务代码直接取 `combo->currentText()` 去查库。
   - `localizeItem(QTableWidgetItem *)` / `preserveItem(QTableWidgetItem *)`：表头默认翻译，表体单元格默认**不翻译**，仅对显式标记的枚举列/单元格翻译。

---

## 3. 后端 B：Qt 原生 `tr()` + `.ts/.qm`

适合新建标准 Qt 项目、使用 Qt Linguist 交付专业翻译团队、或已有完整 `retranslateUi()` 体系的项目。

### 3.1 文件组织

```text
project/
├── translations/
│   ├── glossary.json          # 术语表（供 validate_dictionaries.py 核验 .ts）
│   ├── app_en.ts              # lupdate 从中文源码提取并翻译
│   └── app_ru.ts
└── CMakeLists.txt             # qt_add_translations / lrelease 编入 qrc
```

### 3.2 关键实现要点

1. **编码与写法规范**：
   - 所有源码保存为 UTF-8（无 BOM 或 CMake 开启 `/utf-8`），`tr("中文文案")` 直接写简体中文。
   - 带动态参数使用 `tr("校准有效期：%1 天后到期").arg(days)`，禁止 `tr("校准有效期：") + QString::number(days) + tr(" 天后到期")`。
   - 同词异义用第二个参数消歧：`tr("设置", "noun-title")` vs `tr("设置", "verb-action")`。
2. **标准更新流程**：
   - 每次改动 UI 或源码中文后执行 `lupdate` 更新 `.ts`；
   - 运行 `validate_dictionaries.py translations/app_ru.ts --lang ru --glossary translations/glossary.json` 校验占位符、空译文、未完成状态 (`type="unfinished"`)、汉字残留与术语一致性；
   - 运行 `lrelease` 编译 `.qm` 并打进资源文件。
3. **运行时切换必须重写 `changeEvent`**：
   - 切换语种时先 `qApp->removeTranslator(&old)`，再 `qApp->installTranslator(&next)`（中文切回时移除外文 translator 即恢复源码中文）。
   - 每个含 `.ui` 或代码创建控件的 `QWidget` 子类必须重写：
     ```cpp
     void MyWidget::changeEvent(QEvent *event) override {
         QWidget::changeEvent(event);
         if (event->type() == QEvent::LanguageChange) {
             ui->retranslateUi(this);
             retranslateDynamicUi(); // 刷新手写控件、表头、动态状态、布局尺寸
         }
     }
     ```
   - `QComboBox` 的枚举项与业务值分离：使用 `addItem(tr("全部结果"), QStringLiteral("全部结果"))`，业务层始终读取 `combo->currentData().toString()`，在 `retranslateDynamicUi()` 中仅更新每个索引的显示文字而不改动 `itemData`。

---

## 4. 两套后端的共同边界清单

| 数据类别 | 是否翻译 | 推荐处理方式 |
| :--- | :---: | :--- |
| 静态按钮、标签、菜单、弹窗标题、占位符、表头 | 是 | 进入词典 / `.ts` |
| 系统内置角色/状态/测试类型/润湿液/材质枚举 | 是 | 受控白名单映射 + 保留中文原值用于存库与查询 |
| 用户名、自定义角色名、滤芯编码、批号、备注 | **否** | 打 `_i18nData` / `preserveItem` / 独立渲染，原样展示 |
| 文件路径、U 盘卷标、Wi-Fi SSID、IP 地址 | **否** | 作为 `.arg(path)` 参数传入，绝不把整句结果再送翻译器 |
| 科学单位符号（`mbar`、`psi`、`kPa`、`μm`、`ml/min`、`s`） | **否** | 国际标准符号直出 |
| 非标中文量词（`英寸`、`芯`、`天`、`分钟`） | 是 | 仅对正则匹配的纯数值后缀转换（如 `2.5英寸` → `2.5 inch`），自由文本原样保留 |
| 串口协议指令、下位机原始错误码（如 `0X000D`） | **否** | 仅翻译错误码对应的文字说明，保留原始十六进制码 |
