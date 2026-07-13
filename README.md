# Multi-Repository AI Maintainer Controller

This repository acts as the **coordinator** for an automated AI software maintainer. Running on a daily schedule via GitHub Actions, it selects a repository from a target list (`repos.json`), clones it using a GitHub Personal Access Token (PAT), proposes a code quality improvement (using OpenAI), executes that repository's test suites, and submits a Pull Request back to the target repository.

## Architecture

```mermaid
flowchart TD
    subgraph Coordinator ["Coordinator Repository"]
        A([🕒 Daily Cron Schedule]) --> B[⚙️ ai_maintainer.py]
        B --> |Reads| C[(📄 repos.json)]
    end
    
    subgraph Operations ["Automated Maintenance Workflow"]
        C --> D[📥 Clone Target Repository]
        D --> E[🔍 Scan Target Files & Pick Candidate]
        E --> F[🧠 OpenAI/Azure AI Processing]
        F --> G[🔨 Apply Code Changes Locally]
        G --> H{🧪 Run Test Suites}
    end
    
    subgraph TargetRepo ["Target Repository"]
        H -- "✅ Tests Pass" --> I[🚀 Push Branch]
        I --> J[🎉 Create Pull Request]
        H -- "❌ Tests Fail" --> K[🛑 Abort/Revert]
    end
```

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
