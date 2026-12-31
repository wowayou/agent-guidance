# 同环境快照与比较规范

## 选基线

- 只接受可确认同机、同实例、同用户的资料。用非敏感代号标记环境，如家中 Windows 用 D01-U01，公司用 D02-U01，Ubuntu 虚拟机用 D03-U01。首次分配后在报告中注明用途，后续沿用。代号本身不能证明身份。禁止采集机器码、主机名、SID 或账户哈希作标识。
- time 是带时区的本次检查结束时刻。选择早于本次且最近的报告，依据报告时间而非文件修改时间。上次采集不完整也要写明。如果有更早且同范围的完整记录，可再单独比较，并标出其日期，禁止把多次结果混拼成单次记录。上版无快照时只对照明确写出的事实，不猜测未写项。
- 每个环境各交付一个快照。多个安装副本或两个内核无法区分时，不混合记录，快照仅收本次目标实例，相应组标 partial。切换安装副本、改用不同插件源或不同采集口径须单列说明。

## 数据格式

报告末行标题为 AUDIT-SNAPSHOT-V1，后接 JSON 对象。以下为结构示意，严禁把示例当作实际结果。clients 仅收在范围内的客户端，gui 指 GUI.for.SingBox，fl 指 FlClash。每个客户端必须有八组，采用 [状态, 字段字典]。缺失字段不是关闭。所有字段只用白名单代码，不包含任意文本。

```json
{
  "v":1,"scope":"D01-U01","os":"windows","level":"standard",
  "time":"2026-01-01T10:00:00+08:00","samples":1,
  "clients":{"gui":{
    "build":["partial",{"app.version":"1.2.3","app.signature":"unverified"}],
    "rights":["partial",{"app.elevated":"off"}],
    "extensions":["ok",{"plugin.P01.present":"present","plugin.P01.enabled":"on"}],
    "config":["partial",{"allowLan":"off","apiAuth":"on"}],
    "trust":["denied",{}],
    "ports":["ok",{"core.tcp4.20122.loop":"present"}],
    "network":["partial",{"core.tcp.unknown.443":"present"}],
    "events":["unknown",{}]
  }}
}
```

- os 仅为 windows、ubuntu、ubuntu-vm、wsl。level 是审计会话权限 standard、elevated 或 unknown，和目标进程权限分开。samples 是共同有效观察次数，没有采样填 0。不同客户端样本数写入报告，覆盖差异标 partial。
- ok 表示这组在已界定的相同范围完整检查，partial 为只覆盖一部分。denied、offline、unknown、na 分别为权限不足、客户端未运行、无法核实、不适用，数据必须为空。客户端未运行仍可检查静态项。只有明确完成清点才能用 ok 空表表明未发现条目。
- build 用 app/core/helper 加 .version、.sha256、.signature 或 .source。版本填纯数字点分版号，可带 v 和常见 dev、rc、beta、alpha、pre 后缀，超出格式写 unknown。摘要仅允许已确认属于公开软件或公开插件文件的完整小写 SHA256。不得对配置、凭据、私有脚本、低熵秘密做指纹。
- rights 用同一组件前缀加 .elevated、.adminStart、.service、.account、.caps、.setuid、.writable、.autostart、.policy、.acl。caps 使用 none、network、networkPlus 或 other。具体权限差异必须在人类报告中另列。
- extensions 维护插件代号对照表。用可公开的插件标识与来源、受信清单和证据对齐上次代号，禁止用列表序号或版本号重新分配。私有插件只用 P01 等代号，无法确认对应关系时标 partial，写待确认。plugin.P01、script.S01、module.M01、rule.R01 等前缀后必须带 .present 字段，值为 present。其他后缀为 .version、.enabled、.source、.sha256、.autoUpdate、.file、.exec、.network、.remote、.rewrite、.credentials、.startup、.schedule。能力字段代表静态引用，不等同执行。版本按 build 的格式记录。版本变化、文件来源和证据另写在表内，摘要未取时不可判定代码相同。
- config 用 coreEngine 记录实际内核种类（singBox、clashMeta、concord、other 或 unknown）。另可用 rolling、preview、autoUpdate、mirror、allowLan、apiAuth、proxyAuth、skipSubTLS、skipNodeTLS、plainHTTP、tokenStored、secrets、backup、autoBackup、webdav、statistics、proxyOnly、debug、retentionDays、shared、configWritable、mitm、capture、skipServerTLS、ruleCount、caGenerated、systemProxy、pac、tun、dnsOverride、proxyResidual、allowInbound、multiClient。retentionDays、ruleCount 用整数。多入口认证不一用 mixed，具体端口差别见明细。
- trust 仅记录与目标关联的证书。键为 user、machine 或 app 加点号和公开证书 SHA256 末 12 位大写十六进制，值为 present。app 表示应用目录的公开证书，不能据此推断系统已信任。无法安全匹配用 partial。
- ports 键如 core.tcp4.20122.loop，依次为组件、tcp4/tcp6/udp4/udp6、本地端口、loop/any/vm/lan/other/specific。network 键如 core.tcp.ipcheck.443，为组件、tcp/udp、node/business/subscription/update/rules/probe/ipcheck/unknown/peer、远端端口。值均为 present。只比较类别，不跨轮关联远端代号；临时 UDP 绑定和业务端口变化只列观察项。网络归因不确定一律 unknown。
- events 以 crash、helperRestart、portConflict、tunDenied、dnsRestore、tls、hy2、wake、proxyResidual 为键，填同一时间窗内的非负整数或 unknown。注明实际日志区间，时间窗有重叠时不要累加。
- 普通枚举限 on/off、present/absent、unknown/na、valid/unsigned/invalid/unverified、trusted/untrusted、official/thirdParty/local/mixed、user/admin/system/root/other、plain/reversible/protected/encrypted、network/networkPlus/none、restricted/broad、automatic/manual/disabled/stable/dev/custom。无法表达的事实用 unknown 并在脱敏正文详述。

