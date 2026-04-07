import json
import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest

# wikipedia must be in sys.modules before WikipediaTools/WikipediaReader import it at module level
_mock_wiki = ModuleType("wikipedia")
_mock_wiki.summary = MagicMock()
_mock_wiki_exceptions = ModuleType("wikipedia.exceptions")


class _FakeDisambiguationError(Exception):
    def __init__(self, title, may_refer_to):
        self.options = may_refer_to


class _FakePageError(Exception):
    pass


_mock_wiki_exceptions.DisambiguationError = _FakeDisambiguationError
_mock_wiki_exceptions.PageError = _FakePageError
_mock_wiki.exceptions = _mock_wiki_exceptions

sys.modules.setdefault("wikipedia", _mock_wiki)
sys.modules.setdefault("wikipedia.exceptions", _mock_wiki_exceptions)

from agno.tools.wikipedia import WikipediaTools  # noqa: E402


def test_init_defaults():
    tools = WikipediaTools()
    assert tools.auto_suggest is True
    assert tools.knowledge is None


def test_init_auto_suggest_false():
    tools = WikipediaTools(auto_suggest=False)
    assert tools.auto_suggest is False


def test_search_happy_path():
    tools = WikipediaTools()
    with patch.object(
        _mock_wiki, "summary", return_value="Nvidia Corporation is a technology company."
    ) as mock_summary:
        result = tools.search_wikipedia("Nvidia")
        data = json.loads(result)
        assert data["name"] == "Nvidia"
        assert "Nvidia Corporation" in data["content"]
        mock_summary.assert_called_once_with("Nvidia", auto_suggest=True)


def test_search_auto_suggest_false_passed_through():
    tools = WikipediaTools(auto_suggest=False)
    with patch.object(_mock_wiki, "summary", return_value="Test content") as mock_summary:
        tools.search_wikipedia("Test")
        mock_summary.assert_called_once_with("Test", auto_suggest=False)


def test_search_disambiguation_error():
    tools = WikipediaTools()
    with patch.object(
        _mock_wiki,
        "summary",
        side_effect=_FakeDisambiguationError("Nvidia", ["Nvidia Corporation", "Nvidia Shield", "Nvidia Tegra"]),
    ):
        result = tools.search_wikipedia("Nvidia")
        data = json.loads(result)
        assert data["disambiguation"] == "Nvidia"
        assert "Nvidia Corporation" in data["options"]
        assert len(data["options"]) <= 10


def test_search_page_error():
    tools = WikipediaTools()
    with patch.object(_mock_wiki, "summary", side_effect=_FakePageError("not found")):
        result = tools.search_wikipedia("nonexistent_page_xyz")
        data = json.loads(result)
        assert data["error"] == "page_not_found"
        assert data["query"] == "nonexistent_page_xyz"


def test_search_generic_exception():
    tools = WikipediaTools()
    with patch.object(_mock_wiki, "summary", side_effect=ConnectionError("network down")):
        result = tools.search_wikipedia("Test")
        data = json.loads(result)
        assert "network down" in data["error"]


def test_max_disambiguation_options_default():
    tools = WikipediaTools()
    assert tools.max_disambiguation_options == 10


def test_max_disambiguation_options_custom():
    many_options = [f"Option {i}" for i in range(30)]
    tools = WikipediaTools(max_disambiguation_options=5)
    with patch.object(
        _mock_wiki,
        "summary",
        side_effect=_FakeDisambiguationError("Mercury", many_options),
    ):
        result = tools.search_wikipedia("Mercury")
        data = json.loads(result)
        assert len(data["options"]) == 5
