# dsh-qt-i18n-layout-guard

[English](README.md) | 中文

这是一个 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness)（`dsh`）插件，把 **`qt-i18n-layout-guard`** 技能打包给以简体中文为唯一基准键的 Qt Widgets 项目使用。

技能覆盖一条完整闭环：提取中文 UI 词条、校验翻译、审查运行时语言切换、修复布局中的文字截断与断字，并用 offscreen 像素级检查守住结果。

![固定宽度控件右侧把英文单词拦腰截断并显示红色警告标记，而弹性控件在同一位置按完整单词换行显示两行并显示绿色通过标记](docs/preview.png)

## 这个插件做什么

插件向技能目录新增一个技能。它不注册工具、命令或界面，不导入其他 DSH 包，没有 npm 依赖也没有构建步骤：一行 Host 插件挂载本包，提供者读取随包的 `SKILL.md` 并把技能发布到注册表。

技能覆盖：

- **词条提取** —— 扫描 `.ui`、`.cpp`、`.h` 中的中文 UI 词条；与现有 JSON 词典或 Qt `.ts` 对比，列出漏翻清单。
- **翻译校验** —— JSON 词典与 `.ts` 的占位符一致性、空译文与残留中文、术语表一致性、膨胀比预警，以及可选的 `.inc` 同步检查。
- **运行时切语** —— 缓存中文基准键、重拼动态状态文案，覆盖下拉框、表格、隐藏页、图表、日历与持久化设置，并在批量改写界面时屏蔽业务信号。
- **防截断布局改造** —— 去掉把单词拦腰截断的固定宽度，按完整单词换行，在触屏字号下限内阶梯降字号，`elidedText()` 只用于用户自由数据。
- **offscreen 适配回归** —— Qt 冒烟测试模板断言：无残留中文、文本不溢出、无断字、无控件遮挡，并验证固定渲染分辨率（默认 1024×600 触屏基线）下多轮切语后业务值不变。

## 安装

> 已发布到 npm：**`dsh-qt-i18n-layout-guard`**。可以按包名从 npm registry 安装，也可以从本 GitHub 仓库或本地目录安装。

### DSH Desktop

1. 打开 **插件** → **添加插件**（英文界面：**Plugins** → **Add plugin**）。
2. 粘贴包名：

   ```text
   dsh-qt-i18n-layout-guard
   ```

   粘贴 GitHub 仓库地址也可以：`https://github.com/Xiaoguapi114/dsh-qt-i18n-layout-guard`。
3. 确认来源后点 **安装**。
4. 如果 DSH 提示需要重启，请重启应用，然后新开一个会话。技能会出现在该会话的技能目录中。

### 命令行

```sh
# npm 包名（推荐）
dsh plugin --profile <profile> add dsh-qt-i18n-layout-guard

# GitHub 简写
dsh plugin --profile <profile> add github:Xiaoguapi114/dsh-qt-i18n-layout-guard

# 完整仓库地址
dsh plugin --profile <profile> add https://github.com/Xiaoguapi114/dsh-qt-i18n-layout-guard
```

`<profile>` 换成你的宿主实际使用的配置档（Desktop 应用是 `desktop`，`dsh web` 是 `web`，以此类推）。

### 本地目录

在 **添加插件** 中选择本目录的绝对路径，或按路径安装：

```sh
dsh plugin --profile <profile> add /绝对路径/dsh-qt-i18n-layout-guard
```

安装只是把该目录链接进配置档，没有构建步骤。

## 使用技能

- 直接提出 Qt 翻译、多语言切换、截断或布局适配需求，具备 `skill` 工具的模型会自行发现并加载。
- 用 `skill` 工具显式加载，名称为 `qt-i18n-layout-guard`。
- 在输入中以 `/qt-i18n-layout-guard` 显式调用。

加载后，技能会把本包内的 `assets/qt-i18n-layout-guard` 作为资源基准目录，说明中的 `references/`、`scripts/`、`examples/` 路径都从已安装的插件解析。辅助脚本需要 Python 3；offscreen 检查需要 Qt/CMake 构建环境。

## 包内结构

| 路径 | 作用 |
|---|---|
| `package.json` | 包清单；声明 `dsh.bundle.patch`、locale 导出与展示图标。 |
| `cordis.patch.yml` | Bundle 层：插入一行 Host 插件 `id: qt-i18n-layout-guard`，`name` 指向本包。 |
| `index.js` | Host 插件：注册随包技能提供者；发现阶段读取 `assets/qt-i18n-layout-guard/SKILL.md` 的 frontmatter，加载阶段读取正文，并把资源目录作为资源基准。 |
| `assets/qt-i18n-layout-guard/` | 技能本体：`SKILL.md`、`references/`、`scripts/`、`examples/`。 |
| `locale/*.json` | 插件管理器的展示元数据（英文与中文）。 |
| `docs/` | 详情文档、功能配图与市场图标。 |

## 实现说明

`cordis.patch.yml` 是 Bundle 层，选中该 Bundle 后本包会作为一行 Host 插件挂载。它的 `apply` 调用 `ctx.skills.registerProvider` 注册一个“随包技能”提供者：同名项目级/用户级技能会覆盖它，不同名则互不影响。目录摘要取自 `SKILL.md` frontmatter 的 `description`，完整正文在加载时读取。`SKILL.md` 缺失或不可读时只记录一次警告并从目录中省略，不会导致配置档启动失败；临时性读取错误会在下次发现时重试。

## 环境要求

- DSH `0.2.x` —— 开发与验证基于 `0.2.2-rc.5`。插件只使用 `ctx.skills.registerProvider`，不绑定具体 DSH 包版本。
- Python 3，用于 `assets/qt-i18n-layout-guard/scripts/` 下的三个辅助脚本。
- Qt/CMake 构建与测试环境，用于 `examples/ui_fit_smoke_template.cpp` 及其 offscreen 检查。

## 停用 / 卸载

在 **插件** 页面关闭或移除本 Bundle，下一个会话起技能就从目录中消失。停用不会改动任何项目文件，安装本身也不会主动修改项目。

## 开发说明

没有构建步骤。

```sh
node --check index.js

# 把本地目录安装进配置档并启用 Bundle
dsh plugin --profile <profile> add "$(pwd)"
```

技能正文是 `assets/qt-i18n-layout-guard/` 下的普通 Markdown，修改时请保留 frontmatter。新开会话（或重载插件）即可生效。

## 社区目录

插件已发布到 npm（`dsh-qt-i18n-layout-guard`），并已提交到 [awesome-dsh-plugin](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin) 目录：[PR #21510](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin/pull/21510)。该 PR 合并后会出现在目录站点，以及 [dsh-market](https://github.com/dsh-market/dsh-market) 的 **插件市场** Tab 中，可按名称搜索、一键安装。DSH 官方实验性的 **Discover** 页与 `plugin_market` 工具读取的 format-1 社区索引也会在合并后收录 npm 版本。

## 许可证

[MIT](LICENSE)
