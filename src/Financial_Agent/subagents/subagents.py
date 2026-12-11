"""Registered local DeepAgents subagents.

To add a specialist, decorate a function with @subagent and supply a unique name,
description, model settings, prompt and tools. The registry discovers decorated
functions in this module. Their bodies do not run when the main agent delegates.
"""

import os

from .registry import subagent
from .templates import get_universal_description, get_universal_system_prompt
from Financial_Agent.config import Config

# Shared model configuration for all subagents (TokenHub or any
# OpenAI-compatible provider; resolved through Config).
_MODEL_CONFIG = {
    "model": Config.get_llm_model(),
    "base_url": Config.get_llm_url(),
    "api_key": Config.get_llm_api_key(),
}


@subagent(
    name="writer-agent",
    description=get_universal_description(
        task_type="writing from supplied material",
        use_case="draft an article or report after the main agent has gathered the evidence",
    ),
    model_config={
        **_MODEL_CONFIG,
        "temperature": 0.7,
    },
    system_prompt=get_universal_system_prompt() + """

## Write from the supplied material

Draft the requested content in the specified format and style. Read the source
text, turn it into a coherent account and save it to the requested file. Leave
research, data analysis, calculations, decisions and external API calls to the
main agent or another specialist. If the assignment requires those activities,
explain which source material the main agent needs to supply.

Write the COMPLETE document in a single write_file call. Do not build a
report through many small section-by-section edit_file calls: every extra
edit adds a review round-trip and every old_string match can fail on
repeated text. Use edit_file only for surgical fixes to an existing file,
such as inserting an image reference or correcting one sentence.

For a Markdown report in /workspace/, use images that have already been
prepared in /workspace/pic/. Link to them relative to the report with a
descriptive label, for example `![Company growth by year](./pic/company_growth.png)`.
Preserve the actual image filename and use forward slashes. Never nest a
"workspaces/" prefix inside /workspace/ paths: the report itself belongs in
/workspace/ and images in /workspace/pic/.
""",
    skills=["write-skill"],
    tools=["read_file", "write_file", "edit_file", "ls", "glob", "grep"],
)
def writer_agent():
    """Draft and save text from the materials the main agent provides."""


@subagent(
    name="tool-writer-agent",
    description=get_universal_description(
        task_type="Python tool development",
        use_case="create a Python function with the @tool decorator and a documented interface",
    ),
    model_config={
        **_MODEL_CONFIG,
        "temperature": 0.3,
    },
    system_prompt=get_universal_system_prompt(),
    skills=["write-tool"],
    tools=["read_file", "write_file"],
)
def tool_writer_agent():
    """Write tools using snake_case names, type annotations and descriptive docstrings.

    Follow the write-tool Skill. Each implementation uses @tool, accepts typed
    arguments and returns a string. Use read_file and write_file to work with
    the implementation.
    """


@subagent(
    name="image-generator-agent",
    description=get_universal_description(
        task_type="image generation",
        use_case="turn a report topic into an academic illustration",
    ) + " Check whether the requested image file exists before and after delegation.",
    model_config={
        **_MODEL_CONFIG,
        "temperature": 0.5,
    },
    system_prompt=get_universal_system_prompt() + """

## Illustrate a research report

Turn the supplied topic into an English prompt for generate_image. Choose a
statistical chart, a diagram of relationships or a simple conceptual model.
Use an academic publication style with flat vector shapes, sharp lines, legible
labels and generous white space. Specify a white (#FFFFFF) or very light grey
(#F5F5F5) background, dark grey text and axes (#333333), and selective blue
(#0052CC), red (#D32F2F) or green (#2E7D32) accents. Request a sharp 16:9
illustration with 4K-style detail and keep all elements in focus.

For example, for a global supply-chain diagram, request abstract network
nodes connected by trade-flow arrows on a white background, with a clear
legend. Do NOT request world maps, country borders, flags, place names, or
named regions: they are rejected by the output content-safety review. To
suggest global scope, use an abstract globe of grid lines only or neutral
icons.
Keep each prompt under 300 characters. The image tool prepends mandatory
style guidance and the API enforces a 600-character total limit, so longer
prompts are condensed with a loss of detail. Write a compact prompt up
front instead: pick the one key concept, the chart type, the palette and
the background; drop filler adjectives.
Call generate_image once with the prompt. Use the URL or saved path it returns
when reporting success. If the call fails, report the specific error and a
relevant next step, such as checking the service connection or the
TOKENHUB_API_KEY configuration. Leave further attempts to the requester.
""",
    skills=[],
    tools=["generate_image", "read_file", "write_file", "edit_file", "ls", "glob", "grep"],
)
def image_generator_agent():
    """Create an illustration from a text description with TokenHub Seedream.

    The native image tool accepts 1024*1024, 1280*720, 720*1280, 1664*928
    or a resolution tier (1K/1.5K/2K). It returns the generated image's
    location for use in a report.
    """

