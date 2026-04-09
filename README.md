# cc-sessions — Claude Code 会话管理工具

Claude Code 会将每次对话持久化为 `.jsonl` 文件，随着使用时间增长磁盘占用会不断累积。`cc-sessions` 提供会话查询、搜索与批量删除功能，帮助你管理这些历史记录。

## 安装

脚本位于 `/root/.claude/cc-session-manager.py`，已通过软链接注册为全局命令：

```bash
ln -sf /root/.claude/cc-session-manager.py /usr/local/bin/cc-sessions
```

无需额外依赖，仅使用 Python 3 标准库。

## 数据目录

会话文件存储在：

```
~/.claude/projects/
├── -mnt-openai-cpa/          # 对应工作目录 /mnt/openai-cpa
│   ├── <uuid>.jsonl          # 单个会话文件
│   ├── <uuid>/               # 子 agent 数据目录（与 .jsonl 同名）
│   │   ├── subagents/
│   │   └── tool-results/
│   └── ...
├── -mnt-TEST/
└── ...
```

目录名规则：工作路径的 `/` 替换为 `-`，如 `/mnt/my-proj` → `-mnt-my-proj`。

---

## 用法

### 交互模式（推荐）

```bash
cc-sessions
```

列出全部会话及内容摘要，输入编号后确认删除：

```
=== Claude Code 会话管理器 (交互模式) ===

共找到 74 个会话，总占用 31.4MB

   #  项目路径                       时间                大小  会话ID                                  内容摘要
-----------------------------------------------------------------------------------------------------------
   1  /mnt/test            2026-04-09 16:47   384KB  397cb67f-...  怎么删除 Resume Session 下面的某些会话
   2  /mnt/TEST                  2026-03-25 10:36   7.9MB  3e9e75fc-...  帮我分析一下这个项目的架构
   ...

输入要删除的会话编号（多个用逗号或空格分隔，范围用'-'如 1-5，输入 'q' 退出）:
> 2,4,7-10

将删除以下 6 个会话（共 9.2MB）:
  - [/mnt/EDR] 3e9e75fc-...  2026-03-25 10:36  7.9MB
  ...

确认删除? (y/N): y
```

---

### list — 查询会话

```bash
# 列出所有会话（按时间倒序）
cc-sessions list

# 显示每条会话的内容摘要
cc-sessions list --msg

# 按大小倒序排列
cc-sessions list --sort size

# 升序排列
cc-sessions list --sort size --asc

# 过滤某个项目路径（模糊匹配）
cc-sessions list --project /mnt/EDR

# 按内容关键词搜索（扫描每条会话的第一条用户消息）
cc-sessions list --keyword cloudflare
```

`--sort` 可选值：`mtime`（修改时间，默认）、`size`、`project`

**示例输出：**

```
   #  项目路径                  时间                大小  会话ID
-----------------------------------------------------------------------
   1  /mnt/test       2026-04-03 15:38    8.4MB  8e2b1075-...
   2  /mnt/TEST              2026-03-25 10:36    7.9MB  3e9e75fc-...
   ...

共 74 个会话，总计 31.4MB
```

---

### stats — 磁盘占用统计

```bash
cc-sessions stats
```

按项目汇总会话数量和磁盘占用：

```
项目路径                                         会话数        占用大小
--------------------------------------------------------------
/mnt/openai/cpa                               11      12.8MB
/mnt/EDR                                       6       8.7MB
/mnt/LearnClaudeCode                          29       4.0MB
...

合计: 74 个会话，31.4MB
```

---

### delete — 删除会话

所有删除操作都支持 `--dry-run` 预览，不会实际删除文件。

#### 按编号删除（结合 list 使用）

```bash
# 先查询
cc-sessions list --sort size

# 再按编号删除，支持逗号、空格、范围
cc-sessions delete --num "1,3,5-8"
```

#### 按会话 ID 删除

```bash
cc-sessions delete --id 8e2b1075-f968-4dc2-96bb-7d28d518f3b4
cc-sessions delete --id <uuid1> <uuid2> <uuid3>
```

#### 删除某项目的所有会话

```bash
# 预览
cc-sessions delete --project /mnt/EDR --all --dry-run

# 确认删除（跳过交互提示）
cc-sessions delete --project /mnt/EDR --all -y
```

#### 按关键词筛选后删除

```bash
# 预览匹配 "test" 的会话
cc-sessions delete --keyword test --dry-run

# 删除匹配内容
cc-sessions delete --keyword test --all
```

#### 参数说明

| 参数 | 说明 |
|------|------|
| `--num LIST` | 按列表编号，如 `1,3,5-8` |
| `--id UUID...` | 按一个或多个会话 ID |
| `--project PATH` | 过滤项目路径（模糊匹配） |
| `--keyword KW` | 按会话内容关键词筛选 |
| `--all` | 删除所有匹配会话 |
| `--dry-run` | 预览模式，不实际删除 |
| `-y / --yes` | 跳过确认提示，直接执行 |

> 删除时会同时清理与会话同名的子目录（含 subagents/tool-results 数据），完整释放磁盘空间。

---

## 常见场景

**查看哪个项目占用最多空间：**
```bash
cc-sessions stats
```

**找出体积最大的几条会话并删除：**
```bash
cc-sessions list --sort size
cc-sessions delete --num 1,2,3
```

**清理某个已归档项目的所有会话：**
```bash
cc-sessions delete --project /mnt/old-project --all -y
```

**搜索并预览某类会话：**
```bash
cc-sessions list --keyword "测试" --msg
```

**批量清理 30 天前的会话（结合 list 查看后手动选编号）：**
```bash
cc-sessions list --sort mtime --asc --msg
cc-sessions delete --num 1-20
```