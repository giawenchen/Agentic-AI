# arena-rule-cloner

Arena 规则**模板复刻**：**全自动 API** 创建 1 个 Rule Group + 3 条 Rule。3 条结构相同，从参考模板克隆（无需再录 3 次屏）。

---

## 推荐用法 v2（多模板 + 可选字段批量）

适合：同一 Canvas 多个相似 Group，只改 policy / 名称等，其余原样复制。

```bash
./run_template.sh
```

菜单：**新建模板**（从页面选一个参考 Group 或粘贴 JSON）→ **使用模板**（勾选要改的变量 → 多行批量 → 自动 API 创建）。

详见 [docs/TEMPLATE_V2.md](docs/TEMPLATE_V2.md)。

---

## 用法 v1（固定 Shallow 模版，Playwright 自动填表）

### 用 arena_env 运行（推荐，你本机已有这个环境）

```bash
cd /Users/bytedance/Projects/arena-rule-cloner
./run_autofill.sh
```

或先激活再跑：

```bash
source ~/arena_env/bin/activate   # 提示符会变成 (arena_env)
cd /Users/bytedance/Projects/arena-rule-cloner
export PYTHONPATH=src
python arena_autofill.py
```

`arena_env` 里需要已有 `playwright`（你这边已安装）。若浏览器未装过，在 **arena_env 激活后** 执行一次：

```bash
playwright install chromium
```

### 不用 arena_env 时

```bash
pip3 install -r requirements.txt
playwright install chromium
PYTHONPATH=src python3 arena_autofill.py
```

### 你会看到什么（全自动 3 条 Rule）

1. 选模板 `shallow`（默认 = **case 1**：1 Group + 3 Rules）
2. 选模式：**1 单套** / **2 批量**（多行 policy code）
3. 可先输入 **1** 或 **2** 加载 case 预设，再改字段（回车=默认）
4. 浏览器打开并登录后，脚本用 **API**（带 Cookie）自动：
   - `saveRuleGroup` 创建分组
   - 从 `templates/shallow_engagement_852ea79f.json` **克隆**完整 3 条 Rule（含全部 Conditions/Actions 分支）
   - `saveRule` × 3；每步后 **query** 校验服务端条数，避免只剩 1 条

录屏里只有 1 次 `saveRule` 是正常的（当时只建了一条）；复刻时程序会替你连调 3 次，**不需要你再录**。

**批量示例**（模式 2，最后一行空行结束）：

```
852ea79f
f760c891
```

### case 1 / case 2 预设

| 输入 | 含义 |
|------|------|
| 预设 `1` | policy `852ea79f`，Minimal or Aimless Movement |
| 预设 `2` | policy `f760c891`，Physical Absence |

### 新增模板

编辑 `src/arena_rule_cloner/autofill_templates.py` 里的 `get_all_templates()`，照 `shallow` 增加一个 key 即可。

---

## 备用：离线 JSON 生成（不发请求）

如果你只想生成 `saveRule` / `saveRuleGroup` 的 JSON 文件、不用浏览器：

```bash
./run.sh   # 终端菜单向导
```

---

## （旧）菜单向导用法

### 第一次：准备两条 cURL 文件

在 Chrome DevTools → Network 里分别找到：

1. `saveRuleGroup`（新建分组时）
2. `saveRule`（保存整条 rule 时）

右键 → **Copy → Copy as cURL**，粘贴到两个文本文件，例如：

- `~/Downloads/my_saveRuleGroup.curl`
- `~/Downloads/my_saveRule.curl`

### 启动交互向导

```bash
cd /Users/bytedance/Projects/arena-rule-cloner
./run.sh
```

（等价于 `PYTHONPATH=src python3 -m arena_rule_cloner.cli`）

### 主菜单

```
1. 开始生成      ← 选模板 → 改字段 → 输出 JSON
2. 管理模板      ← 新建 / 查看字段清单
3. 退出
```

### 新建模板（第一次必做）

1. 选 **2. 管理模板**
2. 选 **1. 新建模板**
3. 按提示输入：
   - **模板名称**（例如 `shallow_engagement`）
   - **saveRuleGroup** 文件路径（没有可留空）
   - **saveRule** 文件路径（必填）
4. 保存后工具会告诉你扫描到多少个可填字段、主策略码是什么

### 开始生成（你最常用的流程）

1. 选 **1. 开始生成**
2. **选一个模板**（上下序号即可）
3. 选生成方式：

#### 方式 A：快速模式（推荐 — 批量换 policyCode）

适合：同一套 rule 结构，只换 `852ea79f` / `f760c891` 这类策略码。

1. 选 **1. 快速模式**
2. 确认「要被替换的旧策略码」（一般自动识别 `detected_policy_codes`）
3. **每行输入一个新策略码**，空行结束，例如：
   ```
   852ea79f
   f760c891
   ```
4. 输入 Rule Group / Rule 名称前缀
5. 到 `out/batch_时间戳/策略码/` 里拿生成的 JSON

#### 方式 B：高级模式（自选任意字段）

适合：不仅要换策略码，还要改阈值、运算符、邮箱等。

1. 选 **2. 高级模式**
2. 看完整字段列表，输入序号（如 `1,5,8` 或 `all`）
3. 输入要生成几套
4. 每一套按提示逐个填「新值」（会显示当前值，可直接回车保留）

### 生成结果在哪

```
out/
  batch_20260527_143000/
    852ea79f/
      saveRuleGroup.body.json
      saveRule.body.json
      说明.txt
    f760c891/
      ...
```

把 JSON 复制到 DevTools 的 **Payload** 里对比测试即可（或以后加「自动发请求」）。

### 测试时注意

1. **先**在页面上 `saveRuleGroup` 创建分组，记下返回的 **RuleGroupID**
2. 打开对应目录里的 `saveRule.body.json`，把 `RuleGroupID` 改成刚创建的值
3. 再在 DevTools 里用 `saveRule` 的 payload 试提交

---

## 字段是怎么识别的

工具会扫描模板 JSON 里**所有叶子字段**（字符串、数字、布尔），例如：

| 类型 | 例子 | 填法 |
|------|------|------|
| 策略码 | `detected_policy_codes` 的 Value | 快速模式自动全文替换 |
| 特征码 | `room_policy_detected_count_852ea79f` | 随策略码一起替换 |
| 名称 | `RuleGroupName`, `RuleName` | 快速模式加前缀；高级模式可单独改 |
| 阈值 | Condition 的 `Value: 1` | 高级模式 |
| 枚举 | `sentence_target=anchor` | 高级模式会提示可选值 |

---

## 旧版命令行（可选）

```bash
PYTHONPATH=src python3 -m arena_rule_cloner.cli templates list
PYTHONPATH=src python3 -m arena_rule_cloner.cli generate --template example ...
```

---

## 目录

- `templates/` — 模板
- `out/` — 生成结果
- `examples/` — 示例 cURL
