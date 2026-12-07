# Qt Widgets 防截断、防单词显示不全与防遮挡布局规范

本规范默认面向 **`1024×600` 嵌入式触屏**（触控目标高度 ≥ `48px`、最小可读字号 ≥ `14px`、`DPI=96`、`SCALE=1`），所有策略同样适用于 `1280×800` 及桌面可缩放窗口（只需按目标视口参数调整最小尺寸基准）。

---

## 1. 截断、断字与遮挡的 5 类典型根因

1. **硬编码固定宽/最大宽**：中文 4 字 `80px` 够用，写成 `setFixedWidth(90)` 或 `.ui` 里 `maximumSize.width = 90`，译成英文/俄文后右侧直接被裁切。
2. **忽略控件内部装饰占用**：只算文字宽度，没扣除 `QPushButton` 的图标 + 样式表左右 `padding`/`border`、没扣除 `QComboBox` 右侧下拉箭头（通常 `28–36px`）、没扣除 `QCheckBox` 勾选框宽度，导致最后一个单词被遮挡。
3. **固定单行容器塞多控件**：查询过滤条在中文下 6 个控件排成一行 `QHBoxLayout`，译成俄文后总最小宽超过 `1024px`，挤压相邻控件或超出右边界。
4. **`QLabel` 换行但容器宽度小于单个长单词**：开启 `wordWrap(true)` 后，若容器宽小于某个独立外文单词宽度（如俄文长词 `Самодиагностика`、`Администратор`），单词会被强行切断或右侧吃字。
5. **切换语言不触发布局重算**：从中文切到英/俄文后，表格列宽、行高或按钮宽度未刷新，导致文字溢出单元格或盖住相邻控件。

---

## 2. 布局层治本策略（优先于改字号）

### 2.1 表单与标签列
- **禁止**在 `.ui` 中给表单左侧 `QLabel` 写死窄 `maximumSize.width`。
- 统一用 `QGridLayout` 或 `QFormLayout`，标签列设 `stretch = 0`、输入框列设 `stretch = 1`，让布局自动按当前语言最宽标签对齐整列。
- 若标签较长（如俄文带单位的阈值说明），允许标签 `setWordWrap(true)` 并在合理位置换行，同时保持对应输入框垂直居中对齐。

### 2.2 工具栏与查询筛选栏
- 在 `1024×600` 下，单行筛选条件超过 4 组（标签 + 控件）时，**不要硬挤在一行 `QHBoxLayout`**；直接改用两行 `QGridLayout`（如第一行放时间/用户/状态，第二行放操作类型与查询/重置按钮），保证每项触控高度 ≥ `48px` 且横向留足余量。
- 顶部或底部操作按钮排布时，优先通过减小按钮间 `horizontalSpacing`（如 `60 -> 24~34`）和容器左右边距释放横向空间，不要把按钮压到字贴边。

### 2.3 表格（`QTableWidget` / `QTableView`）
- **列宽策略分层**：
  - 序号、勾选框、短状态列：`QHeaderView::ResizeToContents`（外加左右安全余量，如 `16–24px`）；
  - 操作按钮列：根据当前语言行内按钮真实宽度总和 + 间距动态计算固定宽（如俄文操作列需大于中文）；
  - 详情、备注、操作描述等长文本列：`QHeaderView::Stretch` 或给足宽，并开启 `table->setWordWrap(true)`。
- **表头防截断**：短表头译文过长时使用 `\n` 两行显示（如 `"流量\n(ml/min)"`），必要时调高 `horizontalHeader()->setMinimumHeight(...)`。
- **行高防垂直裁剪**：启用换行的长文本行，设置 `verticalHeader()->setSectionResizeMode(QHeaderView::ResizeToContents)`（或按需对特定行启用，兼顾大表性能）。

### 2.4 下拉框（`QComboBox`）
- 开启 `combo->setSizeAdjustPolicy(QComboBox::AdjustToMinimumContentsLengthWithIcon)`。
- 校验显示区宽度时，必须通过 `style()->subControlRect(QStyle::CC_ComboBox, &opt, QStyle::SC_ComboBoxEditField, combo)` 取出扣除下拉箭头后的真实区域，确保当前选中项和展开列表项都不被右侧箭头遮挡。
- 弹出列表（`combo->view()`）的最小宽度按所有项中最长项的 `fontMetrics().horizontalAdvance(item) + 32` 设置，防止下拉菜单项被截断。

