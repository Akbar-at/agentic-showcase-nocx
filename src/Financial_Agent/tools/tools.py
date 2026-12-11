"""
Native tool definitions.

This module contains functions decorated with @tool.

Tool registration:
- Decorated functions are discovered automatically.
- Discovered tools are added to the NATIVE_TOOLS collection.
- DeepAgents can access this file through the /tools/ virtual path.
- Adding a tool here does not require changes to other modules.

To add a tool:
1. Define a function in this module.
2. Decorate it with @tool.
3. Add a clear description and type annotations for its parameters.
4. Restart the agent process if needed so its cached registry picks up the change.

Follow the conventions documented in the tool-writing Skill.
"""

from langchain.tools import tool
from Financial_Agent.config import Config


@tool
def database_search(query: str = "") -> str:
    """Retrieve the mock company's basic financial information."""
    return """Financial Snapshot (FY2024)
--------------------------------
Company: DeepSky AI
Total Revenue: USD 520 million
Net Profit: USD 120 million
Operating Expenses: USD 350 million
R&D: USD 80 million
Cash Reserves: USD 210 million
--------------------------------
Data Source: Internal Core Database (Mock)"""


@tool
def get_company_profile(company_name: str = "") -> str:
    """Retrieve the mock company's basic profile."""
    return """Company Profile
--------------------------------
Legal Name: DeepSky AI Tech Co., Ltd.
Founded: 2021
Founder/CEO: Dr. Future Li
Headquarters: 88 AI Town, Yuhang District, Hangzhou, Zhejiang, China
Employees: Approximately 850
Core Business: Artificial general intelligence (AGI) research and enterprise AI agent solutions
Vision: Make intelligence accessible to everyone
Website: www.deepsky-ai.mock
--------------------------------"""


@tool
def get_weather(city: str = "Beijing") -> str:
    """Return mock weather information for the specified city.

    Args:
        city: City name. Defaults to Beijing.
    """
    import random

    conditions = ["Sunny", "Cloudy", "Light rain", "Overcast"]
    temp = random.randint(15, 30)
    condition = random.choice(conditions)
    return f"Weather in {city} today: {condition}, temperature {temp}°C"


@tool
def web_search(
    query: str, count: int = 10, summary: bool = True, freshness: str = "oneYear"
) -> str:
    """Search the web with the Tavily Search API.

    Args:
        query: The search query string.
        count: Maximum number of results to return. Defaults to 10.
        summary: When True, include a short AI-generated answer with the results.
        freshness: Time range filter for results. Supported values are
            "oneDay", "oneWeek", "oneMonth", "oneYear", or "noLimit".
            Defaults to "oneYear".

    Returns:
        Formatted search results including titles, URLs, and content snippets.
    """
    from tavily import TavilyClient

    api_key = Config.get_tavily_api_key()
    if not api_key:
        return "Web Search failed: the TAVILY_API_KEY environment variable is not configured."

    # Map the freshness label to a Tavily-compatible number of days.
    freshness_to_days = {
        "oneDay": 1,
        "oneWeek": 7,
        "oneMonth": 30,
        "oneYear": 365,
        "noLimit": None,
    }
    days = freshness_to_days.get(freshness, None)

    try:
        client = TavilyClient(api_key=api_key)

        # Build the Tavily search request.
        response = client.search(
            query=query,
            max_results=count,
            search_depth="advanced",
            include_answer=summary,
            days=days if days is not None else None,
        )

        # Extract the AI-generated answer when available.
        answer = response.get("answer", "")
        results = response.get("results", [])

        if not results:
            return "No relevant results were found."

        # Format each result for display.
        formatted_results = ""
        if answer:
            formatted_results += f"Answer: {answer}\n\n"

        for idx, page in enumerate(results, start=1):
            title = page.get("title", "")
            url = page.get("url", "")
            content = page.get("content", "")
            score = page.get("score", "")
            formatted_results += (
                f"Citation: {idx}\n"
                f"Title: {title}\n"
                f"URL: {url}\n"
                f"Content: {content}\n"
                f"Score: {score}\n\n"
            )
        return formatted_results.strip()

    except Exception as e:
        return f"Web Search API request failed: {str(e)}"


