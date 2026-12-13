"""Bounded chat requests. Never retry, redirect or change providers."""
from dataclasses import dataclass
import http.client
import json
import os

from . import safety

SEARCH = "离线查书"
LOCAL = "本机 · llama.cpp"
CLOUD = "云端 · DeepSeek"
SYSTEM = ("You are an educational assistant. Reply in the user's language. "
          "State uncertainty. Do not invent citations or claim to have accessed local files. "
          "Do not provide high-risk operational instructions.")


@dataclass(frozen=True)
class Request:
    provider: str
    model: str
    port: int
    messages: tuple

    @property
    def destination(self):
        if self.provider == LOCAL:
            return f"http://127.0.0.1:{self.port}/v1/chat/completions"
        return "https://api.deepseek.com/chat/completions"

    def preview(self):
        return "\n\n".join(f"{role}\n{text}" for role, text in self.messages)


def cloud_enabled():
    return os.getenv("CIVENTHRA_ENABLE_DEEPSEEK") == "1"


def prepare(provider, model, port, question, history=()):
    if provider not in (LOCAL, CLOUD) or (provider == CLOUD and not cloud_enabled()):
        raise ValueError("服务未启用")
    if not model or not model.isascii() or not model.isprintable() or len(model) > 128 or " " in model:
        raise ValueError("请填写有效模型 ID")
    if provider == LOCAL and (not str(port).isascii() or not str(port).isdigit()
                              or len(str(port)) > 5 or not 1 <= int(port) <= 65535):
        raise ValueError("本机端口范围 1–65535")
    if not question.strip() or len(question) > 1000 or "\x00" in question:
        raise ValueError("请输入 1–1000 字的问题")
    messages = [("system", SYSTEM)]
    if provider == LOCAL:
        for prompt, reply in history[-3:]:
            messages.extend([("user", prompt), ("assistant", reply)])
    messages.append(("user", question))
    if sum(len(text) for _, text in messages) > 12000:
        raise ValueError("上下文过长，请取消携带上文或新建会话")
    for _, text in messages[1:]:
        decision = safety.assess(text, [])
        if not decision["allowed"]:
            raise ValueError(decision["notice"])
    return Request(provider, model, int(port) if provider == LOCAL else 443, tuple(messages))


def generate(request):
    headers = {"Content-Type": "application/json"}
    if request.provider == LOCAL:
        conn = http.client.HTTPConnection("127.0.0.1", request.port, timeout=90)
        path = "/v1/chat/completions"
    elif request.provider == CLOUD and cloud_enabled() and len(request.messages) == 2:
        key = os.getenv("DEEPSEEK_API_KEY", "")
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("请检查 DEEPSEEK_API_KEY，不要在对话中输入密钥")
        headers["Authorization"] = "Bearer " + key
        conn = http.client.HTTPSConnection("api.deepseek.com", timeout=90)
        path = "/chat/completions"
    else:
        raise ValueError("服务未启用或请求超出授权范围")
    payload = dict(model=request.model, stream=False, max_tokens=1024,
                   messages=[dict(role=role, content=text) for role, text in request.messages])
    try:
        conn.request("POST", path, json.dumps(payload).encode(), headers)
        with conn.getresponse() as response:
            if response.status != 200:
                hint = {401: "检查密钥", 403: "访问受限", 429: "稍后重试",
                        400: "检查模型名或上下文长度", 413: "缩短上下文"}
                raise ValueError(f"HTTP {response.status} · " + hint.get(response.status, "检查服务配置"))
            data = response.read(131073)
            if len(data) > 131072:
                raise ValueError("回复超出大小限制")
        choice = json.loads(data)["choices"][0]
        message = choice["message"]
        if (choice["finish_reason"] != "stop" or message.get("tool_calls")
                or message.get("function_call") or message.get("refusal")):
            raise ValueError("回复不完整或包含工具调用，未采用")
        text = message["content"]
        if not isinstance(text, str) or not text.strip() or "\x00" in text:
            raise ValueError("模型没有返回可显示的文字")
        decision = safety.assess(text, [])
        if not decision["allowed"]:
            raise ValueError(decision["notice"])
        return text
    except (OSError, http.client.HTTPException):
        raise ValueError("连接失败或超时。未自动重试或切换服务。") from None
    except (KeyError, IndexError, TypeError, AttributeError, UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("服务响应格式错误") from None
    finally:
        conn.close()
