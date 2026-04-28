#!/usr/bin/env python3
"""
1688 生意参谋 AI Chat - 标准化调用脚本

通过逆向的 SSE API 与 1688 生意参谋 AI Copilot 对话。
支持 4 个角色，内置智能 SSE 解析，输出标准化 JSON。

用法:
    python3 chat1688.py "问题" [--role ROLE] [--cookie COOKIE] [--cookie-file FILE] [--debug] [--timeout SECONDS]

环境变量:
    SYCM_COOKIES    — Cookie 字符串（优先级最高）

输出:
    JSON 格式：{"success": bool, "role": str, "message_count": int, "response": str, ...}
"""

import json
import time
import sys
import os
import urllib.request
import urllib.parse
import ssl
import http.client
import socket
import argparse


# ========== 配置 ==========
TOKEN_URL = "https://brave.1688.com/token/get"
CHAT_HOST = "brave.1688.com"
CHAT_PATH_PREFIX = "/copilot/chat"

ROLES = {
    "mainAssistant": "生意店长",
    "artAssistant": "商品专员",
    "adAssistant": "推广专员",
    "customerAssistant": "客户专员",
}

DEFAULT_ROLE = "artAssistant"
DEFAULT_TIMEOUT = 90
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
REFERER = "https://sycm.1688.com/"

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_cookie(cookie_str=None, cookie_file=None):
    """从参数、环境变量、配置文件加载 Cookie"""
    if cookie_str:
        return cookie_str

    env_cookie = os.environ.get("SYCM_COOKIES", "")
    if env_cookie:
        return env_cookie

    if cookie_file:
        cookie_file = os.path.expanduser(cookie_file)
        if os.path.exists(cookie_file):
            with open(cookie_file, "r") as f:
                content = f.read().strip()
            # 如果是 key=value 格式（多行），拼成 cookie 字符串
            if "\n" in content and "=" in content:
                return "; ".join(line.strip() for line in content if line.strip())
            return content

    # 尝试默认配置文件
    default_path = os.path.join(SKILL_DIR, "cookies.txt")
    if os.path.exists(default_path):
        with open(default_path, "r") as f:
            return f.read().strip()

    return ""


def get_token(cookie_str):
    """获取 Copilot-Token"""
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    req = urllib.request.Request(TOKEN_URL)
    req.add_header("Cookie", cookie_str)
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Referer", REFERER)

    resp = urllib.request.urlopen(req, context=ssl_ctx, timeout=15)
    body = resp.read().decode("utf-8")
    data = json.loads(body)
    return data.get("token", "")