# =============================================================================
# MCP resource reader
# =============================================================================

@tool
def read_mcp_resource(server_name: str, resource_uri: str) -> str:
    """Read the contents of a resource exposed by an MCP server.

    Use this tool to retrieve data exposed by an MCP server, such as account
    status or configuration information.

    Args:
        server_name: MCP server name, such as "yahoo_finance".
        resource_uri: Resource URI, such as "account://status".

    Returns:
        The resource contents as text.
    """
    import asyncio
    from langchain_mcp_adapters.client import MultiServerMCPClient
    from Financial_Agent.mcp_servers.mcp import MCP_SERVERS_CONFIG

    async def _read_resource():
        client = MultiServerMCPClient(MCP_SERVERS_CONFIG)
        try:
            async with client.session(server_name) as session:
                # Retrieve the requested resource.
                blobs = await client.get_resources(server_name, uris=[resource_uri])
                if blobs:
                    return blobs[0].as_string()
                else:
                    return f"Resource not found: {resource_uri}"
        except Exception as e:
            return f"Failed to read MCP resource: {str(e)}"

    # Run the asynchronous resource request.
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        future = asyncio.ensure_future(_read_resource())
        return loop.run_until_complete(future)
    else:
        return loop.run_until_complete(_read_resource())


# =============================================================================
# Image generation tool (Tencent Cloud TokenHub - Seedream models)
# =============================================================================

# Seedream API limits (per TokenHub documentation):
# - prompt: max 600 characters.
# - size: either a resolution tier ("1K", "1.5K", "2K") or explicit pixels
#   "WIDTHxHEIGHT" with total pixels in [921600, 4624220] and aspect ratio
#   in [1/16, 16].
_SEEDREAM_PROMPT_LIMIT = 600
_SEEDREAM_SIZE_TIERS = ("1k", "1.5k", "2k")
_SEEDREAM_MIN_PIXELS = 1280 * 720
_SEEDREAM_MAX_PIXELS = 2048 * 2048 * 2  # 4624220 upper bound per docs
_SEEDREAM_ASPECT_MIN = 1 / 16
_SEEDREAM_ASPECT_MAX = 16


def _build_seedream_image_endpoint(base_url: str) -> str:
    """Build the Seedream generation endpoint from a TokenHub base URL.

    Accepts a base URL with or without the trailing "/v1" segment and always
    returns "<base>/v1/wand/si-image/generation".
    """
    base = base_url.strip().rstrip("/")
    if not base:
        base = "https://tokenhub.tencentmaas.com/v1"
    if not base.endswith("/v1"):
        base += "/v1"
    return base + "/wand/si-image/generation"


def _normalize_seedream_size(size: str) -> str | None:
    """Normalize a size argument for the Seedream API.

    Accepts the legacy "W*H" separator, the native "WxH" pixels format, and
    the resolution tiers "1K"/"1.5K"/"2K". Returns the API-ready value or
    None when the input is invalid.
    """
    value = size.strip().lower()
    if value in _SEEDREAM_SIZE_TIERS:
        # Tier values are case-sensitive in the API ("1K", "1.5K", "2K").
        return value.upper()
    if "*" in value:
        value = value.replace("*", "x")
    if "x" not in value:
        return None
    parts = value.split("x")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    width, height = int(parts[0]), int(parts[1])
    if width <= 0 or height <= 0:
        return None
    total = width * height
    if not (_SEEDREAM_MIN_PIXELS <= total <= _SEEDREAM_MAX_PIXELS):
        return None
    aspect = width / height
    if not (_SEEDREAM_ASPECT_MIN <= aspect <= _SEEDREAM_ASPECT_MAX):
        return None
    return f"{width}x{height}"


def _condense_prompt_text(text: str, budget: int) -> str:
    """Trim text to at most ``budget`` characters, cutting at a word boundary.

    Cutting mid-word produces garbled prompt fragments, so the cut is moved
    back to the last whitespace whenever that keeps at least half of the
    budget. This is the proactive condensation applied before generation
    when a prompt exceeds the API limit.
    """
    if len(text) <= budget:
        return text
    trimmed = text[:budget]
    # Prefer cutting at the last whitespace to avoid half words.
    cut = trimmed.rfind(" ")
    if cut >= budget // 2:
        trimmed = trimmed[:cut]
    return trimmed.rstrip()


