"""
Web Tools for Claude Code Replica

My observation about web capabilities:
1. WebFetch - Fetch and analyze web content with AI processing
2. WebSearch - Search the web for current information

Key patterns:
- WebFetch converts HTML to markdown
- WebFetch has 15-minute caching
- WebSearch requires year-aware queries
- Must include Sources section after using WebSearch
- Handle redirects by making new requests
"""

from typing import Optional
from langchain_core.tools import BaseTool
import requests
from datetime import datetime


class WebFetchTool(BaseTool):
    """
    Fetch and process web content.

    My usage:
    - Fetch documentation
    - Analyze web pages
    - Follow links in research
    - Handle redirects by retrying with new URL

    Features:
    - Converts HTML to markdown
    - AI processes content with given prompt
    - 15-minute cache
    - Handles redirects
    """
    name: str = "WebFetch"
    description: str = """Fetch content from URL and process with AI.

Features:
- URL must be fully-formed and valid
- HTTP upgraded to HTTPS automatically
- Converts HTML to markdown for analysis
- 15-minute cache for repeated accesses
- If redirect occurs, make new request with redirect URL

Returns AI analysis of the page content based on your prompt."""

    # Simple cache
    _cache: dict = {}
    _cache_ttl: int = 900  # 15 minutes

    def _run(self, url: str, prompt: str) -> str:
        """Fetch URL and process with prompt."""
        import time
        from html2text import HTML2Text

        # Check cache
        cache_key = url
        if cache_key in self._cache:
            cached = self._cache[cache_key]
            if time.time() - cached["time"] < self._cache_ttl:
                return f"(Cached) Processing with prompt: {prompt}\n\n{cached['content'][:5000]}"

        try:
            # Upgrade HTTP to HTTPS
            if url.startswith("http://"):
                url = "https://" + url[7:]

            response = requests.get(
                url,
                timeout=30,
                headers={"User-Agent": "Claude-Code-Replica/1.0"},
                allow_redirects=True
            )

            # Check for cross-host redirect
            if response.history:
                final_url = response.url
                original_host = url.split("/")[2]
                final_host = final_url.split("/")[2]
                if original_host != final_host:
                    return f"Redirect detected to different host. Please fetch: {final_url}"

            # Convert HTML to markdown
            h = HTML2Text()
            h.ignore_links = False
            h.ignore_images = True
            markdown_content = h.handle(response.text)

            # Cache it
            self._cache[cache_key] = {
                "time": time.time(),
                "content": markdown_content
            }

            # In real implementation, would call AI here
            # For now, return content with prompt context
            result = f"URL: {url}\nPrompt: {prompt}\n\nContent (markdown):\n"
            result += markdown_content[:5000]
            if len(markdown_content) > 5000:
                result += "\n...[content truncated]"

            return result

        except requests.exceptions.Timeout:
            return f"Error: Request timed out for {url}"
        except requests.exceptions.RequestException as e:
            return f"Error fetching URL: {e}"
        except ImportError:
            return "Error: html2text not installed. Run: pip install html2text"
        except Exception as e:
            return f"Error: {e}"


class WebSearchTool(BaseTool):
    """
    Search the web for current information.

    My observation:
    - I MUST include Sources section after answering
    - I must use correct year in queries (2026 currently)
    - Results include links as markdown hyperlinks

    Critical requirement:
    After using this tool, I MUST add:
    ```
    Sources:
    - [Title](URL)
    ```
    """
    name: str = "WebSearch"
    description: str = """Search the web for current information.

CRITICAL: After answering, you MUST include a Sources section:
```
Sources:
- [Source Title 1](https://example.com/1)
- [Source Title 2](https://example.com/2)
```

Important:
- Use current year (2026) in queries for recent info
- Supports domain filtering (allowed/blocked)
- Results include markdown hyperlinks"""

    def _run(
        self,
        query: str,
        allowed_domains: Optional[list[str]] = None,
        blocked_domains: Optional[list[str]] = None
    ) -> str:
        """
        Search the web using DuckDuckGo.
        """
        try:
            # Use DuckDuckGo HTML search (no API key required)
            search_url = "https://html.duckduckgo.com/html/"
            response = requests.post(
                search_url,
                data={"q": query},
                headers={"User-Agent": "Claude-Code-Replica/1.0"},
                timeout=15
            )
            response.raise_for_status()

            # Parse results from HTML
            results = self._parse_ddg_results(response.text)

            # Apply domain filters
            if allowed_domains:
                results = [r for r in results if any(d in r["url"] for d in allowed_domains)]
            if blocked_domains:
                results = [r for r in results if not any(d in r["url"] for d in blocked_domains)]

            if not results:
                return f"No results found for: {query}"

            # Format results
            output = f"Search results for: {query}\n\n"
            for i, r in enumerate(results[:10], 1):
                output += f"{i}. [{r['title']}]({r['url']})\n"
                if r.get("snippet"):
                    output += f"   {r['snippet'][:200]}\n"
                output += "\n"

            output += "\nReminder: Include Sources section in your response!"
            return output

        except requests.exceptions.RequestException as e:
            return f"Search error: {e}"
        except Exception as e:
            return f"Error: {e}"

    def _parse_ddg_results(self, html: str) -> list[dict]:
        """Parse DuckDuckGo HTML results."""
        import re
        results = []

        # Find result blocks
        # DuckDuckGo HTML format: <a class="result__a" href="...">title</a>
        # and <a class="result__snippet">snippet</a>
        pattern = r'<a[^>]*class="result__a"[^>]*href="([^"]*)"[^>]*>([^<]*)</a>'
        snippet_pattern = r'<a[^>]*class="result__snippet"[^>]*>([^<]*)</a>'

        matches = re.findall(pattern, html)
        snippets = re.findall(snippet_pattern, html)

        for i, (url, title) in enumerate(matches[:10]):
            # DuckDuckGo wraps URLs, extract actual URL
            if "uddg=" in url:
                url_match = re.search(r'uddg=([^&]+)', url)
                if url_match:
                    from urllib.parse import unquote
                    url = unquote(url_match.group(1))

            result = {
                "title": title.strip(),
                "url": url,
                "snippet": snippets[i].strip() if i < len(snippets) else ""
            }
            results.append(result)

        return results
