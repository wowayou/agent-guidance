# audit-proxy-clients

在 Windows 和 Ubuntu 上只读复查 GUI.for.SingBox 与 FlClash。由本地 Agent 执行 [工作流程](SKILL.md) 和 [检查清单](references/checks.md)。Python 3.9+ 标准库脚本负责被动连接采样与脱敏快照对比。缺少工具时按清单降级，注明缺口。

## 使用

- Codex 输入 `$audit-proxy-clients 完整只读检查，建立本机基线`。
- Claude Code 输入 `/audit-proxy-clients 复查更新和新增插件，对比上次报告`。
- 仅对比时提供两份脱敏报告，明确指定不检查本机。参见[快照规范](references/snapshot.md)。
- 默认在对话内返回报告。若要保存，明确授权在已存在的私有目录新增带快照的 Markdown 报告。后续复查指定同一目录。不要把报告、日志、配置、密钥或实际设备资料放在仓库、技能目录或同步盘中。

## Windows 共享安装

唯一维护源为本仓库 main 下的 `skills/audit-proxy-clients`。开发工作区和运行副本分开。使用普通用户，先确认仓库来源与批准的完整提交号。以下命令分步执行，任何异常均停止，不要覆盖已有目录。

```powershell
$repo = Join-Path $env:LOCALAPPDATA 'AgentSkills\agent-guidance-runtime'
$target = Join-Path $repo 'skills\audit-proxy-clients'
$codex = Join-Path $HOME '.agents\skills\audit-proxy-clients'
$cc = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }
$claude = Join-Path $cc 'skills\audit-proxy-clients'
```

仅在新目录首次安装，预先设置 `$approved` 为已核对的完整提交号。检查每一步退出码。专用副本固定提交，不运行仓库中的 Hook。

```powershell
git clone --no-checkout https://github.com/wowayou/agent-guidance.git $repo
git -C $repo merge-base --is-ancestor $approved origin/main
git -C $repo ls-tree -r $approved -- skills/audit-proxy-clients
```

确认目录只有预期的常规文件，无子模块或外部链接。检查仓库属性与检出过滤器，确认安全再执行 `git -C $repo switch --detach $approved`。仅把技能子目录链接到两个工具。Ubuntu 使用对应的本地路径和 ln -s，遵循同一审核流程。

先检查两个入口及父目录，包含失效链接。已有正确链接可复用。旧实体目录先核对全部文件，仅在原有内容均一致、新增文件均已批准时备份到扫描目录外。发现本地改动或未知链接先停下。确保父目录存在、入口空闲后逐条创建。

```powershell
New-Item -ItemType SymbolicLink -Path $codex -Target $target -ErrorAction Stop
New-Item -ItemType SymbolicLink -Path $claude -Target $target -ErrorAction Stop
```

若系统不允许符号链接，可使用同机 NTFS Junction 并说明。不得提权。核对两个入口真实目标、每个文件摘要及两端发现结果。失败时只撤销本次新建的链接本身并恢复原目录，禁止递归删除。

## 仅检查更新

先核对 origin、分离头状态和工作区。含未跟踪或忽略文件的意外改动必须先处理。下列命令在运行副本中逐条执行，检查每步返回码。

```powershell
git remote get-url origin
git status --porcelain --untracked-files=all --ignored
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
$old = git rev-parse HEAD
$new = git rev-parse origin/main
git merge-base --is-ancestor $old $new
git --no-pager diff --no-ext-diff --no-textconv --stat $old $new
git --no-pager diff --no-ext-diff --no-textconv $old $new -- skills/audit-proxy-clients
git ls-tree -r $new -- skills/audit-proxy-clients
```

审查新旧完整 SHA、文件类型、指令、权限、依赖、网络、写入、脱敏及仓库级属性。非快进或来源异常立即停止。禁止执行候选代码。技能无变化可保持原版本。有变化先展示差异和风险，停下等待用户确认。

## 应用与回滚

仅在用户明确批准候选完整 SHA 后，确认无并发使用，重新 fetch 并验证 origin、HEAD、候选 SHA、两个链接和工作区。任何变化均重新审核。用 `git switch --detach $approved` 应用指定版本。核对 HEAD、文件摘要和双端真实目标，按快照规范用虚构数据离线测试 compare.py。验证失败时仅在干净且无并发改动的情况下切回记录的旧 SHA 并复验。禁止自动 pull、强制重置、删除历史或在更新时启动真实审计。