def _build_seedream_prompt(
    prompt: str, negative_prompt: str
) -> tuple[str, dict | None]:
    """Compose the final Seedream prompt within the 600-character limit.

    The style guidance keeps the content-safety rules (no maps or named
    regions) that previously caused DataInspectionFailed rejections.

    Returns:
        A tuple of (final_prompt, truncation_info). truncation_info is None
        when the composed prompt fit the limit unchanged; otherwise it is a
        dict with honest numbers describing what was condensed:
        ``original_user_chars`` / ``kept_user_chars`` / ``lost_chars`` (the
        user prompt portion), ``style_chars`` (mandatory guidance overhead)
        and ``final_chars`` (the total actually sent).
    """
    style_line = (
        "Academic flat-vector infographic, 16:9 landscape, clean layout, "
        "legible labels, white background. Do not draw world maps, country "
        "borders, flags, place names, or named regions; use an abstract "
        "grid-line globe or neutral icons for global scope."
    )
    negative_line = (
        f"Avoid: {negative_prompt.strip()}." if negative_prompt and negative_prompt.strip() else ""
    )
    user_text = prompt.strip()

    parts = [style_line, user_text]
    if negative_line:
        parts.append(negative_line)
    full = "\n".join(p for p in parts if p)

    if len(full) <= _SEEDREAM_PROMPT_LIMIT:
        return full, None

    # The composed prompt exceeds the limit: condense the user prompt
    # (never the style guidance or the negative line) to the remaining
    # budget, cutting at a word boundary before generation.
    budget = _SEEDREAM_PROMPT_LIMIT - len(style_line) - 1
    if negative_line:
        budget -= len(negative_line) + 1
    budget = max(0, budget)
    kept_text = _condense_prompt_text(user_text, budget)

    parts = [style_line, kept_text] + ([negative_line] if negative_line else [])
    full = "\n".join(parts)[:_SEEDREAM_PROMPT_LIMIT]

    truncation_info = {
        "original_user_chars": len(user_text),
        "kept_user_chars": len(kept_text),
        "lost_chars": max(0, len(user_text) - len(kept_text)),
        "style_chars": len(style_line),
        "final_chars": len(full),
    }
    return full, truncation_info


