# 1688 生意参谋 AI Chat API 参考文档

## 1. Token 获取

### 端点

```
GET https://brave.1688.com/token/get
```

### 请求头

| Header | 值 |
|--------|-----|
| `Cookie` | 1688 登录 Cookie |
| `User-Agent` | 标准 Chrome UA |
| `Referer` | `https://sycm.1688.com/` |

### 响应

```json
{
  "token": "11b387ce-0ab7-4df6-bfb6-f357aced975f"
}
```

Token 格式为 UUID，有效期约数小时。

---

## 2. Chat SSE 端点

### 完整 URL

```
GET https://brave.1688.com/copilot/chat?scene=home&input={encoded_input}&token={copilot_token}&sessionId={session_id}&assistant={role_code}&canChangeRole=true&extInfo={encoded_ext_info}
```

### Query 参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `scene` | string | 是 | **必须为 `home`**，其他值（goods/product/commodity）全部报错 |
| `input` | string (URL编码) | 是 | 用户输入的问题文本 |
| `token` | string (UUID) | 是 | Copilot-Token，从 `/token/get` 获取 |
| `sessionId` | string | 是 | 会话 ID，格式：`{token前两段}-{毫秒时间戳}` |
| `assistant` | string | 是 | 角色编码，见角色表 |
| `canChangeRole` | boolean | 否 | 是否允许 AI 切换角色，默认 `true` |
| `extInfo` | JSON (URL编码) | 否 | 扩展信息 |

### extInfo 结构

```json
{
  "checkPointId": "7dbc6990d014450abbff2560182805cf",
  "aiChannelType": "sycm_pc",
  "url": "https://sycm.1688.com/ms/home/home"
}
```

- `checkPointId`：固定值，生意参谋前端埋点 ID
- `aiChannelType`：固定 `sycm_pc`
- `url`：当前页面 URL，首页 URL 即可正常工作

### 请求头

| Header | 值 |
|--------|-----|
| `Cookie` | 同 Token 获取的 Cookie |
| `User-Agent` | 标准 Chrome UA |
| `Referer` | `https://sycm.1688.com/` |
| `Accept` | `text/event-stream` |
| `Accept-Encoding` | `identity` |
| `Cache-Control` | `no-cache` |
| `Connection` | `keep-alive` |

---

## 3. SSE 响应格式

### 消息结构

每条 SSE message 的 `data` 字段为 JSON：

```json
{
  "messageId": null,
  "traceId": "2107b05917773556818803945e1006",
  "senderType": null,
  "text": "文本内容",
  "items": null,
  "context": null,
  "event": "new_message",
  "messageType": "ai_base_stream",
  "copilotMessageId": null,
  "copilotReceiveMessageId": 728730086,
  "componentCode": null,
  "supportFeedback": null,
  "feedbackType": null,
  "feedbackOptions": null,
  "referenceOnly": true,
  "eventParams": null,
  "userInput": "你好",
  "intent": null,
  "env": null,
  "isNativeStream": true,
  "isSideScreen": null,
  "extInfo": { "traceId": "..." }
}
```

### 消息类型（messageType × event 组合）

| messageType | event | 说明 |
|-------------|-------|------|
| `thinking` | `new_message` | AI 思考中，text 为 "正在理解您的问题，思考规划中..." |
| `ai_base_stream` | `new_message` | 流式文本，逐 token 推送，`referenceOnly: true` |
| `ai_base_stream` | `end_event` | 分组结束标志，`copilotMessageId` 有值 |
| `text` | `new_group_message` | 新分组标记 |
| `text` | `new_message` | 最终格式化回复，`referenceOnly: false` |
| `text` | `close_connection` | 连接关闭信号 |
| `text` | `nextQuestion` | AI 追问/建议问题 |
| `text` | `thinkingFoldCard` | 思考过程折叠卡片 |

### 完整消息流

```
1. thinking (new_message)                    → "正在理解您的问题..."
2. ai_base_stream (new_message) × N          → 逐 token 流式输出
3. ai_base_stream (end_event)                → 分组1结束
4. [可能有多组 ai_base_stream 分组]
5. text (new_group_message)                  → 分组标记
6. text (new_message) × N                    → 最终格式化回复
7. text (nextQuestion)                       → 追问建议（可选）
8. text (close_connection)                   → 连接关闭
```

### 回复提取逻辑

```python
all_stream_texts = []  # 每个 end_event 保存一个分组
final_text = ""        # new_message (text) 的内容

# 优先级：new_message > 最长的 ai_base_stream 分组 > 最后的 streaming 文本
result = final_text if final_text else max(all_stream_texts, key=len, default=full_text)
```

**注意**：最终完整回复不一定在 `new_message` 中，经常在最后一个 `ai_base_stream` 分组里。两个地方都要收集。

---

## 4. 角色系统

| roleCode | roleName | 能力范围 |
|----------|----------|----------|
| `mainAssistant` | 生意店长 | 自称"诚信通Claw"，综合运营助手，擅长策略分析、选品建议 |
| `artAssistant` | 商品专员 | 商品运营，标题/详情优化、类目诊断、定价建议 |
| `adAssistant` | 推广专员 | 推广投放、关键词优化、流量分析 |
| `customerAssistant` | 客户专员 | 客户管理、询盘分析、复购率优化 |

---

## 5. 常见错误

| 现象 | HTTP 状态 | 原因 | 解决方案 |
|------|-----------|------|----------|
| "分析过程中出现了一点小问题" | 200 | `scene` 非 `home` | 改为 `scene=home` |
| Token 为空 | 200 | Cookie 过期 | 重新获取 Cookie |
| 连接拒绝/超时 | - | VPN 拦截 `brave.1688.com` | 关闭 VPN 或配置直连 |
| 回复仅"任务执行完成" | 200 | 提问过简触发后台任务 | 按提问公式重构 |
| Dior Token 服务错误 | - | `chameleon.alibaba-inc.com` 被拦截 | 不影响主链路，可忽略 |

---

## 6. 关键域名

| 域名 | 用途 | 必要性 |
|------|------|--------|
| `brave.1688.com` | Copilot 网关（Chat + Token） | **必须** |
| `sycm.1688.com` | 生意参谋主站（Referer） | **必须** |
| `chameleon.alibaba-inc.com` | Dior Token 服务 | 可选，不影响主链路 |
| `mmstat.com` / `hd.mmstat.com` | 埋点统计 | 可选 |
