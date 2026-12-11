# Tool usage notes (learned from experience)

## Tool review / approval behavior
- Read-only tools (web_search, database_search, reads/listing) never trigger approval.
- edit_file is path-scoped: targets under `/workspace/**` are auto-approved (regenerable output, logged with a preview); `/memories/**`, `/skills/**`, `/tools/**` and bare relative paths (which resolve against the project root) keep human review. `EDIT_FILE_REVIEW=false` auto-approves all edits for unattended runs.
- Prefer one complete `write_file` over many small `edit_file` calls: each edit is a review round-trip and old_string matches can fail on repeated text.

## Image generation (image-generator-agent, TokenHub Seedream)
- Provider switched 2026-12-04 from DashScope/qwen-image to Tencent Cloud TokenHub (LLM: deepseek/deepseek-flash; image: seedream-image-v5.0-pro / flash). Endpoint: {LLM_BASE_URL}/wand/si-image/generation, Bearer auth, sync call, response data[].url (valid 12h, download immediately).
- Learned 2026-12-04: Prompts containing world maps with named regions/countries can be rejected by the output content-safety filter (DataInspectionFailed on the old DashScope pipeline).
  - Fix: use an abstract globe (grid lines only, no continents/borders/flags/named regions) plus neutral icons. This passes inspection.
  - 2026-12-04 (hardened): the generate_image prompt builder and the image-generator-agent instructions now prohibit map/border/place-name elements by default, so the safety rejection should not recur.
- Seedream constraints: prompt max 600 chars total (including ~243 chars of mandatory style guidance prepended by the tool, so keep the user prompt under ~300 chars); longer prompts are condensed at a word boundary before generation with an honest warning (kept/lost character counts). size = "WxH" pixels (total 921600–4624220, aspect 1/16–16) or tier 1K/1.5K/2K; legacy "W*H" accepted and normalized.
- TokenHub errors: 401 = invalid key or site/base mismatch; 402 = model not activated in console; 429 = rate limited. Activate models at console.tencentcloud.com/tokenhub (Online Inference).
- Output directory is unified: generate_image resolves the workspace through Config (absolute path, same root as the `/workspace/` virtual route) and strips any leading `workspace(s)/` component from the subfolder argument. Use subfolder `pic` — it lands at `/workspace/pic/`. Passing `workspaces/pic` no longer creates a nested `workspaces/workspaces/pic/` duplicate (the pre-existing duplicate was cleaned up on 2026-12-04).
- Always verify the image file exists with `ls` after generation (skill requirement).

## Running scripts / path handling (2026-12-05, user correction)
- NEVER pass Windows absolute paths (e.g. `D:\...`) to scripts or subagents.
- Use the virtual paths (`/skills/...`, `/workspace/...`) and `os.chdir()` into the script directory,
  then run `python script.py /workspace/...` with virtual absolute paths.
- Working pattern:
  `python -c "import os,subprocess; os.chdir('/skills/market-research-reports/scripts'); subprocess.run(['python','calculate_market_sizing.py','/workspace/market-report/data/market_sizing.json','--output','/workspace/market-report/data/out_sizing.json','--force'])"`
- Scripts that import a sibling helper (e.g. `_common`) require the cwd to be the scripts directory.

## Yahoo Finance MCP
- Frequently rate-limited ("Too Many Requests"); Tiingo fallback works for quotes/history/company info but NOT financial statements. Web search is the documented fallback for gold prices; flag stale/outlier web figures rather than quoting a single number.

## Internal profile/database tools
- `get_company_profile` / `database_search` return mock data for an unrelated company (DeepSky AI). Do not use their output for real company analysis; prefer Yahoo Finance MCP + web sources.
