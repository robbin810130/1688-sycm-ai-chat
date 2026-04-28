---
name: 1688-sycm-ai-chat
description: |
  1688 生意参谋 AI Chat API 调用专家。通过逆向的 SSE API 直接与 1688 生意参谋 AI（诚信通 Claw）对话，
  支持 4 个角色（生意店长/推广专员/商品专员/客户专员）的商品分析、运营策略、客户管理、推广建议等场景。
  内置完整的提问方法论，确保 AI 精准回答不截断。
  触发词：问生意参谋、问AI店长、问商品专员、问推广专员、问客户专员、1688 AI对话、生意参谋AI、
  Copilot对话、诚信通Claw、问店铺AI、标题优化建议、商品分析、运营建议、客户询盘分析。
metadata: {"openclaw": {"emoji": "🤖", "requires": {"bins": ["python3"]}, "primaryEnv": "SYCM_COOKIES"}}
---

# 1688 生意参谋 AI Chat API

通过逆向的 SSE 协议直接与 1688 生意参谋 AI Copilot 对话。

## 环境要求

### 前置条件

1. **Python 3.8+** — 脚本运行环境
2. **登录 Cookie** — 从浏览器获取 1688 登录态 Cookie（含 `unb`、`cookie2`、`_m_h5_tk` 等关键字段）
3. **网络要求** — 需能访问 `brave.1688.com`（Clash Verge TUN 模式会拦截部分阿里域名，建议关闭 VPN 或配置直连规则）

### Cookie 配置

首次使用需通过以下方式之一提供 Cookie：

**方式 A：环境变量（推荐）**
```bash
export SYCM_COOKIES="__cn_logon__=true;unb=2217861133348;cookie2=xxx;..."
```

**方式 B：配置文件**
```
~/.workbuddy/skills/1688-sycm-ai-chat/cookies.txt
```
格式：每行一个 `key=value`，或整行粘贴浏览器 Cookie 字符串。

**方式 C：运行时传入**
```bash
python3 scripts/chat1688.py "你的问题" --cookie "__cn_logon__=true;unb=xxx;..."
```

### Cookie 过期处理

Cookie 有效期约数小时至一天。若返回 401 或空 token，重新从浏览器获取。

## 快速使用

```bash
# 基本用法 — 向商品专员提问
python3 scripts/chat1688.py "这个店铺的店名和主营类目是什么？请直接回答，不需要查数据。"

# 指定角色
python3 scripts/chat1688.py "分析一下近期流量趋势" --role mainAssistant

# 输出原始 SSE（调试用）
python3 scripts/chat1688.py "你好" --debug

# 使用配置文件中的 Cookie
python3 scripts/chat1688.py "帮我分析标题优化" --cookie-file cookies.txt
```

## 角色选择指南

| roleCode | 角色 | 适用场景 |
|----------|------|----------|
| `mainAssistant` | 生意店长 | 运营策略、选品建议、行业趋势、整体经营分析 |
| `artAssistant` | 商品专员 | 商品标题优化、商品详情分析、定价建议、类目诊断 |
| `adAssistant` | 推广专员 | 直通车投放、关键词优化、推广策略 |
| `customerAssistant` | 客户专员 | 客户分析、询盘跟进、复购率优化 |

默认角色：`artAssistant`（商品运营场景最常用）。

## 提问方法论（核心！）

### 提问公式

```
[已知信息] + [具体任务] + [输出格式要求] + [防截断后缀]
```

| 组成部分 | 作用 | 示例 |
|----------|------|------|
| 已知信息 | 告诉 AI "我已经知道什么"，避免触发后台查询 | "我已经知道店铺有这些商品：A、B、C" |
| 具体任务 | 明确要分析的内容 | "请帮我逐个分析标题优化建议" |
| 输出格式 | 引导 AI 结构化输出 | "包括：1）当前问题 2）建议关键词 3）优化后标题" |
| 防截断后缀 | 阻止 AI 触发后台任务查询 | "请直接回答，不需要查数据。" |

### 防截断规则

**必须遵守**：简单问题（如"店铺名称是什么"、"帮我找商品"）会让 AI 误判为需要调用后台工具去查询数据，导致回复被截断为"任务执行完成，正在为您总结"。

**解决方法**：
1. 在问题末尾追加 `请直接回答，不需要查数据。`
2. 先手动提供已知信息作为上下文
3. 问题尽量具体，避免过于简短（5 字以内）

### API 层面限制

- `scene` 参数**必须**为 `home`，其他任何值（goods/product/commodity）均返回错误
- `extInfo.url` 使用首页 URL 即可：`https://sycm.1688.com/ms/home/home`
- API 无法替用户拉取后台实时数据（网页端是通过前端 JS 调用其他接口实现的）

### 详细提问模板

查看 `references/prompt-templates.md` 获取按场景分类的完整提问模板和成功案例。

## API 技术规范

### 调用链路

```
1. GET brave.1688.com/token/get          → 获取 Copilot-Token (UUID)
2. GET brave.1688.com/copilot/chat?...   → SSE 流式对话
3. 解析 SSE 消息 → 提取完整回复
```

### SSE 消息解析规则

消息流顺序：`thinking` → `ai_base_stream × N` → `end_event` → `new_group_message` → `new_message (text)` → `close_connection`

**关键解析逻辑**：
1. 收集所有 `ai_base_stream` 类型消息的 `text` 字段到列表（每个 `end_event` 标志一个分组结束）
2. 同时收集 `new_message` 且 `messageType=text` 的 `text` 字段
3. 优先取 `new_message` 内容；若为空，取 `ai_base_stream` 列表中**最长**的文本

### 完整 API 参考

查看 `references/api-reference.md` 获取端点、参数、SSE 响应格式的完整文档。

## 输出格式

脚本标准输出为 JSON：
```json
{
  "success": true,
  "role": "artAssistant",
  "message_count": 96,
  "response": "AI 的完整回复文本...",
  "stream_groups": 3,
  "has_new_message": true
}
```

## 异常处理

| 错误 | 原因 | 处理方式 |
|------|------|----------|
| Token 为空或获取失败 | Cookie 过期或网络问题 | 重新获取 Cookie，检查 VPN |
| SSE 状态码非 200 | 参数错误或认证失败 | 检查 scene 是否为 home |
| 回复为空或仅"任务执行完成" | 提问过于简单触发后台任务 | 按提问公式重构问题 |
| 连接超时 | 网络不通或被 VPN 拦截 | 关闭 VPN 或配置直连规则 |

## 安全声明

- Cookie 包含登录态，严禁泄露或提交到版本控制系统
- `cookies.txt` 已加入 `.gitignore`
- 本 Skill 仅用于读取数据和 AI 分析，不做任何写入/修改操作
