# Multi-Repository AI Maintainer Controller

This repository acts as the **central coordinator** for an automated AI software maintainer. Running on a schedule via GitHub Actions, it serves as a safety net for your GitHub activity:
1. **Activity Check**: It first checks your global GitHub activity. If you've already made commits today anywhere on GitHub, the workflow **skips automatically**.
2. **Autonomous Maintenance**: If no commits have been made today, it picks a repository from `repos.json`, ingests the codebase context, generates high-quality improvements using OpenAI or Azure OpenAI, verifies changes against automated test suites, and submits a Pull Request with a clean one-liner commit message attributed directly to your profile.

## Architecture

```mermaid
flowchart TD
    subgraph Trigger ["1. Trigger & Activity Gatekeeper"]
        A([🕒 Scheduled Cron / Manual Trigger]) --> B[🔍 check-activity Job]
        B -->|GitHub Search Commits API| C{User committed anywhere<br>on GitHub today?}
        C -- "Yes (Commits > 0)" --> D[🛑 Skip Execution<br><i>User was already active</i>]
        C -- "No (Zero commits)" --> E[🚀 Trigger maintain Job]
    end

    subgraph Coordinator ["2. Coordinator Repository"]
        E --> F[⚙️ ai_maintainer.py]
        F --> G[(📄 repos.json)]
        G -->|random.choice| H[🎲 Select Target Repository]
    end

    subgraph Operations ["3. Sandbox & AI Engine"]
        H --> I[📥 Clone Target Repo via PAT]
        I --> J[👤 Set Git Author Identity]
        J --> K[📂 Scan Files & Build Context<br><i>up to 150 KB budget</i>]
        K --> L[🧠 OpenAI / Azure OpenAI]
        L -->|Structured JSON| M[📝 One-Liner Commit Message<br>+ PR Explanation + Code Diffs]
        M --> N[🔨 Apply Changes to Sandbox]
        N --> O{🧪 Run Test Suites<br><i>pytest / npm / cargo / go</i>}
    end

    subgraph TargetRepo ["4. Target Repository Delivery"]
        O -- "❌ Tests Fail" --> P[🔄 Rollback Backups & Abort]
        O -- "✅ Tests Pass" --> Q[🌿 Create Dedicated Branch]
        Q --> R[💬 Commit with One-Liner Message]
        R --> S[⬆️ Push Branch to Origin]
        S --> T[🎉 Open Pull Request via GitHub API]
    end

    style D fill:#2b2b2b,stroke:#888,stroke-dasharray: 5 5
    style P fill:#4a1515,stroke:#e74c3c
    style T fill:#163d20,stroke:#2ecc71
```

### Workflow Pipeline Breakdown

1. **Global Activity Gatekeeper (`check-activity`)**:
   - Queries the GitHub Search Commits API (`author:<user> committer-date:<today>`) across all public and accessible private repositories.
   - If activity is detected, the run gracefully halts without modifying any repositories or burning LLM tokens.

2. **Target Repository Selection**:
   - Reads `repos.json` and selects a repository randomly via `random.choice()`, allowing multiple executions per day to target different repositories evenly.

3. **Codebase-Aware AI Generation**:
   - Clones the target repository into an isolated sandbox (`temp_clone`) using your GitHub Personal Access Token (PAT).
   - Ingests repository files (up to a 150 KB context window) to give the model full structural awareness across interconnected files.
   - Prompts OpenAI or Azure OpenAI (supporting both API keys and Azure AD token auth) to return strict JSON containing a concise one-liner commit message (max 10 words, avoiding mid-sentence cuts), detailed PR explanation, and file diffs.

4. **Safety Sandbox & Verification**:
   - Creates in-memory backups (`.bak`) of any modified files.
   - Auto-detects and runs available test runners (`pytest`, `npm test`, `cargo test`, `go test`).
   - If tests fail, all files are immediately reverted and execution aborts.

5. **Attribution & Pull Request Creation**:
   - Attributed to your personal GitHub profile via `GIT_COMMIT_AUTHOR_NAME` and `GIT_COMMIT_AUTHOR_EMAIL`.
   - Creates a unique branch (`branches-<random>`), commits with the one-liner message, pushes to origin, and opens a Pull Request with a structured summary via the GitHub REST API.