def chat_sse(cookie_str, input_text, role=DEFAULT_ROLE, timeout=DEFAULT_TIMEOUT, debug=False):
    """发起 SSE 对话并返回解析结果"""
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    # Step 1: 获取 Token
    try:
        token = get_token(cookie_str)
    except Exception as e:
        return {"success": False, "error": f"Token 获取失败: {e}", "response": ""}

    if not token:
        return {"success": False, "error": "Token 为空，Cookie 可能已过期", "response": ""}

    # Step 2: 构造 SSE 请求
    ext_info = json.dumps({
        "checkPointId": "7dbc6990d014450abbff2560182805cf",
        "aiChannelType": "sycm_pc",
        "url": "https://sycm.1688.com/ms/home/home",
    }, ensure_ascii=False)

    ts = int(time.time() * 1000)
    token_prefix = "-".join(token.split("-")[:2])
    session_id = f"{token_prefix}-{ts}"

    params = {
        "scene": "home",
        "input": input_text,
        "token": token,
        "sessionId": session_id,
        "assistant": role,
        "canChangeRole": "true",
        "extInfo": ext_info,
    }

    query_string = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    path = f"{CHAT_PATH_PREFIX}?{query_string}"

    headers = {
        "Cookie": cookie_str,
        "User-Agent": USER_AGENT,
        "Referer": REFERER,
        "Accept": "text/event-stream",
        "Accept-Encoding": "identity",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
    }

    # Step 3: 读取 SSE 流
    try:
        conn = http.client.HTTPSConnection(CHAT_HOST, context=ssl_ctx, timeout=timeout)
        conn.request("GET", path, headers=headers)
        resp = conn.getresponse()
    except Exception as e:
        return {"success": False, "error": f"连接失败: {e}", "response": ""}

    if resp.status != 200:
        body = resp.read().decode("utf-8", errors="replace")
        conn.close()
        return {"success": False, "error": f"SSE HTTP {resp.status}: {body[:500]}", "response": ""}

    # Step 4: 解析 SSE 消息
    full_text = ""
    final_text = ""
    all_stream_texts = []
    all_new_messages = []
    debug_messages = []
    closed = False
    msg_count = 0

    while not closed:
        try:
            line = resp.readline()
            if not line:
                break
            line_str = line.decode("utf-8", errors="replace").strip()

            if not line_str.startswith("data:"):
                continue

            data_str = line_str[5:].strip()
            if not data_str:
                continue

            msg_count += 1

            try:
                msg = json.loads(data_str)
                msg_type = msg.get("messageType", "")
                event = msg.get("event", "")
                text = msg.get("text", "")

                if debug:
                    debug_messages.append({
                        "type": msg_type,
                        "event": event,
                        "text_len": len(text),
                        "text_preview": text[:100] if text else "",
                    })

                if msg_type == "thinking":
                    pass  # 忽略思考阶段

                elif msg_type == "ai_base_stream":
                    full_text = text

                elif event == "end_event":
                    # 分组结束，保存当前 streaming 文本
                    if full_text:
                        all_stream_texts.append(full_text)
                    full_text = ""

                elif msg_type == "text" and event == "new_message":
                    final_text = text
                    all_new_messages.append(text)

                elif msg_type == "text" and event == "close_connection":
                    # 连接关闭前保存最后的 streaming 文本
                    if full_text:
                        all_stream_texts.append(full_text)
                    closed = True
                    break

            except json.JSONDecodeError:
                pass

        except socket.timeout:
            continue
        except Exception:
            break

    conn.close()

    # Step 5: 提取最佳回复
    result = ""
    if final_text:
        result = final_text
    elif all_stream_texts:
        result = max(all_stream_texts, key=len)
    elif full_text:
        result = full_text

    return {
        "success": True,
        "role": role,
        "role_name": ROLES.get(role, role),
        "message_count": msg_count,
        "stream_groups": len(all_stream_texts),
        "has_new_message": bool(final_text),
        "response": result,
        "debug": debug_messages if debug else None,
    }


def main():
    parser = argparse.ArgumentParser(
        description="1688 生意参谋 AI Chat API 调用工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
角色选项:
  mainAssistant      生意店长（运营策略、选品建议）
  artAssistant       商品专员（标题优化、商品分析）[默认]
  adAssistant        推广专员（投放、关键词优化）
  customerAssistant  客户专员（客户分析、询盘跟进）

提问技巧:
  问题末尾加"请直接回答，不需要查数据。"可避免回复截断
  先提供已知信息作为上下文，AI 回答更精准

示例:
  %(prog)s "这个店铺的店名和主营类目是什么？请直接回答，不需要查数据。"
  %(prog)s "帮我分析标题优化" --role artAssistant
  %(prog)s "分析近期流量趋势" --role mainAssistant --debug
        """,
    )
    parser.add_argument("question", help="要问 AI 的问题")
    parser.add_argument("--role", "-r", default=DEFAULT_ROLE,
                        choices=list(ROLES.keys()),
                        help=f"AI 角色 (默认: {DEFAULT_ROLE})")
    parser.add_argument("--cookie", "-c", default=None,
                        help="Cookie 字符串")
    parser.add_argument("--cookie-file", "-f", default=None,
                        help="Cookie 配置文件路径")
    parser.add_argument("--debug", "-d", action="store_true",
                        help="输出调试信息（SSE 消息列表）")
    parser.add_argument("--timeout", "-t", type=int, default=DEFAULT_TIMEOUT,
                        help=f"SSE 超时秒数 (默认: {DEFAULT_TIMEOUT})")

    args = parser.parse_args()

    # 加载 Cookie
    cookie = load_cookie(args.cookie, args.cookie_file)
    if not cookie:
        print(json.dumps({
            "success": False,
            "error": "未提供 Cookie。请通过 --cookie、--cookie-file 或环境变量 SYCM_COOKIES 提供。",
            "response": "",
        }, ensure_ascii=False))
        sys.exit(1)

    # 发起对话
    result = chat_sse(
        cookie_str=cookie,
        input_text=args.question,
        role=args.role,
        timeout=args.timeout,
        debug=args.debug,
    )

    # 输出 JSON
    print(json.dumps(result, ensure_ascii=False, indent=2))

    # 非成功时以非零退出码退出
    if not result["success"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
