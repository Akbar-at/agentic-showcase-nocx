# Conda setup guide for the Financial Agent project

Use this guide to run the Financial Agent project on your own computer with an
Anaconda-managed terminal. You will create a Conda environment and use its
Python interpreter to install dependencies and launch the application. The
project uses **Python 3.12**.

This guide targets **Anaconda** (Anaconda Prompt on Windows, Terminal on
macOS). If you prefer the lighter Miniforge distribution, the same commands
work — see the notes at the end of each platform section.

Download or clone the complete project. Keep `main.py`, `pyproject.toml`,
`src`, and `skills` together in one folder. You need internet access to install
packages. A live model API key is required for the agent to answer prompts.

Follow **Windows** or **macOS**, then continue with **Configure the project**
and **Run the project**.

## Windows

1. **Open an Anaconda terminal.** If you already have Anaconda installed, open
   the Start menu, search for **Anaconda Prompt**, and launch it. This is a
   Command Prompt variant with `conda` already on the PATH.

   If Anaconda is not installed, download the **Anaconda3** installer for
   Windows (x86_64) from the official site and run it. Choose **Just Me**
   installation, and leave **Add Anaconda to my PATH environment variable**
   unchecked (the Anaconda Prompt sets up the PATH automatically).
   [Anaconda installers](https://www.anaconda.com/download)

   > **Lightweight alternative — Miniforge.** If you prefer a minimal
   > installer without the Anaconda defaults channel, download the Windows
   > x86_64 Miniforge installer and use **Miniforge Prompt** instead. All
   > commands below are identical.
   > [Miniforge installers](https://github.com/conda-forge/miniforge/releases)

2. **Open the project folder.** Replace the example path with your actual
   project folder.

   ```bat
   conda --version
   cd -d "D:\AgentProjects\CodeProject-demo\FinancialAgent"
   ```
   
3. **Create and activate the project environment.** Run the create command once.
   The last two commands should show Python 3.12.x and a path ending in
   `financial-agent\python.exe`.

   ```bat
   conda create -n financial-agent -c conda-forge python=3.12 pip -y
   conda activate financial-agent
   python --version
   python -c "import sys; print(sys.executable)"
   ```

4. **Install the project and its dependencies.** The project uses `uv` to read
   its pinned dependency list. The commands below install `uv`, export the
   constraints, and install the project in editable mode together with the
   runtime libraries.

   **PowerShell** (preferred — matches the Anaconda terminal in this guide):

   ```powershell
   python -r financial-agent-constraints.txt

   # If meet erro
   ```
# uv lock

uv export --locked --python "$env:CONDA_PREFIX\python.exe" --no-dev --no-emit-project --no-hashes -o "$env:TEMP\financial-agent-constraints.txt"

python -m pip install -c "$env:TEMP\financial-agent-constraints.txt" -e .

   python -m pip check
```
   
**Anaconda Prompt** (Command Prompt variant):
   
   ```bat
python -m pip install uv
   
uv export --locked --python "%CONDA_PREFIX%\python.exe" --no-dev --no-emit-project --no-hashes -o "%TEMP%\financial-agent-constraints.txt"
   
python -m pip install -c "%TEMP%\financial-agent-constraints.txt" -e .
   
   python -m pip check
```

   > **Note:** Once the Conda environment is activated, `uv export` can omit the
   > `--python` flag — it defaults to the active interpreter. The flag is
> included above for explicitness.

   When pip reports `No broken requirements found.`, continue below.

> **Alternative — use the bundled `.venv`.** If you already have a working
> `.venv` folder inside the project, you can skip Conda and run the project
> with `.venv\Scripts\python.exe main.py ...` directly. The Conda path above is
> for users who prefer a single Conda-managed environment.

## macOS

1. **Check for Anaconda or install it.** In **Apple menu → About This Mac**, a
   **Chip** entry such as Apple M1 or M4 means you need the **MacOSX-arm64**
   installer. An Intel **Processor** entry means you need **MacOSX-x86_64**.

   If Anaconda is already installed, open **Terminal** and run
   `conda --version` to confirm. If it is not installed, download the matching
   **Anaconda3** installer from the official site and run it.
   [Anaconda installers](https://www.anaconda.com/download)

   After installation, the installer offers to run `conda init` for your shell.
   Accept it, then open a new Terminal window so the `conda` command is
   available.

   > **Lightweight alternative — Miniforge.** If you prefer a minimal
   > installer without the Anaconda defaults channel, download the matching
   > Miniforge shell installer instead.
   > [Miniforge installers](https://github.com/conda-forge/miniforge/releases)
   >
   > **Apple silicon**
   >
   > ```bash
   > bash "$HOME/Downloads/Miniforge3-MacOSX-arm64.sh"
   > ```
   >
   > **Intel**
   >
   > ```bash
   > bash "$HOME/Downloads/Miniforge3-MacOSX-x86_64.sh"
   > ```

2. **Open the project folder.** Replace the example path with your actual
   project folder. The last command should list the three required files.

   ```bash
   conda --version
   cd "$HOME/AgentProjects/FinancialAgent"
   ls main.py pyproject.toml .env
   ```

3. **Create and activate the project environment.** Run the create command once.
   Check for Python 3.12.x and a path ending in `financial-agent/bin/python`.
   The architecture should match the installer you chose.

   ```bash
   conda create -n financial-agent -c conda-forge python=3.12 pip -y
   conda activate financial-agent
   python --version
   python -c "import platform, sys; print(sys.executable, platform.machine())"
   ```

4. **Install the project and its dependencies.** These commands install `uv`,
   export the pinned dependency versions, and install the project in editable
   mode.

   ```bash
   python -m pip install uv
   uv export --locked --python "$CONDA_PREFIX/bin/python" --no-dev --no-emit-project --no-hashes -o "${TMPDIR:-/tmp}/financial-agent-constraints.txt"
   python -m pip install -c "${TMPDIR:-/tmp}/financial-agent-constraints.txt" -e .
   python -m pip check
   ```

   When pip reports `No broken requirements found.`, continue below.

## Configure the project

The agent reads its configuration from a plain-text `.env` file in the project
root. Create or edit this file and set the following entries. Keep your API key
private and never commit the `.env` file.

```dotenv
# --- LLM configuration (required, Tencent Cloud TokenHub) ---
# Get an API key at https://console.tencentcloud.com/tokenhub/apikey and
# activate the models in the console first (Online Inference).
# Docs: https://www.tencentcloud.com/document/product/1300/80632
TOKENHUB_API_KEY=your-tokenhub-api-key
LLM_MODEL=deepseek/deepseek-flash
LLM_BASE_URL=https://tokenhub.tencentmaas.com/v1

# --- Web search (required for the web_search tool) ---
# Get a free key at https://www.tavily.com/
TAVILY_API_KEY=tvly-your-tavily-api-key

# --- Stock data fallback (recommended) ---
# Used by the Yahoo Finance MCP server when Yahoo rate-limits requests.
# Get a free key at https://www.tiingo.com/
TIINGO_API_KEY=your-tiingo-api-key

# --- Image generation (optional, TokenHub Seedream models) ---
IMAGE_MODEL=seedream-image-v5.0-flash
IMAGE_SIZE_DEFAULT=1280*720
```

Legacy `QWEN_MODEL` / `QWEN_API` / `QWEN_URL` variables are still honored as
a fallback, so older deployments keep working.

| Variable | Purpose | Required? |
| --- | --- | --- |
| `TOKENHUB_API_KEY` | API key for TokenHub; shared by the LLM and image models. | Yes |
| `LLM_MODEL` | Chat model name (OpenAI `/v1/chat/completions` protocol). | Yes |
| `LLM_BASE_URL` | Base URL of the OpenAI-compatible endpoint (TokenHub Guangzhou: `https://tokenhub.tencentmaas.com/v1`). | Yes |
| `TAVILY_API_KEY` | API key for the Tavily web-search tool. | Yes (for `web_search`) |
| `TIINGO_API_KEY` | Fallback stock-data source for the Yahoo Finance MCP server when Yahoo rate-limits. | Recommended |
| `IMAGE_MODEL` | TokenHub Seedream image model: `seedream-image-v5.0-pro` or `seedream-image-v5.0-flash`. | No (only for image generation) |
| `IMAGE_SIZE_DEFAULT` | Default image size. Options: `1024*1024`, `1280*720`, `720*1280`, `1664*928`, or a tier `1K`/`1.5K`/`2K`. | No |

The Yahoo Finance MCP server uses the `yfinance` Python library as its primary
data source (no key required). With `TIINGO_API_KEY` configured, quotes,
history, company info, and the market summary automatically fall back to the
Tiingo API when Yahoo is rate-limited.

## Run the project

Keep the project folder open in your terminal with `financial-agent` active.
The project offers a single-turn mode and an interactive REPL mode.

### Single-turn mode

Run one prompt and exit. This is the fastest way to verify the setup.

```text
python main.py -r "Hello, what can you do?"
```

Add `--debug` to show node-level execution details:

```text
python main.py -r "Search the web for the latest NVIDIA stock news" --debug
```

Use `--conversation NAME` to keep a named conversation's history separate:

```text
python main.py -r "Analyze AAPL company info" --conversation research
```

### Interactive mode

Start a multi-turn REPL session. Type `help` for available commands and `exit`
to end the session.

```text
python main.py --interactive --conversation workshop
```

```text
python main.py -i -c workshop --debug
```

### Default mode (no flags)

Running `python main.py` with no arguments executes a single-turn `"Hello"`
prompt. This is useful for a quick smoke test.

```text
python main.py
```

### Expected startup output

When the agent starts, the logs show:

1. Credential validation results (model, Tavily key, image model).
2. MCP client initialization and tool discovery from the `yahoo_finance` server.
3. The count of native tools and MCP tools loaded.
4. The agent's response to your prompt.

If you see `Credential validation failed`, check your `.env` file. If MCP tool
discovery fails, the Yahoo Finance server subprocess could not start — verify
that `yfinance` is installed and that `python` resolves to the environment's
interpreter.

## Anaconda terminal quick reference

The commands below work in **Anaconda Prompt** (Windows) or **Terminal**
(macOS) after `conda init` has been run for your shell.

| Action | Command |
| --- | --- |
| Check Anaconda version | `conda --version` |
| List all Conda environments | `conda env list` |
| Create a new environment | `conda create -n financial-agent -c conda-forge python=3.12 pip -y` |
| Activate an environment | `conda activate financial-agent` |
| Deactivate the current environment | `conda deactivate` |
| Check the active Python path | `python -c "import sys; print(sys.executable)"` |
| Install a package into the active env | `python -m pip install <package>` |
| Install a package via conda | `conda install -n financial-agent -c conda-forge <package>` |
| Verify installed dependencies | `python -m pip check` |
| Remove an environment | `conda env remove -n financial-agent` |
| Run the project (single turn) | `python main.py -r "your prompt"` |
| Run the project (interactive) | `python main.py -i` |

> **Tip — Anaconda Prompt vs PowerShell.** If you prefer Windows PowerShell,
> run `conda init powershell` once, then restart PowerShell. After that,
> `conda activate` works in PowerShell too. The `.bat` / `cmd` commands in
> this guide are written for **Anaconda Prompt** (Command Prompt variant);
> in PowerShell, replace `%CONDA_PREFIX%` with `$env:CONDA_PREFIX` and
> `%TEMP%` with `$env:TEMP`.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Windows reports that `conda` is unrecognized. | Open **Anaconda Prompt** from the Start menu (not a regular Command Prompt). If you want `conda` in PowerShell or a regular terminal, run `conda init cmd.exe` and `conda init powershell` from Anaconda Prompt, then restart the terminal. |
| Windows prints `%CONDA_PREFIX%` literally instead of expanding it. | This happens in a regular Command Prompt without Conda activation. Use **Anaconda Prompt**, or switch to PowerShell and use `$env:CONDA_PREFIX`. |
| `conda activate` does nothing or prints a warning in PowerShell. | Run `conda init powershell` once from Anaconda Prompt, restart PowerShell, and retry. If execution policy blocks the profile, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| macOS reports `command not found: conda` after installation. | Run `conda init zsh` (or `conda init bash` for bash) from the Anaconda install path, then open a new Terminal window. The default Anaconda path is `$HOME/anaconda3/bin/conda`. |
| `ModuleNotFoundError: No module named 'Financial_Agent'` | The project was not installed in editable mode. Re-run `python -m pip install -e .` from the project root with the environment activated. |
| `uv export --locked` fails with "The lockfile at uv.lock needs to be updated". | The `uv.lock` file is out of sync with `pyproject.toml` (for example, after a dependency was added or changed). Run `uv lock` to regenerate the lockfile, then rerun the `uv export` command. |
| `ModuleNotFoundError: No module named 'yfinance'` | Install it into the active environment: `python -m pip install yfinance` or `conda install -n financial-agent -c conda-forge yfinance`. |
| MCP tool discovery fails or the Yahoo Finance server does not start. | Verify `yfinance` is installed and `python` points to the environment interpreter. Run `python -c "import yfinance; print(yfinance.__version__)"` to confirm. |
| The agent answers but `web_search` returns an API error. | Check that `TAVILY_API_KEY` is set in `.env`. Get a free key at https://www.tavily.com/. |
| The LLM returns HTTP 403 or a quota error. | The model API quota is exhausted. Check your provider dashboard or switch to a model with available quota. |
| `yfinance` returns rate-limit or empty data. | Yahoo Finance may rate-limit requests from some regions. The MCP server still starts and registers tools; data calls return a graceful error message instead of crashing. |
| Solving environment is slow or hangs during `conda create`. | Use `conda create -n financial-agent -c conda-forge python=3.12 pip -y` with the conda-forge channel. If it is still slow, set `conda config --set channel_priority flexible` and retry, or use `python -m pip install` for the dependencies instead of conda. |

## Next steps

After the project runs successfully, see [EXPERIMENT_GUIDE.md](EXPERIMENT_GUIDE.md)
for a complete experiment manual covering standalone tests for MCP, Skills, and
SubAgents, plus end-to-end integration scenarios.

For full project configuration and architecture details, see
[README.md](README.md).