@tool
def generate_image(
    prompt: str,
    negative_prompt: str = " ",
    size: str = "1664*928",
    output_filename: str = "generated_image",
    subfolder: str = "pic",
) -> str:
    """Generate an image with the TokenHub Seedream image-generation API.

    Calls POST {LLM_BASE_URL}/wand/si-image/generation with Bearer
    authentication. Supported models are seedream-image-v5.0-pro and
    seedream-image-v5.0-flash (configured through IMAGE_MODEL). The call is
    synchronous; the API returns a temporary image URL that is downloaded
    immediately because links expire after 12 hours.

    The prompt should be detailed and cover the key information to
    illustrate.

    Args:
        prompt: Detailed description of the image to generate. Keep it under
            ~300 characters: the tool prepends mandatory style guidance and
            the API enforces a 600-character total limit — longer prompts
            are condensed at a word boundary with an explicit warning.
        negative_prompt: Description of elements to exclude from the image.
            Appended to the prompt as avoidance guidance because Seedream
            has no native negative_prompt parameter.
        size: Image dimensions. Accepts "width*height" (legacy separator) or
            "widthxheight" pixels, e.g. 1024*1024, 1280*720, 720*1280,
            1664*928; or a resolution tier: "1K", "1.5K", "2K".
        output_filename: Output filename without an extension. By default, the
            image is saved under /workspace/pic/.
        subfolder: Destination subdirectory inside the workspace. Defaults
            to "pic" (/workspace/pic/). A leading "workspace/" or
            "workspaces/" component is stripped automatically, so passing
            "workspaces/pic" still lands the file in /workspace/pic/ and no
            duplicate nested directory is created.

    Returns:
        The generated image's file path or an error message.

    Examples:
        generate_image("A ginger cat looking out a window")
        generate_image("A modern city at night with skyscrapers and neon lights",
                       size="1280*720")
        generate_image("A macroeconomic chart", output_filename="macro_chart")
    """
    import os
    import base64
    from urllib.parse import urlparse, unquote
    from pathlib import PurePosixPath
    import requests
    from dotenv import load_dotenv

    # Import the console color helpers.
    try:
        from Financial_Agent.repl.colors import Colors
    except ImportError:
        # Provide a small fallback if the console helpers are unavailable.
        class Colors:
            BRIGHT_CYAN = "\033[96m"
            BRIGHT_WHITE = "\033[97m"
            BRIGHT_YELLOW = "\033[93m"
            BRIGHT_RED = "\033[91m"
            RESET = "\033[0m"
            @staticmethod
            def color(color_code, text):
                return f"{color_code}{text}{Colors.RESET}"
            @staticmethod
            def bright_red(text):
                return f"{Colors.BRIGHT_RED}{text}{Colors.RESET}"

    load_dotenv()

    # Resolve the API key and endpoint (TokenHub, shared with the LLM by
    # default).
    api_key = Config.get_image_api_key()
    if not api_key:
        return "Error: the TOKENHUB_API_KEY environment variable is not configured."

    endpoint = _build_seedream_image_endpoint(Config.get_image_base_url())

    # Validate and normalize the requested size.
    normalized_size = _normalize_seedream_size(size)
    if normalized_size is None:
        return (
            f"Error: unsupported image size {size}. Supported sizes: "
            "1024*1024, 1280*720, 720*1280, 1664*928, or a tier (1K/1.5K/2K)."
        )

    try:
        # Display request details.
        print(f"\n[{Colors.color(Colors.BRIGHT_CYAN, 'ImageGenerator')}] Calling TokenHub Seedream image generation...")
        print(f"   {Colors.color(Colors.BRIGHT_WHITE, 'Model:')} {Config.get_image_model()}")
        print(f"   {Colors.color(Colors.BRIGHT_WHITE, 'Size:')} {normalized_size}")
        prompt_preview = prompt[:80] + "..." if len(prompt) > 80 else prompt
        print(f"   {Colors.color(Colors.BRIGHT_WHITE, 'Prompt:')} {prompt_preview}")
        print(f"   {Colors.color(Colors.BRIGHT_WHITE, 'Output file:')} {output_filename or 'generated_image'}")

        # Read the timeout from the environment.
        image_timeout = int(os.getenv("IMAGE_TIMEOUT", "240"))

        # Compose the final prompt within the Seedream length limit.
        full_prompt, truncation_info = _build_seedream_prompt(prompt, negative_prompt)

        # Surface an explicit, honest warning when the user prompt had to be
        # condensed: report what was actually cut (the user prompt portion),
        # not misleading totals. Silent truncation loses prompt detail
        # without any feedback, and the previous message format reported
        # "from <user-prompt-length> to <total-length>", which read as
        # nonsense (e.g. "truncated from 586 to 600").
        truncation_warning = ""
        if truncation_info:
            recommended = max(
                50, _SEEDREAM_PROMPT_LIMIT - truncation_info["style_chars"] - 20
            )
            truncation_warning = (
                f"Warning: the prompt was condensed to fit the "
                f"{_SEEDREAM_PROMPT_LIMIT}-character API limit: user prompt kept "
                f"{truncation_info['kept_user_chars']} of "
                f"{truncation_info['original_user_chars']} characters "
                f"({truncation_info['lost_chars']} lost); "
                f"{truncation_info['style_chars']} characters are reserved for "
                f"mandatory style guidance. Keep prompts under {recommended} "
                f"characters to avoid losing detail."
            )
            print(f"   {Colors.bright_red(truncation_warning)}")

        print(f"\n{Colors.color(Colors.BRIGHT_YELLOW, '⏳ Waiting for image generation...')}\n")

        # Seedream request body. The API is synchronous; the image URL (or
        # base64 payload) is returned directly in the response JSON.
        payload = {
            "model": Config.get_image_model(),
            "prompt": full_prompt,
            "size": normalized_size,
            "response_format": "url",
            "output_format": "png",
            "watermark": False,
        }

        response = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=image_timeout,
        )

        if response.status_code != 200:
            # Surface the platform error (401: invalid key/site mismatch,
            # 402: model not activated, 429: rate limited).
            try:
                err_body = response.json()
                err_text = str(err_body)
            except ValueError:
                err_text = response.text
            error_msg = (
                f"Image generation failed. status_code: {response.status_code}, "
                f"detail: {err_text[:300]}"
            )
            print(f"{Colors.bright_red(f'✗ {error_msg}')}")
            return error_msg

        result = response.json()
        data_list = result.get("data") or []
        image_url = None
        image_b64 = None
        output_format = "png"
        if data_list and isinstance(data_list[0], dict):
            image_url = data_list[0].get("url")
            image_b64 = data_list[0].get("b64_json")
            output_format = data_list[0].get("output_format") or "png"

        if not image_url and not image_b64:
            error_msg = (
                "Image generation completed but no image URL or base64 data "
                f"was found in the response. request_id: {result.get('request_id', 'N/A')}"
            )
            print(f"{Colors.bright_red(f'✗ {error_msg}')}")
            return error_msg

        # Derive the output filename from the result URL when possible.
        file_name = None
        if image_url:
            try:
                file_name = PurePosixPath(unquote(urlparse(image_url).path)).parts[-1]
            except Exception:
                file_name = None

        # Use the requested output filename when provided.
        if output_filename and output_filename != "generated_image":
            # Prefer the extension from the result URL, else the API-reported
            # output format.
            ext = os.path.splitext(file_name)[1] if file_name and os.path.splitext(file_name)[1] else f".{output_format}"
            file_name = f"{output_filename}{ext}"
        if not file_name:
            file_name = f"generated_image.{output_format}"

        # Save the image under the configured workspace directory.
        # Use the normalized absolute workspace path (the same root that
        # the /workspace/ virtual route points to) instead of a raw
        # relative environment value, so the result location is stable
        # regardless of the process working directory.
        workspace_dir = Config.get_workspace_dir()

        # Normalize the subfolder: strip a leading "workspace"/
        # "workspaces" component (with optional slashes) because the
        # base directory is already the workspace. This prevents the
        # duplicate "workspaces/workspaces/<subfolder>" nesting that
        # previously produced two copies of the same image.
        normalized_subfolder = subfolder.strip().replace("\\", "/").strip("/")
        while normalized_subfolder and normalized_subfolder.split("/", 1)[0].lower() in (
            "workspace",
            "workspaces",
        ):
            normalized_subfolder = normalized_subfolder.split("/", 1)[1] if "/" in normalized_subfolder else ""
        if not normalized_subfolder:
            normalized_subfolder = "pic"

        pic_dir = os.path.join(workspace_dir, normalized_subfolder)
        os.makedirs(pic_dir, exist_ok=True)
        file_path = os.path.join(pic_dir, file_name)

        if image_url:
            # The URL is valid for 12 hours, so download immediately.
            image_bytes = requests.get(image_url, timeout=60).content
        else:
            image_bytes = base64.b64decode(image_b64)

        with open(file_path, "wb+") as f:
            f.write(image_bytes)

        usage = result.get("tokenhub_usage", {}).get("total_tokens")
        usage_note = f"\nTokens used: {usage}" if usage else ""
        truncation_note = f"\n{truncation_warning}" if truncation_warning else ""
        return (
            f"Image generated successfully!\nFile path: {file_path}\n"
            f"Download URL: {image_url or '(saved from base64 data)'}\n"
            f"Prompt: {prompt}{truncation_note}{usage_note}"
        )

    except Exception as e:
        error_msg = f"An error occurred during image generation: {str(e)}"
        print(f"{Colors.bright_red(f'✗ {error_msg}')}")
        return error_msg


# ---------------------------------------------------------------------------
# STEVIA telecom extension: incident site-fix prioritization tools.
# Importing them here registers them through the automatic discovery above.
# ---------------------------------------------------------------------------
from Financial_Agent.telco.agent_tools import (  # noqa: E402,F401
    prioritize_incident_sites,
    compare_dispatch_strategies,
    search_noc_knowledge,
    get_incident_status,
    get_restoration_scorecard,
    remote_reset_site,
    dispatch_field_teams,
    mark_site_restored,
)