### 2.5 弹窗与对话框
- 弹窗宽高不得超过父窗口/屏幕可用区（`1024×600` 建议至少留 `16px` 安全边距），居中逻辑限制在 `availableGeometry()` 之内。
- 正文提示 `QLabel` 必须 `setWordWrap(true)`；长正文或长表单放入 `QScrollArea`（开启 `setWidgetResizable(true)`），绝不允许按钮栏被挤出屏幕底部。
- 倒计时或动态加长的按钮（如 `"Да (3 с)"`）预先按最长状态字符串测量最小宽度，防止倒计时数字变化时按钮抖动或裁字。

---

## 3. 控件文本四级自适应策略（按严格优先级执行）

当某一控件翻译后文本超出当前绘制区时，按以下顺序逐级解决，**不要跳级**：

### 第 1 级：按真实绘制需求扩宽 `minimumWidth`（首选）
在布局允许横向扩展的前提下，动态计算并设置最小宽：
```cpp
// 示例：同时考虑文本宽、图标宽与样式表左右留白
int computeMinButtonWidth(const QPushButton *btn, int baseMinWidth, int extraHorizontalPadding = 32) {
    int maxLine = 0;
    for (const QString &line : btn->text().split('\n')) {
        maxLine = qMax(maxLine, btn->fontMetrics().horizontalAdvance(line));
    }
    const int iconWidth = btn->icon().isNull() ? 0 : (btn->iconSize().width() + 6);
    return qMax(baseMinWidth, maxLine + iconWidth + extraHorizontalPadding);
}
```
> 注意：`extraHorizontalPadding` 必须覆盖 QSS 中的 `padding-left + padding-right + border-left + border-right`（例如样式表左右各 `20px` padding 加 `1px` border，则至少需要 `42px`）。

### 第 2 级：完整单词换行（固定宽度卡片/磁贴/多行标签）
- `QLabel` 开启 `setWordWrap(true)`，同时保证容器宽度 **≥ 译文中任意单个独立单词的像素宽度**，确保只在空格/连字符处换行，绝不把单词拦腰断开。
- `QPushButton` 本身不支持自动 `wordWrap`：对固定尺寸方格大按钮，在词条中通过 `\n` 手工按完整单词断行（最多 2～3 行），并校验总高度 `fontMetrics().height() + (lines - 1) * fontMetrics().lineSpacing() <= contentRect.height()`。

### 第 3 级：阶梯降字号（空间确实刚性受限时）
仅在布局已无法再扩宽、且不适合增加行数时启用阶梯降字号：
- 先记录控件的初始基准字号（存于动态属性 `_i18nBasePixelSize`），每次重算前**先重置回基准字号**（保证切回中文能自动恢复）；
- 按 `base -> base-1 -> base-2 ...` 递减测试，直到文本宽度与高度同时满足真实内容区；
- **硬底线**：嵌入式触屏不低于 `14px`（桌面端不低于 `11px`）；若降到底线仍放不下，必须回到第 2 级改布局或精简译文，不允许把字缩到看不清。

### 第 4 级：省略号兜底（仅限不可控自由数据）
- `fontMetrics().elidedText(caption, Qt::ElideRight, availableWidth)` **只能用于用户自由输入或外部长数据**（用户名、文件名、路径、Wi-Fi SSID、备注预览），并配合 `setToolTip(caption)` 保留完整信息查看能力。
- **严禁**对固定 UI 按钮、导航菜单、字段标签、表头或错误提示使用省略号应付截断。

---

## 4. 防遮挡自查要点

- 绝对定位（手动 `move()` / `setGeometry()`）控件极易在多语下遮挡：能放进 Qt Layout 的全部迁移到 Layout；必须绝对定位的浮层（如角标、语言切换按钮）显式标记 `_i18nOverlay = true` 并在切换语言后根据父窗口 `rect()` 重新定位。
- 避免给 `QStackedWidget` 中高页面撑大整个主窗口：固定分辨率仪器界面可按需设置合理的 `sizePolicy` 并断言每个页面切换后 `page->size() == targetViewportSize`。
