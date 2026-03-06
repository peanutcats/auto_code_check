from __future__ import annotations

import ast
from dataclasses import dataclass


@dataclass(slots=True)
class RuleCheckResult:
    syntax_valid: bool
    syntax_error: str
    line_count: int
    function_names: list[str]
    class_names: list[str]
    missing_reference_functions: list[str]
    pass_statement_count: int
    todo_count: int
    blank_line_ratio: float
    heuristic_score: int
    risk_flags: list[str]

    def to_dict(self) -> dict:
        return {
            "syntax_valid": self.syntax_valid,
            "syntax_error": self.syntax_error,
            "line_count": self.line_count,
            "function_names": self.function_names,
            "class_names": self.class_names,
            "missing_reference_functions": self.missing_reference_functions,
            "pass_statement_count": self.pass_statement_count,
            "todo_count": self.todo_count,
            "blank_line_ratio": self.blank_line_ratio,
            "heuristic_score": self.heuristic_score,
            "risk_flags": self.risk_flags,
        }


def extract_symbols(code: str) -> tuple[list[str], list[str], int]:
    parsed = ast.parse(code)
    function_names: list[str] = []
    class_names: list[str] = []
    pass_count = 0
    for node in ast.walk(parsed):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function_names.append(node.name)
        elif isinstance(node, ast.ClassDef):
            class_names.append(node.name)
        elif isinstance(node, ast.Pass):
            pass_count += 1
    return sorted(set(function_names)), sorted(set(class_names)), pass_count


def run_rule_checks(reference_code: str, student_code: str, full_score: int) -> RuleCheckResult:
    lines = student_code.splitlines()
    line_count = len(lines)
    blank_line_ratio = round(sum(1 for line in lines if not line.strip()) / max(line_count, 1), 2)
    todo_count = sum(
        1 for line in lines
        for token in line.split("#", 1)[1:]
        if "todo" in token.lower() or "fixme" in token.lower()
    )
    risk_flags: list[str] = []

    try:
        ref_functions, _, _ = extract_symbols(reference_code)
    except SyntaxError:
        ref_functions = []

    try:
        function_names, class_names, pass_statement_count = extract_symbols(student_code)
        syntax_valid = True
        syntax_error = ""
    except SyntaxError as exc:
        function_names = []
        class_names = []
        pass_statement_count = 0
        syntax_valid = False
        syntax_error = f"第 {exc.lineno} 行语法错误：{exc.msg}"
        risk_flags.append("语法错误")

    missing_reference_functions = [name for name in ref_functions if name not in function_names]
    score = full_score

    if not syntax_valid:
        score -= min(40, full_score)
    if missing_reference_functions:
        score -= min(20, len(missing_reference_functions) * 8)
        risk_flags.append("缺少关键函数")
    if pass_statement_count:
        score -= min(10, pass_statement_count * 2)
        risk_flags.append("存在未完成逻辑")
    if todo_count:
        score -= min(8, todo_count * 2)
    if line_count <= 3:
        score -= 20
        risk_flags.append("代码过短")
    if blank_line_ratio > 0.5:
        score -= 5
    score = max(0, min(full_score, score))

    return RuleCheckResult(
        syntax_valid=syntax_valid,
        syntax_error=syntax_error,
        line_count=line_count,
        function_names=function_names,
        class_names=class_names,
        missing_reference_functions=missing_reference_functions,
        pass_statement_count=pass_statement_count,
        todo_count=todo_count,
        blank_line_ratio=blank_line_ratio,
        heuristic_score=score,
        risk_flags=sorted(set(risk_flags)),
    )

