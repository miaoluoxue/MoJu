# MoJu 莫聚

简体中文 · [English](README.en.md) · [非商业许可证](LICENSE)

MoJu 把一次 Codex 开发任务拆成可核对的验收项。你可以让 Claude 制定标准、审查改动，也可以从命令行或 Python 直接调用本机 Codex。每轮单独保存任务说明、执行日志和报告，方便追查“改了什么、测了什么、哪些还没验证”。

例如，修复 CSV 导出时，把“支持中文”写成“含中文、逗号和换行的字段，导出后重新读入应与原值相同”。Codex 提交测试证据，你或 Claude 再用另一组数据复核。

## [MoJu 2.0.0 · 正式版下载](https://github.com/miaoluoxue/MoJu/releases/tag/v2.0.0)

新项目用 `moju plan --root ROOT --job JOB "需求" --item "A1:验收标准"`，先读 [闭环操作说明](skills/moju/SKILL.md) 再批准计划；仅 `plan` 不调用模型。以下为仍可使用的旧版入口。

Windows：把 `install.ps1` 和 Wheel 放到同一个空目录，检查脚本后运行 `./install.ps1`，再用 `.venv/Scripts/moju.exe`。其他平台在虚拟环境运行 `python -m pip install ./moju_codex-2.0.0-py3-none-any.whl`。也可直接导入 `moju.skill`。以下为新版任务模式，先创建再复核合同；`resume` 和 `start` 会写项目、消耗额度。

```sh
moju init "Fix CSV export" --root ../my-app --job ../demo --item "Round-trip quoted fields" --limit 3
moju status --job ../demo
moju resume --root ../my-app --job ../demo
moju review --job ../demo
moju dashboard ../demo -o report.html
```

```python
from moju import MoJu
agent = MoJu('../my-app', '../demo')
print(agent.status())
```

`start` 合并初始化和执行。`stop --job ../demo` 在下一轮前暂停；`resume` 读取记录开启新会话，不复原模型上下文。意外中断须先检查进程和差异，确认停止后才可移除残留 running.lock。看板是本地快照，重新生成需换文件名。`--model` 选择当前 CLI 支持的模型。`--token-limit` 在轮次之间检查已报告用量，不能限制单轮费用。

仅在可信隔离环境显式使用 `--verify --rounds 2`：会在宿主机执行项目及模型修改后的 unittest 代码。仅在模型报告通过而独立测试失败（7）时才返工；空测试、跳过、重复失败或预算不足则停止。

`moju batch --root ../my-app --out ../parallel --workers 2 --task "Fix CSV" --task "Fix UI"` 从已提交的 HEAD 创建独立工作树，不自动合并或清理。跨环境时，在独立交换目录写入 `request.json`，内容为 `{"goal":"Fix CSV"}`，本机执行 `moju bridge --share ../exchange --root ../my-app --job ../fresh`，核对后输入 APPROVE。每个交换目录仅一次，result.json 的 ok 只表示模型自报成功。

## 快速开始

需要 Python 3.9+、Git 和配置好的 [Codex CLI](https://github.com/openai/codex)。以下示例使用 `python`；Windows 可换成 `py -3`，macOS/Linux 可换成 `python3`。

```sh
git clone https://github.com/miaoluoxue/MoJu.git
cd MoJu
python moju.py doctor
```

`doctor` 只检查 CLI 路径、版本和可用参数，不调用模型。若找不到 CLI，可将 `CODEX_BIN` 设为可执行文件的完整路径。Windows 也会尝试查找微软商店版内置 CLI。

MoJu 沿用 Codex 当前配置，包括通过 CC Switch 生效的配置。它不会切换服务商。`doctor` 无法确认服务端能力；如需实测，运行 `python moju.py probe`。若建议文本模式，改用 `python moju.py probe --plain`。每次探测都会在空目录发起一次只读模型请求，可能计费。

## 用 Claude 监督开发

在仓库根目录运行 `python build_skill.py`，将生成的 `dist/moju.skill` 导入支持该格式的客户端。可先查看[技能指令](skills/moju/SKILL.md)，再这样提出需求：

> 使用 MoJu 接管这个项目。先复现 CSV 导出问题，只改导出器和测试。让 Codex 实现修复，你用另一组数据独立验证，列出没有验证的情况。

客户端需能访问项目和本机 CLI，才能直接委派。若环境隔离，可在本机执行下方命令，再交回脱敏报告。MoJu 每次执行一轮，不是常驻后台服务。

## 用命令行运行一轮

假设 `../my-app` 是你信任的干净 Git 工作区。在它**外部**新建 `../csv-job`，放入两个 UTF-8 文件。目录不能互相嵌套。

**`job.json`** 定义验收项和最大轮数：

```json
{
  "goal": "修复 CSV 导出",
  "scope": "只修改导出器和测试，保持公开接口不变",
  "items": {
    "A1": "中文、逗号和换行字段导出后能无损读回",
    "A2": "原有测试无新增失败"
  },
  "limit": 3
}
```

**`brief.txt`** 说明本轮如何验证：

```text
先用最小样例复现，再修复并运行回归测试。报告实际命令、结果和未验证项。
```

确认允许当前模型服务处理该项目后，选择命令行或 Python 其中一种执行。`run` 可写入项目并消耗额度。文本模式在命令末尾加 `--plain`。

```sh
python moju.py run ../my-app ../csv-job A1 A2 --timeout 600
```

## 从 Python 调用

在虚拟环境中从仓库根目录运行 `python -m pip install .`，即可使用 `import moju` 和 `moju` 命令。以下代码与上面的命令等效，重复执行会启动新一轮。另见 [example.py](example.py)。

```python
import moju

result = moju.run('../my-app', '../csv-job', ['A1', 'A2'], timeout=600)
print(result.code, result.message)
print(result.directory, result.report)
```

## 如何验收

打开 `../csv-job/turn-001/`，核对 `report.json` 或 `report.txt`、`events.jsonl` 或 `stdout.txt`，再检查项目差异并重跑关键测试。日志可能包含私有源码，请勿直接公开。

| `run` 返回码 | 含义与下一步 |
| --- | --- |
| `0` | 结构化报告自报通过；仍需独立验证。 |
| `6` | 普通文本已保存，等待人工复核。 |
| `5` | 回执不完整或验收项未通过，检查记录。 |
| `4` | 超时；先检查残留进程和已写入的文件。 |
| `1` / `2` | 检查环境、输入、执行错误或轮次上限。 |

标准模式需要 `--json` 和 `--output-schema`。旧版 CLI 可尝试 `--plain`；无法识别沙箱选项时停止。失败也可能留下改动，检查后再决定是否重跑。轮次上限不是费用上限。

## 许可与致谢

MoJu 源码公开，非商业用途按[许可证](LICENSE)免费使用。企业内部生产、商业软件开发、收费外包等用途须事先取得书面授权。可通过 [Issues](https://github.com/miaoluoxue/MoJu/issues) 联系落雪喵，请勿提交敏感信息。

工作流受 [Whetstone](https://github.com/shoal-rat/whetstone) 启发。第三方材料适用各自的许可，详见[第三方声明](THIRD_PARTY_NOTICES)。
