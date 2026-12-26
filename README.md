# MoJu 莫聚 2.0.0

[下载安装包](https://github.com/miaoluoxue/MoJu/releases/tag/v2.0.0) · [English](README.en.md) · [Claude 监督手册](skills/moju/SKILL.md) · [许可](LICENSE)

MoJu 让 Claude 按验收标准监督本机 Codex，也可以由你直接使用 CLI 或 Python 复核。每轮对照模型报告、命令日志和文件变化，记录哪些结果已复现、哪些需要返工。

例如，Codex 声称 `npm test` 通过，但日志里退出码为 1，测试文件还被删除了。MoJu 会标出这两处矛盾，暂停自动推进。下一轮不再删文件，也不会自动消除上一轮的高风险告警。[查看对应测试](tests/test_flow.py)

## 选择安装方式

| 使用场景 | 操作 |
| --- | --- |
| Claude 技能 | 导入 [moju.skill](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/moju.skill)。本地插件市场用户可改用 [moju-plugin.zip](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/moju-plugin.zip)，解压后添加目录。 |
| Windows | 将 [install.ps1](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/install.ps1) 与 [Wheel](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/moju_codex-2.0.0-py3-none-any.whl) 放在同一空目录。检查脚本后在 PowerShell 运行 `./install.ps1`。使用 `.\.venv\Scripts\moju.exe doctor`，或先激活这个虚拟环境。 |
| Python / 命令行 | 在虚拟环境中运行 `python -m pip install ./moju_codex-2.0.0-py3-none-any.whl`。从源码安装用 `python -m pip install .`，构建技能与插件用 `python build_skill.py`。 |

需要 Python 3.9+。开发任务建议使用干净的 Git 工作区，委派前配置 [Codex CLI](https://github.com/openai/codex)。`moju doctor` 检查本机命令参数，不调用模型。它优先读取 `CODEX_BIN`，也支持查找 Windows 商店版和 PATH。MoJu 沿用当前 CLI 配置，包括已生效的 CC Switch 配置，不自动切换服务商。`moju probe` 会发起可能计费的只读请求；普通文本模式用 `moju probe --plain`。

## 第一次使用：先规划，不调用模型

以下命令在**目标项目根目录**运行。`../csv-review` 必须是尚不存在的目录，且不能与项目目录互相嵌套。示例假设项目已有 `tests` 目录和可运行的 Python unittest 测试。

```sh
moju plan "修复 CSV 导出" --root . --job ../csv-review --item "A1:中文、逗号及换行字段可原样读回" --cmd "tests=python -m unittest discover -s tests"
moju state --job ../csv-review
```

预期状态为 **PLAN**。检查 `requirement.md`、`project.md`、`roadmap.md` 和 `job.json`，补齐反例和基线。默认每三个验收项分成一组，可在批准前调整里程碑、验证命令和允许路径。范围规则用于审计，并非文件写入隔离。批准后合同会冻结；修改目标应保留旧记录，另建任务。

使用 Claude 时也可以直接说：

> 用 MoJu 为这个项目制定 CSV 导出修复计划。先给我看范围和验证命令。获准后让 Codex 实现，你用含逗号、中文和换行的独立样本回读，不要用模型自报代替验收。

## 走完一次验收

**1. 委派一轮。** 确认允许当前服务处理项目内容、消耗额度和写入工作区。批准计划和实际派工是两步。

```sh
moju state --job ../csv-review --action approve
moju resume --root . --job ../csv-review
moju audit --job ../csv-review --turn 1
```

`resume` 一次只执行当前里程碑。也可改用 `moju run . ../csv-review A1`，编号必须恰好覆盖当前里程碑，不要两条都跑。读取 `turn-001/audit.txt` 和 `audit.json`，核对实际差异。审计是启发式检查，不扫描 Git 忽略项，大文件及二进制只记录指纹。报告和日志可能包含私有内容。

**2. 独立验证。** 先检查命令和 Codex 改过的代码。下列命令会直接在宿主机执行测试，只能在可信、隔离且已获准的环境使用。

```sh
moju verify --job ../csv-review --approve
```

检查 `verify-001/verify.json` 和日志。若所有测试通过，且你确认覆盖了 A1，才使用下例。请用实测证据替换示例文字；重验目录会带新序号。

```sh
moju decide --job ../csv-review --item "A1=PASS:verify-001/verify.json#tests 退出码 0，独立样本逐字段一致"
moju state --job ../csv-review --action done
moju final --job ../csv-review
```

**3. 按结果分支。** 每项都要有裁决。查看 `moju state --job ../csv-review` 的 `phase` 和 `next_action`，不要跳过验证。

| 当前结果 | 接下来怎么做 |
| --- | --- |
| 已通过，还有下一里程碑 | `state --action advance`，再派下一轮。最后一组通过且有完整回归记录才可 `done`。 |
| 失败 | 以 `A1=FAIL:实际与预期、复现步骤、证据位置` 裁决，再 `state --action rework`，更新 `brief.txt` 后重新委派。 |
| 缺少证据 | 用 `A1=UNVERIFIED:原因`，再 `state --action verify_more`。高风险告警确已排除时才给 `decide` 加 `--resolve` 说明。 |
| 暂停或中断 | 先核对 `state.json`、`ledger.txt` 与最近记录。`PAUSED` 用 `state --action resume` 恢复阶段；`AUDIT` 继续复核，`DECIDE` 继续裁决后的动作，只有 `DISPATCH` 才派工。 |

表中简写命令均需加 `moju` 和 `--job ../csv-review`。`final` 也可在未完成时生成阶段报告；只有 `DONE` 表示完成。`moju dashboard ../csv-review -o review.html` 导出离线快照，输出文件不能已存在。

## 自动模式与预算

无 Claude 监督时可用 `moju loop --job ../csv-review --approve` **替代手动派工**。先批准计划，确保所有验收项映射到已审查的独立命令。它会运行模型和宿主机测试。高风险告警、依赖改动、用量缺失或验证不确定时可能暂停。不要与手动派工并行。`plan --auto` 只跳过计划确认，不会启动循环。

默认最多 16 轮、每轮 1800 秒、每个里程碑 6 轮。连续两轮同项失败触发策略调整，最多调整两次。20 万 Token 是按已报告用量检查的轮间阈值，不是费用上限。`stop --job` 请求轮间暂停，不会强杀进程。遇到 `running.lock` 先排查残留进程和工作区，勿直接删锁重跑。

## Python 与兼容性

```python
from moju import MoJu
agent = MoJu('.', '../csv-review')  # 打开 plan 已创建的任务
print(agent.status()['workflow']['phase'])
```

[example.py](example.py) 默认只读状态。`agent.resume()` 会提交一轮，只有 `DISPATCH` 才能调用。v2 规划与裁决请使用 CLI。**`init`、`start`、`create_project()` 仍创建 1.x 任务**；旧任务按原流程继续，不要直接给旧合同添加 `version: 2`。

- `status` / `review`：汇总历史和最近报告。`run` 返回 0 仅为自报通过；1/2 环境或参数问题，4 超时，5 证据不足，6 文本待复核；独立验证非通过时可能返回 7。
- `batch --help`：基于已提交 HEAD 创建并行工作树，不自动合并。`bridge --help`：单次人工确认的跨环境交接，不同步 v2 状态。
- `agents --help`：经同意后插入或移除 AGENTS.md 约束。`look --help`：截图对比，需要可选依赖 Pillow。

[44 项本地测试记录](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/tests.txt) 包含模拟 CLI，不代表所有服务商、原生 Windows 和插件加载都经过实测。[提交脱敏反馈](https://github.com/miaoluoxue/MoJu/issues)。

MoJu 源码公开，非商业用途按[许可证](LICENSE)免费使用，商业用途须事先取得书面授权。工作流受 [Whetstone](https://github.com/shoal-rat/whetstone) 启发，见[第三方声明](THIRD_PARTY_NOTICES)。
