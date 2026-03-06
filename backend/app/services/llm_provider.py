from __future__ import annotations

import json
import re
import socket
from dataclasses import dataclass
from time import perf_counter
from typing import Any
from urllib import error, request

from app.core.config import settings


@dataclass(slots=True)
class LLMGradeResult:
    suggested_score: int
    dimension_scores: dict[str, int]
    overall_comment: str
    strengths: list[str]
    issues: list[str]
    suggestions: list[str]
    risk_flags: list[str]
    raw_response_excerpt: str
    model_name: str


@dataclass(slots=True)
class LLMConnectionConfig:
    provider: str
    api_key: str
    base_url: str
    api_path: str
    model_name: str
    timeout_seconds: float
    temperature: float
    extra_headers: dict[str, str]


TIMEOUT_RETRY_SECONDS = 120.0


class LLMConfigurationError(RuntimeError):
    pass


class LLMResponseError(RuntimeError):
    pass


class BaseLLMProvider:
    model_name = "base"

    def validate_config(self) -> None:
        return None

    def grade(self, payload: dict[str, Any]) -> LLMGradeResult:
        raise NotImplementedError

    def status(self) -> dict[str, Any]:
        return {
            "provider": settings.llm_provider,
            "model_name": self.model_name,
            "ready": True,
            "using_mock_fallback": False,
            "message": "模型服务可用。",
            "base_url": settings.llm_base_url,
        }


class MockLLMProvider(BaseLLMProvider):
    model_name = "mock-reviewer-v1"

    def grade(self, payload: dict[str, Any]) -> LLMGradeResult:
        rule_check = payload["rule_check"]
        full_score = payload["full_score"]
        score = rule_check["heuristic_score"]
        if rule_check["syntax_valid"]:
            overall_comment = "代码整体可读，基本体现了作业要求，但仍有一些可以提升的细节。"
        else:
            overall_comment = "代码存在语法问题，当前版本无法稳定运行，建议先修复基础错误后再优化实现。"

        strengths = [
            "能够提交完整的 Python 文件。",
            "若干函数命名与作业主题保持一致。",
        ]
        issues: list[str] = []
        if rule_check["syntax_error"]:
            issues.append(rule_check["syntax_error"])
        if rule_check["missing_reference_functions"]:
            issues.append("缺少参考答案中的关键函数：" + "、".join(rule_check["missing_reference_functions"]))
        if rule_check["pass_statement_count"]:
            issues.append("存在未完成实现，请补齐 `pass` 对应逻辑。")
        if not issues:
            issues.append("主要逻辑已具备，建议进一步增强边界处理与注释说明。")

        suggestions = [
            "对照作业要求逐项核对输入、输出和边界条件。",
            "补充函数注释，说明关键步骤与设计意图。",
        ]
        if rule_check["missing_reference_functions"]:
            suggestions.insert(0, "优先补齐缺失函数，保证作业结构与要求一致。")

        dimension_scores = {
            "正确性": max(0, min(full_score, round(score * 0.45))),
            "结构设计": max(0, min(full_score, round(score * 0.25))),
            "代码规范": max(0, min(full_score, round(score * 0.2))),
            "可读性": max(0, min(full_score, round(score * 0.1))),
        }
        return LLMGradeResult(
            suggested_score=score,
            dimension_scores=dimension_scores,
            overall_comment=overall_comment,
            strengths=strengths,
            issues=issues,
            suggestions=suggestions,
            risk_flags=rule_check["risk_flags"],
            raw_response_excerpt="mock provider 已根据静态规则生成建议。",
            model_name=self.model_name,
        )

    def status(self) -> dict[str, Any]:
        return {
            "provider": "mock",
            "model_name": self.model_name,
            "ready": True,
            "using_mock_fallback": True,
            "message": "当前使用本地 mock 批阅，不会调用真实第三方模型。",
            "base_url": "",
        }


