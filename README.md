# SaveBridge

《魔法使之夜》（WITCH ON THE HOLY NIGHT）Windows / Switch 存档双向转换工具，提供图形界面和命令行，可使用 Python 3.10+ 在 Windows 和 Linux 上运行。

当前版本：**0.2.0**。支持配置：Switch 标题 `0100751018DBA000` 的 **v0 基础版**及对应 Steam 构建。

## 快速开始

进入程序目录：

```sh
cd "WITCH ON THE HOLY NIGHT"
```

- **Windows**：**安装 Python 3.10+**（包含 Tcl/Tk），双击 `启动-Windows.bat`，或执行 `python app.py`。
- **Linux**：**安装 Python 3.10+**，执行 `sh start-linux.sh`。图形界面需要 Tk；Debian / Ubuntu 的对应包为 `python3-tk`。

无桌面环境可直接使用命令行，不需要 Tk。

## 转换示例

以下命令在程序目录运行。Linux 通常将 `python` 替换为 `python3`；Windows 也可以使用 `py -3`。

Windows → Switch：

```sh
python app.py to-switch --source "/path/UserData.zip" --base "/path/savedata000" --output "/path/new-switch-output"
```

Switch → Windows（实验）：

```sh
python app.py to-pc --source "/path/savedata000" --output "/path/new-pc-output"
```

正向输入可使用 `UserData.zip`、`UserData` 文件夹或单个 `.sud`；需要一份 Switch 基础存档来保留系统设置及全局数据。反向可通过 `--template` 提供 Windows 参考档。

结果写入新目录，源存档只读。导入前备份当前游戏存档，并检查输出中的 `conversion_report.json`。

完整操作、导入方法和格式限制见 [程序使用说明](WITCH%20ON%20THE%20HOLY%20NIGHT/README.md)。

## 当前状态

- 正向转换基于已由用户确认可在 Switch 读档的实现，包含文字位置与首次启动标志修正。
- 反向已实现 `.sud` 生成、结构检查和往返验证，**尚未在 Windows 游戏内验证读档**。
- 已通过 12 项自动化测试和 29 条记录的往返检查。Linux 实机及图形界面的人工操作尚待验证。
- CG、已读、全局解锁、回溯历史及复杂效果未完整跨平台迁移；不同游戏版本需要匹配的兼容配置。

详见 [验证记录](WITCH%20ON%20THE%20HOLY%20NIGHT/VALIDATION.md)。

## 仓库结构

```text
WITCH ON THE HOLY NIGHT/
  app.py                  图形界面与命令行入口
  savebridge/             编解码及双向转换核心
  profiles/               版本兼容索引
  tests/                  自动化测试与最小格式样本
  tools/                  兼容索引构建工具
  README.md               完整使用说明
  THIRD_PARTY.md          第三方来源说明
dist/                     本地发布压缩包，不纳入 Git
LICENSE                   MPL-2.0 开源协议
```

运行测试：

```sh
python -m unittest discover -s "WITCH ON THE HOLY NIGHT/tests" -v
```

项目运行不依赖第三方 Python 包，图形界面使用标准库 Tkinter。发布包包含启动脚本、源码、兼容索引和说明，可复制到其他电脑使用。

## 开源协议

源码采用 [Mozilla Public License 2.0](LICENSE)。修改并分发受 MPL 覆盖的源码文件时，应遵守该协议的源码提供及声明保留要求。

项目参考了 AuroraWright/knife 的 MPL-2.0 格式定义；详细归属与其他研究资料见 [第三方说明](WITCH%20ON%20THE%20HOLY%20NIGHT/THIRD_PARTY.md)。游戏名称及相关权利归各自权利人所有。