## 多份历史自动选取

同一环境下有多份已授权报告时，用下方比较脚本的历史模式。标准输入为对象，history 存放合规的历史快照数组，current 为本次单个快照，形如 `{"history":[旧快照1,旧快照2],"current":本次快照}`。先确认设备代号和账号一致，并剔除明确无关的报告。不要传入任何报告原文。脚本按 gui 和 fl 分别选取相同 scope、os、早于本次的最新一份，返回各自 baseline。两客户端的基线日期可以不同。no-match 表示没有可匹配历史，ambiguous 表示同一最新时刻有多份记录，需要核对身份与内容，不得任取一份。用户明确指定两份报告时使用下方双快照模式。

## 验证和对照

1. 用可信 JSON 解析器将已筛选的两个快照组成数组 [上次, 本次]，首次为 [null, 本次]。以 UTF-8 在内存中通过标准输入传给 `python3 -I -B scripts/compare.py`，Windows 可替换为 `python -I -B`。不把报告、原始配置或任意旧文本插入可执行命令。只传严格脱敏 JSON，禁止 eval。脚本只读标准输入，不读取文件，不连接网络。没有安全的标准输入通道或 Python 时，按下面相同规则人工比对并披露。
2. mode 为 first 时只建档；scope-mismatch 时分开报告。invalid 表示格式、重复键、时间顺序等异常，检查本次序列化，禁止静默更改旧证据。只可对照可确认的文字事实。review 的 changes 每项依次是类型、字段、前值和现值。gaps 单列本轮覆盖不足的组，不计入变化总数。空变化只表示结构化记录中没有可见差异。
3. added/missing 是完整清点中新增或未再发现的插件或证书。new-detail 为新扩展的属性，合并到对应扩展的同一行，不能重复计算为新增插件。changed 为已观测的值变化。coverage 指权限、覆盖或采样差异；uncertain 指单侧缺字段、可见性不足或身份不确定。observed-now/not-observed/observation 指时窗观察，不能据此断言开放、关闭或永久修复。补看新扩展的完整字段。partial 情况只比较两侧都有直接证据的值，不推断删除。
4. 比较必须再读两次脱敏正文。检查权限细节、插件版本和来源、证书归属、路由、防火墙范围、开关与运行状态及旧风险编号。忽略 PID、临时连接代号和绝对路径的自然波动。将更新与同期变化并列，因果关系须有独立证据。
5. 对旧问题分别列“持续存在、已验证整改、本次未复现、仍待确认”。只有同范围的直接证据证明原风险条件已经消失，并通过原验收条件时才给已验证整改。软件升级、进程退出、端口暂未看到、权限减少、日志轮转都不足以证明修复。发现新权限或联网类别也不自动判为恶意。