class OpenAICompatibleProvider(BaseLLMProvider):
    def __init__(self) -> None:
        self.connection_config = _connection_config_from_settings()
        self.model_name = self.connection_config.model_name or "openai-compatible"

    def validate_config(self) -> None:
        _validate_openai_config(self.connection_config)

    def status(self) -> dict[str, Any]:
        try:
            self.validate_config()
            return {
                "provider": "openai-compatible",
                "model_name": self.connection_config.model_name,
                "ready": True,
                "using_mock_fallback": False,
                "message": "已配置真实第三方模型，可直接发起批阅。",
                "base_url": self.connection_config.base_url,
            }
        except LLMConfigurationError as exc:
            return {
                "provider": "openai-compatible",
                "model_name": self.connection_config.model_name,
                "ready": False,
                "using_mock_fallback": False,
                "message": str(exc),
                "base_url": self.connection_config.base_url,
            }

    def grade(self, payload: dict[str, Any]) -> LLMGradeResult:
        self.validate_config()
        prompt_payload = {
            "task": "请作为编程作业批改老师，对学生 Python 作业进行结构化评分。",
            "important_rules": [
                "只输出 JSON，不要输出 Markdown。",
                "suggested_score 必须是 0 到 full_score 之间的整数。",
                "dimension_scores 必须包含：正确性、结构设计、代码规范、可读性。",
                "issues 和 suggestions 请写成面向学生的中文说明。",
            ],
            "assignment": {
                "description": payload["description"],
                "requirements": payload["requirements"],
                "grading_rubric": payload["grading_rubric"],
                "full_score": payload["full_score"],
            },
            "reference_code": payload["reference_code"],
            "student_code": payload["student_code"],
            "rule_check": payload["rule_check"],
            "response_schema": {
                "suggested_score": "整数",
                "dimension_scores": {
                    "正确性": "整数",
                    "结构设计": "整数",
                    "代码规范": "整数",
                    "可读性": "整数",
                },
                "overall_comment": "字符串",
                "strengths": ["字符串"],
                "issues": ["字符串"],
                "suggestions": ["字符串"],
                "risk_flags": ["字符串"],
            },
        }
        request_body = {
            "model": self.connection_config.model_name,
            "messages": [
                {"role": "system", "content": "你是代码作业自动批改助手，请严格返回 JSON 对象。"},
                {"role": "user", "content": json.dumps(prompt_payload, ensure_ascii=False)},
            ],
            "temperature": self.connection_config.temperature,
            "response_format": {"type": "json_object"},
        }
        data = _send_chat_completion_request(self.connection_config, request_body)
        content = _extract_choice_content(data)
        parsed = _extract_json_payload(content)
        return _normalize_grade_result(
            parsed,
            payload["full_score"],
            self.connection_config.model_name or "openai-compatible",
            content,
        )


def _build_endpoint(base_url: str, api_path: str) -> str:
    clean_base = base_url.rstrip("/")
    clean_path = api_path if api_path.startswith("/") else f"/{api_path}"
    return f"{clean_base}{clean_path}"


def _connection_config_from_settings() -> LLMConnectionConfig:
    config = settings.get_llm_settings(include_secret=True)
    return LLMConnectionConfig(
        provider=config["provider"],
        api_key=config.get("api_key", ""),
        base_url=config["base_url"],
        api_path=config["api_path"],
        model_name=config["model_name"],
        timeout_seconds=config["timeout_seconds"],
        temperature=config["temperature"],
        extra_headers=config["extra_headers"],
    )


def _connection_config_from_payload(payload: dict[str, Any] | None) -> LLMConnectionConfig:
    if payload:
        config = settings.resolve_llm_settings(payload)
        return LLMConnectionConfig(
            provider=config["llm_provider"],
            api_key=config["llm_api_key"],
            base_url=config["llm_base_url"],
            api_path=config["llm_api_path"],
            model_name=config["llm_model"],
            timeout_seconds=config["llm_timeout_seconds"],
            temperature=config["llm_temperature"],
            extra_headers=config["llm_extra_headers"],
        )
    return _connection_config_from_settings()


def _validate_openai_config(config: LLMConnectionConfig) -> None:
    missing_fields = []
    if not config.api_key:
        missing_fields.append("LLM_API_KEY")
    if not config.base_url:
        missing_fields.append("LLM_BASE_URL")
    if not config.model_name:
        missing_fields.append("LLM_MODEL")
    if missing_fields:
        raise LLMConfigurationError("真实模型未配置完整，请补充：" + "、".join(missing_fields))


def _send_chat_completion_request(config: LLMConnectionConfig, request_body: dict[str, Any]) -> dict[str, Any]:
    endpoint = _build_endpoint(config.base_url, config.api_path)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config.api_key}",
        **config.extra_headers,
    }
    request_bytes = json.dumps(request_body).encode("utf-8")
    timeouts = [config.timeout_seconds]
    if config.timeout_seconds < TIMEOUT_RETRY_SECONDS:
        timeouts.append(TIMEOUT_RETRY_SECONDS)

    response_text = ""
    last_timeout: BaseException | None = None
    for timeout_seconds in timeouts:
        req = request.Request(
            url=endpoint,
            data=request_bytes,
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=timeout_seconds) as response:
                response_text = response.read().decode("utf-8")
            last_timeout = None
            break
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")[:300]
            raise LLMResponseError(f"第三方模型请求失败，状态码 {exc.code}：{body}") from exc
        except (socket.timeout, TimeoutError) as exc:
            last_timeout = exc
            continue
        except error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
                last_timeout = exc
                continue
            raise LLMResponseError(f"第三方模型网络异常：{exc.reason}") from exc

    if last_timeout is not None:
        raise LLMResponseError(
            f"第三方模型响应超时：已在 {', '.join(str(int(item)) for item in timeouts)} 秒超时设置下重试，仍未收到完整响应。"
        ) from last_timeout

    try:
        data = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise LLMResponseError("第三方模型返回的并非合法 JSON 响应") from exc
    if not isinstance(data, dict):
        raise LLMResponseError("第三方模型返回的数据结构不是对象")
    return data