## Setup Instructions

### 1. Store GitHub Personal Access Token (PAT)
Since the coordinator needs permissions to access, clone, commit, and create pull requests on **other** repositories:
1. Generate a Personal Access Token (PAT) from your GitHub account:
   - Go to **Settings** → **Developer settings** → **Personal access tokens** (classic or fine-grained).
   - Ensure it has permissions to write to code (repositories) and pull requests for the target repositories.
2. Go to your **Coordinator repository** settings page on GitHub.
3. Navigate to **Settings** → **Secrets and variables** → **Actions**.
4. Click **New repository secret**.
5. Set the **Name** to: `PERSONAL_ACCESS_TOKEN`
6. Set the **Value** to your newly generated PAT.
7. Click **Add secret**.

### 2. Store OpenAI API Key
1. In the **Coordinator repository** settings page.
2. Go to **Settings** → **Secrets and variables** → **Actions**.
3. Click **New repository secret**.
4. Set the **Name** to: `OPENAI_API_KEY`
5. Set the **Value** to your OpenAI API key (starts with `sk-...`).
6. Click **Add secret**.

### 2b. Store Azure OpenAI Credentials (Alternative)
If you are using **Azure OpenAI** instead of standard OpenAI:
1. In the **Coordinator repository** settings page, go to **Settings** → **Secrets and variables** → **Actions**.
2. Add the following repository secrets:
   - `AZURE_OPENAI_ENDPOINT`: Your Azure OpenAI endpoint URL (e.g. `https://your-resource.openai.azure.com/`).
   - `AZURE_OPENAI_API_KEY` (Optional): Your Azure OpenAI API key. If omitted, the script automatically attempts token-based authentication using **Azure Active Directory (AAD)** via `DefaultAzureCredential()`.
   - `AZURE_OPENAI_DEPLOYMENT_NAME`: The deployment name of your model (e.g., `gpt-4o-mini`).
   - `AZURE_OPENAI_API_VERSION` (Optional): The API version to target (defaults to `2024-02-15-preview`).

### 3. Configure target repositories in `repos.json`
Specify the target repositories you want the agent to maintain daily in the `repos.json` configuration file:
```json
{
  "repos": [
    "github-username/my-first-repository",
    "github-username/my-second-repository"
  ]
}
```

## Local Development & Testing

### Dry Run (Mock Mode)
If you run the maintainer script locally and do not set `PERSONAL_ACCESS_TOKEN` or `OPENAI_API_KEY`, the script automatically enters **dry-run mode** using a simulated update:
- It will select a file in your local directory.
- It will write a mock modification, run local tests, and display what would be pushed.

Run the maintainer:
```bash
python ai_maintainer.py
```

### Run with API Key
To test with actual API integrations locally, set the environment variables in your terminal:
```bash
# Windows PowerShell
$env:PERSONAL_ACCESS_TOKEN="your_github_pat"
$env:OPENAI_API_KEY="your_openai_api_key"

python ai_maintainer.py
```

## Advanced Customization
You can control the creativity of the AI maintenance proposals by configuring the **temperature** parameter:
- **Environment Variable**: `AI_TEMPERATURE` (e.g. `0.2` for highly consistent refactoring, `0.7` for more creative suggestions). Defaults to `0.2`.
- **GitHub Actions Configuration**: You can set this variable globally for your workflow by going to your repository **Settings** → **Secrets and variables** → **Variables** → **New repository variable**. Name it `AI_TEMPERATURE` and assign a value between `0.0` and `1.0`.

### Custom Commit Attribution
By default, commits are attributed to `github-actions[bot]`. To attribute commits to your own GitHub profile (with your avatar and contribution graph count):
1. In your coordinator repository, go to **Settings** → **Secrets and variables** → **Variables**.
2. Add the following repository variables:
   - `GIT_COMMIT_AUTHOR_NAME`: Your GitHub username (or real name).
   - `GIT_COMMIT_AUTHOR_EMAIL`: The email address associated with your GitHub account (which you use to commit code).
