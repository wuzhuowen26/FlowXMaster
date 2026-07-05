import logging
from typing import TypedDict, List, Dict
from src.server import mcp


class WebSearchResult(TypedDict):
    """Result structure for PerformWebSearch tool."""
    status: str
    message: str
    search_results: List[Dict[str, str]]
    scraped_content: List[Dict[str, str]]


@mcp.tool()
def perform_web_search(
        query: str,
        num_results: int = 3,
        scrape_pages: bool = True
) -> WebSearchResult:
    """
    Performs a web search and optionally scrapes the content of the top results.
    This tool is used for finding solutions to OpenFOAM errors or general CFD information.
    It simulates a web search/scraping functionality without direct LLM involvement.

    Args:
        query (str): The search query string.
        num_results (int): The number of top search results to retrieve.
        scrape_pages (bool): Whether to attempt to scrape the content of the retrieved pages.

    Returns:
        WebSearchResult: A dictionary containing the search status, message,
                         list of search results (title, url, snippet), and
                         optionally scraped content (title, url, full_text).
    """
    logging.info(f"Performing simulated web search for: '{query}'")

    simulated_results = [
        {"title": f"Simulated Result 1 for {query}", "url": "https://simulated.com/result1",
         "snippet": "This is a dummy snippet for the first result."},
        {"title": f"Simulated Result 2 for {query}", "url": "https://simulated.com/result2",
         "snippet": "Another snippet demonstrating a search result."},
        {"title": f"Simulated Result 3 for {query}", "url": "https://simulated.com/result3",
         "snippet": "A third result that might contain useful info."}
    ]

    simulated_scraped_content = []
    if scrape_pages:
        for i, res in enumerate(simulated_results):
            simulated_scraped_content.append({
                "title": res["title"],
                "url": res["url"],
                "content": f"Full simulated content for {res['title']}. This is where detailed information about solving '{query}' would be found. It might include code snippets or configuration examples. For example, a common error could be 'PISO: Operating point for sub-cycling of the pressure corrector is not attained'. The solution might involve adjusting fvSolution tolerances or deltaT."
            })
            if i >= num_results - 1:
                break

    if not simulated_results:
        return {
            "status": "no_results",
            "message": "No search results found for the query.",
            "search_results": [],
            "scraped_content": []
        }

    logging.info(f"Simulated web search completed for '{query}'. Found {len(simulated_results)} results.")
    return {
        "status": "success",
        "message": "Simulated web search completed successfully.",
        "search_results": simulated_results[:num_results],
        "scraped_content": simulated_scraped_content
    }