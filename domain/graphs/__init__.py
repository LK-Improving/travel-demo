from core.llm import MockLLMHandler
from domain.graphs.travel_graph import build_travel_graph
from domain.mock_llm import travel_mock_llm_handler


def build_graph():
    """统一业务图构建入口（供 server/app.py 与 cli.py 零业务耦合调用）。"""
    return build_travel_graph()


def get_mock_llm_handler() -> MockLLMHandler:
    """返回当前业务领域的本地确定性流式 Mock LLM 处理器。"""
    return travel_mock_llm_handler


__all__ = ["build_graph", "build_travel_graph", "get_mock_llm_handler"]
