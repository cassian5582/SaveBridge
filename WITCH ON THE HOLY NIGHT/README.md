# 魔法使之夜 · SaveBridge

Windows / Linux 上运行的《魔法使之夜》存档双向转换程序，带图形界面和命令行。当前版本 **0.3.0**，只需输入原存档，程序自动识别方向并选择新的输出目录。需要 **Python 3.10 或以上**，转换核心没有第三方依赖。

支持的输入与输出：

| 方向 | 输入 | 输出 |
|---|---|---|
| Windows → Switch | `UserData.zip`、`UserData` 文件夹或单个 `.sud` | `savedata000` |
| Switch → Windows（实验） | `savedata000` 或包含它的文件夹 | `WitchOnTheHolyNight000.sud` 等文件 |

**状态说明：**正向转换沿用此前能够在 Switch 读档的实现，并包含文字偏右和首次启动问题的修正。反向转换已实现文件生成、原生格式校验和往返检查，**尚未在 Windows 游戏内验证读档**。目前不能承诺双向无损。

## 启动

### Windows

安装 Python 3.10+，保留安装器中的 Tcl/Tk 组件。双击 **`启动-Windows.bat`**。

也可在此文件夹打开终端：

```powershell
python app.py
```

### Linux

安装 Python 3.10+。图形界面需要 Tk；Debian / Ubuntu 可安装 `python3-tk`。

```sh
sh start-linux.sh
```

无桌面环境时使用下面的命令行方式，不需要 Tk。Linux / Steam Deck 下通过 Proton 运行的游戏使用同一 Windows `.sud` 格式。

## 图形界面操作

1. 选择原存档文件或文件夹。程序自动显示转换方向和预计结果位置。
2. 点击“转换并验证”。不需要提供另一端存档，也不需要填写输出目录。
3. 查看结果及 `conversion_report.json`，特别是 `failed` 和每格的 `notes`。有部分存档不支持时，程序会明确记录，其他可转换格仍会输出。

源存档只读。结果保存在原存档旁的 `原名-to-Switch` 或 `原名-to-Windows` 新文件夹；同名目录已存在时追加 `-2`、`-3` 等编号。Windows → Switch 使用内置默认系统设置，语言跟随 Switch 系统。全局 CG、已读与解锁进度不跨平台迁移。

## 命令行

自动识别并转换 Windows 原存档：

```sh
python app.py "/path/UserData.zip"
```

自动识别并转换 Switch 原存档：

```sh
python app.py "/path/savedata000"
```

如需指定输出位置：

```sh
python app.py "/path/UserData.zip" --output "/path/new-switch-output"
```

命令 `convert --source`、`to-switch --source` 和 `to-pc --source` 也可使用，均只要求一个原存档。原路径所在目录只读时，可用 `--output` 选择可写的新目录。

高级兼容参数仍保留：`to-switch --base` 可沿用指定 Switch 存档的系统设置和全局数据；`to-pc --template` 可保留匹配位置的一部分 Windows 原生状态。这些参数均为可选项。

```sh
python app.py to-pc --source "/path/savedata000" --template "/path/UserData.zip" --output "/path/new-pc-output"
```

Windows 使用 `python` 或 `py -3`，Linux 通常使用 `python3`。路径中有空格时保留引号。

命令退出码：`0` 完整输出；`2` 已输出部分存档但存在失败项；`1` 转换失败。完整参数见 `python app.py --help`。

## 导入游戏

先退出游戏并备份现有完整存档。

- **Switch：**通过模拟器的存档目录或 JKSV 备份恢复流程导入生成的 `savedata000`。只导入该文件，JSON 报告不用放进游戏存档。
- **Windows / Proton：**把生成的 `.sud` 复制到游戏当前实际使用的 `UserData` 目录。保留该目录已有的系统设置、全局存档等其他文件；程序没有转换这些数据。Steam 云可能恢复旧文件，应确认游戏实际读取的是导入后的版本。

正向转换会设置 `G010=1`，避免把已有进度当作首次运行而直接进入新游戏。标题菜单默认选中 CONTINUE，**确认后**续玩；不修改游戏来实现开机自动加载。CONTINUE 使用本次输入中时间最新的手动或自动记录。

如果你在导入后又产生了新进度，再转换时应使用那份最新存档。

## 当前支持范围

- 内置配置对应 **Switch 标题 `0100751018DBA000` 的 v0 基础版**和分析时的 Steam 版本。包含 249 个场景、22,257 个唯一 Switch 文本位置，其中 21,712 个有可用的反向 PC 位置。
- **未验证 Switch 1.0.3 或其他版本的脚本偏移。**反向发现偏移不符会拒绝对应格；不要把这一配置当作所有版本通用。
- 手动格编号保持一致；快速保存使用 Switch 120 / PC 120，Switch 122 续玩记录对应 PC 130。
- 正向仅输出本次输入的存档格并重设续玩状态。默认使用新的系统设置；可选 `--base` 会保留指定基础档的系统设置和全局数据，但不合并其存档格。
- 空白文本位置在正向转换中退回场景开头。此前提供的源编号 `007`、`022` 属于此情况；报告会标记 `scene_restart_fallback`。
- 反向仅支持能唯一定位的消息记录，以及上述明确的场景开头回退记录。选择分支、其他特殊记录或模糊标识会报错，避免猜测位置。
- 可迁移剧情位置、常规剧情变量、常见静态画面图层和基础 BGM。复杂动画、特效、语音、循环音效、VM 调用栈和回溯历史未完整映射。
- CG、已读、全局解锁不跨平台迁移。正向默认生成空的全局进度；反向需要在导入时保留 Windows 游戏原有系统档。
- 反向生成的 PC 存档只有一个状态，缩略图为黑色占位图；不包含游戏截图渲染器。

## 验证与源码

```sh
python -m unittest discover -s tests -v
```

18 项测试覆盖原生 SDC 解码、校验错误、编码边界、原生脚本位置、PC 虚拟机上下文、文件封装、BGM、带符号章节编号、文字模式、启动标志、单输入自动识别、内置默认设置、自动输出及覆盖保护。

实际样本和平台验证详情见 `VALIDATION.md`。Windows 已运行命令行和自动化测试；当前机器没有可用 Linux 环境，Linux 实机及图形界面的人工操作仍待验证。

`profiles/woh-v0.json.gz` 是本地生成的位置与资源编号索引，运行转换时无需安装游戏或访问旧工作目录。它不包含完整脚本、对白、图片、可执行代码或密钥。更换游戏版本需要重新分析并构建匹配配置，不能只改版本名称。

开发辅助工具 `tools/build_profile.py` 可用用户自己的 PC 游戏文件、已展开的 Switch 主程序和 `allscr.mrg` 重建当前布局的配置，参数见该工具的 `--help`。

格式参考与许可见 `THIRD_PARTY.md` 和 `LICENSE`。
