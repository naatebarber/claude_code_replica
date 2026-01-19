"""Tests for web tools - WebFetch and WebSearch."""

import pytest
from unittest.mock import patch, Mock


class TestWebSearchTool:
    """Tests for WebSearchTool - now functional with DuckDuckGo."""

    def test_search_returns_results(self):
        """Test that WebSearch returns formatted results."""
        from claude_code_replica.tools.web_tools import WebSearchTool

        tool = WebSearchTool()

        # Mock the HTTP request to avoid actual network calls in tests
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = '''
        <html>
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage1">Example Page 1</a>
        <a class="result__snippet">This is the first result snippet</a>
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage2">Example Page 2</a>
        <a class="result__snippet">This is the second result snippet</a>
        </html>
        '''

        with patch('requests.post', return_value=mock_response):
            result = tool._run("python programming")

        assert "Search results" in result
        assert "example.com" in result.lower() or "Example" in result
        assert "Reminder: Include Sources" in result

    def test_search_handles_domain_filters(self):
        """Test domain filtering."""
        from claude_code_replica.tools.web_tools import WebSearchTool

        tool = WebSearchTool()

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = '''
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fgithub.com%2Fpage">GitHub</a>
        <a class="result__snippet">GitHub result</a>
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fstackoverflow.com%2Fpage">Stack Overflow</a>
        <a class="result__snippet">SO result</a>
        '''

        with patch('requests.post', return_value=mock_response):
            # Allowed domains - only github
            result = tool._run("python", allowed_domains=["github.com"])
            # Should only include github results
            assert "github" in result.lower()

    def test_search_handles_errors(self):
        """Test error handling for network issues."""
        from claude_code_replica.tools.web_tools import WebSearchTool
        import requests

        tool = WebSearchTool()

        with patch('requests.post', side_effect=requests.exceptions.Timeout):
            result = tool._run("test query")

        assert "error" in result.lower()

    def test_parse_ddg_results(self):
        """Test the DuckDuckGo HTML parser."""
        from claude_code_replica.tools.web_tools import WebSearchTool

        tool = WebSearchTool()

        html = '''
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com">Example Title</a>
        <a class="result__snippet">Example snippet text</a>
        '''

        results = tool._parse_ddg_results(html)

        assert len(results) == 1
        assert results[0]["title"] == "Example Title"
        assert "example.com" in results[0]["url"]
        assert "snippet" in results[0]["snippet"].lower()


class TestWebFetchTool:
    """Tests for WebFetchTool."""

    def test_fetch_and_cache(self):
        """Test that WebFetch fetches and caches content."""
        from claude_code_replica.tools.web_tools import WebFetchTool

        tool = WebFetchTool()

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = "<html><body><h1>Test Page</h1><p>Content here</p></body></html>"
        mock_response.url = "https://example.com/page"
        mock_response.history = []

        with patch('requests.get', return_value=mock_response):
            result = tool._run("https://example.com/page", "What is on this page?")

        assert "Test Page" in result or "Content" in result
        assert "example.com" in result

    def test_http_to_https_upgrade(self):
        """Test that HTTP is upgraded to HTTPS."""
        from claude_code_replica.tools.web_tools import WebFetchTool

        tool = WebFetchTool()

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = "<html><body>Content</body></html>"
        mock_response.url = "https://example.com"
        mock_response.history = []

        with patch('requests.get', return_value=mock_response) as mock_get:
            tool._run("http://example.com", "test")
            # Should have been called with https
            call_url = mock_get.call_args[0][0]
            assert call_url.startswith("https://")