def test_provider_connection(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    config = _connection_config_from_payload(payload)
    if config.provider == "mock":
        return {
            "success": True,
            "message": "当前为本地 mock 模式，无需请求第三方模型接口。",
            "provider": config.provider,
            "model_name": "mock-reviewer-v1",
            "base_url": "",
            "latency_ms": 0,
            "response_excerpt": "mock provider ready",
        }
    if config.provider != "openai-compatible":
        raise LLMConfigurationError(f"不支持的模型提供方：{config.provider}")

    _validate_openai_config(config)
    request_body = {
        "model": config.model_name,
        "messages": [
            {"role": "system", "content": "你是大模型接口连通性测试助手。"},
            {"role": "user", "content": "请只回复 ok"},
        ],
        "temperature": min(config.temperature, 0.3),
        "max_tokens": 16,
    }
    started = perf_counter()
    data = _send_chat_completion_request(config, request_body)
    latency_ms = round((perf_counter() - started) * 1000)
    content = _extract_choice_content(data)
    return {
        "success": True,
        "message": "模型接口请求成功，可以用于后续批阅。",
        "provider": config.provider,
        "model_name": config.model_name,
        "base_url": config.base_url,
        "latency_ms": latency_ms,
        "response_excerpt": content[:200],
    }


def _extract_choice_content(data: dict[str, Any]) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMResponseError("第三方模型响应缺少 choices 字段")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        raise LLMResponseError("第三方模型响应缺少 message 字段")
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if isinstance(item.get("text"), str):
                    texts.append(item["text"])
                elif item.get("type") == "text" and isinstance(item.get("value"), str):
                    texts.append(item["value"])
        if texts:
            return "\n".join(texts)
    raise LLMResponseError("第三方模型响应中找不到可解析的 content")


def _extract_json_payload(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise LLMResponseError("第三方模型未返回 JSON 对象")
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMResponseError("第三方模型返回的 JSON 无法解析") from exc
    if not isinstance(parsed, dict):
        raise LLMResponseError("第三方模型返回的数据结构不是对象")
    return parsed


def _normalize_dimension_scores(raw_scores: Any, full_score: int, total_score: int) -> dict[str, int]:
    expected_keys = ["正确性", "结构设计", "代码规范", "可读性"]
    if not isinstance(raw_scores, dict):
        raw_scores = {}
    normalized: dict[str, int] = {}
    for key in expected_keys:
        value = raw_scores.get(key, round(total_score / len(expected_keys)))
        try:
            numeric_value = int(value)
        except (TypeError, ValueError):
            numeric_value = round(total_score / len(expected_keys))
        normalized[key] = max(0, min(full_score, numeric_value))
    return normalized


def _normalize_list(value: Any, fallback: str) -> list[str]:
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
        if items:
            return items
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return [fallback]


def _normalize_grade_result(parsed: dict[str, Any], full_score: int, model_name: str, raw_content: str) -> LLMGradeResult:
    try:
        suggested_score = int(parsed.get("suggested_score", 0))
    except (TypeError, ValueError):
        suggested_score = 0
    suggested_score = max(0, min(full_score, suggested_score))
    dimension_scores = _normalize_dimension_scores(parsed.get("dimension_scores"), full_score, suggested_score)
    overall_comment = str(parsed.get("overall_comment") or "模型已完成批阅，但未返回完整总体评价。")
    strengths = _normalize_list(parsed.get("strengths"), "实现中有可取之处，建议继续完善细节。")
    issues = _normalize_list(parsed.get("issues"), "模型未返回明确问题，请结合规则检查结果复核。")
    suggestions = _normalize_list(parsed.get("suggestions"), "建议补充边界处理并对照参考答案逐项完善。")
    risk_flags = _normalize_list(parsed.get("risk_flags"), "无明显高风险标签")
    if risk_flags == ["无明显高风险标签"]:
        risk_flags = []
    return LLMGradeResult(
        suggested_score=suggested_score,
        dimension_scores=dimension_scores,
        overall_comment=overall_comment,
        strengths=strengths,
        issues=issues,
        suggestions=suggestions,
        risk_flags=risk_flags,
        raw_response_excerpt=raw_content[:800],
        model_name=model_name,
    )


def get_provider() -> BaseLLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    if settings.llm_provider == "openai-compatible":
        return OpenAICompatibleProvider()
    raise LLMConfigurationError(f"不支持的模型提供方：{settings.llm_provider}")


def get_provider_status() -> dict[str, Any]:
    provider = get_provider()
    status = provider.status()
    config = settings.get_llm_settings(include_secret=False)
    return {
        "provider": status["provider"],
        "model_name": status["model_name"] if status["provider"] == "mock" else config["model_name"],
        "ready": status["ready"],
        "using_mock_fallback": status["using_mock_fallback"],
        "message": status["message"],
        "base_url": config["base_url"],
        "api_path": config["api_path"],
        "timeout_seconds": config["timeout_seconds"],
        "temperature": config["temperature"],
        "extra_headers": config["extra_headers"],
        "api_key_configured": config["api_key_configured"],
        "api_key_masked": config["api_key_masked"],
    }
