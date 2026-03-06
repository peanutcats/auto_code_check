from app.services.rule_checker import run_rule_checks


def test_rule_checker_detects_missing_function_and_pass() -> None:
    reference_code = """
def solve(x):
    return x + 1
"""
    student_code = """
def helper():
    pass
"""
    result = run_rule_checks(reference_code, student_code, 100)
    assert result.syntax_valid is True
    assert result.missing_reference_functions == ["solve"]
    assert result.pass_statement_count == 1
    assert "缺少关键函数" in result.risk_flags


def test_rule_checker_detects_syntax_error() -> None:
    result = run_rule_checks("def solve():\n    return 1\n", "def solve(:\n    return 1\n", 100)
    assert result.syntax_valid is False
    assert "语法错误" in result.risk_flags
    assert result.heuristic_score < 100

