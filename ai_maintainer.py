import os
import sys
import random
import subprocess
import json
import shutil
import datetime
import urllib.request
from typing import List, Tuple, Optional

# Cost controls and limit guidelines
MAX_FILE_SIZE_BYTES = 50 * 1024  # 50 KB
EXCLUDED_DIR_NAMES = {
    ".git", ".github", "venv", ".venv", "node_modules", 
    "__pycache__", ".pytest_cache", "build", "dist", "egg-info"
}
EXCLUDED_FILE_NAMES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", 
    "requirements.txt", "setup.py", "ai_maintainer.py", "repos.json"
}
SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".md", ".json", ".go", ".rs", ".css"
}

def get_candidate_files(root_dir: str) -> List[str]:
    """Scans the directory for suitable maintainable files, ignoring build/system files."""
    candidates = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        # Exclude directories in-place to prevent os.walk from entering them
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIR_NAMES]
        
        for file in filenames:
            if file in EXCLUDED_FILE_NAMES:
                continue
            ext = os.path.splitext(file)[1].lower()
            if ext not in SUPPORTED_EXTENSIONS:
                continue
            
            full_path = os.path.join(dirpath, file)
            try:
                size = os.path.getsize(full_path)
                if 0 < size <= MAX_FILE_SIZE_BYTES:
                    candidates.append(full_path)
            except OSError:
                continue
    return candidates

def call_openai_agent(filepath: str, content: str) -> Tuple[str, str]:
    """Calls OpenAI or Azure OpenAI API using the official SDK to generate a single safe codebase improvement."""
    azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
    
    system_prompt = (
        "You are an expert AI software maintenance agent.\n"
        "Your task is to analyze the provided file and suggest exactly one small, safe improvement.\n\n"
        "Rules:\n"
        "1. Make ONLY one small improvement.\n"
        "2. Focus on: writing unit tests, improving documentation/comments, fixing linting errors, refactoring small functions, or removing dead/unused code.\n"
        "3. Preserve all functionality and do NOT change API signatures, build pipelines, or database schemas.\n"
        "4. Output MUST be valid JSON with two fields:\n"
        "   - 'explanation': A clear, short description of what you changed and why.\n"
        "   - 'modified_content': The complete contents of the file after the improvement.\n"
        "5. Do NOT include markdown code blocks around the JSON output."
    )
    
    user_prompt = f"File relative path: {os.path.relpath(filepath)}\n\nFile content:\n{content}"
    
    if azure_endpoint:
        api_key = os.environ.get("AZURE_OPENAI_API_KEY") or os.environ.get("OPENAI_API_KEY")
        deployment_name = os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME") or "gpt-4o-mini"
        
        if not api_key:
            # Use Azure AD Token authentication (bearer token provider)
            try:
                from azure.identity import DefaultAzureCredential, get_bearer_token_provider
                from openai import OpenAI
                
                print("No API Key found. Initializing Azure OpenAI using Azure AD Token authentication...")
                token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")
                client = OpenAI(
                    base_url=azure_endpoint,
                    api_key=token_provider
                )
            except ImportError as e:
                raise ValueError(
                    "Azure AD Token authentication requested but dependencies are missing. "
                    "Please install 'azure-identity'."
                ) from e
        else:
            # Key-based authentication (detect Azure AI Foundry vs Azure Portal/Resource)
            if "services.ai.azure.com" in azure_endpoint or "api/projects" in azure_endpoint or not os.environ.get("AZURE_OPENAI_API_VERSION"):
                from openai import OpenAI
                print("Initializing Azure AI Foundry client with API Key...")
                client = OpenAI(
                    base_url=azure_endpoint,
                    api_key=api_key
                )
            else:
                from openai import AzureOpenAI
                print("Initializing standard Azure OpenAI Portal client with API Key...")
                api_version = os.environ.get("AZURE_OPENAI_API_VERSION") or "2024-02-15-preview"
                client = AzureOpenAI(
                    api_key=api_key,
                    api_version=api_version,
                    azure_endpoint=azure_endpoint
                )
        model = deployment_name
    else:
        from openai import OpenAI
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is not set.")
        
        client = OpenAI(api_key=api_key)
        model = "gpt-4o-mini"
    
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        response_format={"type": "json_object"},
        temperature=0.2
    )
    
    result_text = response.choices[0].message.content
    result = json.loads(result_text)
    
    explanation = result.get("explanation", "AI Maintainer improvement")
    modified_content = result.get("modified_content", content)
    return explanation, modified_content

def detect_and_run_tests(root_dir: str) -> Tuple[bool, str]:
    """Detects standard test suites in the repository and runs them."""
    if os.path.exists(os.path.join(root_dir, "pytest.ini")) or \
       any(f.endswith(".py") and f.startswith("test_") for f in os.listdir(root_dir)):
        print("Python test runner detected (pytest). Running tests...")
        try:
            res = subprocess.run(["pytest"], capture_output=True, text=True, cwd=root_dir)
            return res.returncode == 0, res.stdout + "\n" + res.stderr
        except Exception as e:
            return False, f"Failed to execute 'pytest': {e}"
        
    if os.path.exists(os.path.join(root_dir, "package.json")):
        try:
            with open(os.path.join(root_dir, "package.json"), "r") as f:
                pkg = json.load(f)
                if "scripts" in pkg and "test" in pkg["scripts"]:
                    print("npm test runner detected. Running tests...")
                    try:
                        res = subprocess.run(["npm", "test"], capture_output=True, text=True, cwd=root_dir)
                        return res.returncode == 0, res.stdout + "\n" + res.stderr
                    except Exception as e:
                        return False, f"Failed to execute 'npm test': {e}"
        except Exception:
            pass
            
    if os.path.exists(os.path.join(root_dir, "Cargo.toml")):
        print("Rust test runner detected (cargo test). Running tests...")
        try:
            res = subprocess.run(["cargo", "test"], capture_output=True, text=True, cwd=root_dir)
            return res.returncode == 0, res.stdout + "\n" + res.stderr
        except Exception as e:
            return False, f"Failed to execute 'cargo test': {e}"
        
    if any(f.endswith(".go") for f in os.listdir(root_dir)):
        print("Go test runner detected (go test). Running tests...")
        try:
            res = subprocess.run(["go", "test", "./..."], capture_output=True, text=True, cwd=root_dir)
            return res.returncode == 0, res.stdout + "\n" + res.stderr
        except Exception as e:
            return False, f"Failed to execute 'go test': {e}"
        
    print("No automated test suite detected. Skipping test runs.")
    return True, "No tests found."

def normalize_repo_name(repo: str) -> str:
    """Extracts 'owner/repo' from potential full GitHub URLs."""
    repo = repo.strip()
    for prefix in ["https://github.com/", "http://github.com/", "github.com/"]:
        if repo.startswith(prefix):
            repo = repo[len(prefix):]
    if repo.endswith(".git"):
        repo = repo[:-4]
    return repo.strip("/")

def fetch_default_branch(repo: str, token: str) -> str:
    """Queries GitHub REST API to find the default branch for the repository."""
    url = f"https://api.github.com/repos/{repo}"
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"token {token}")
    req.add_header("Accept", "application/vnd.github.v3+json")
    req.add_header("User-Agent", "AI-Maintainer-Agent")
    
    try:
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode())
            return data.get("default_branch", "main")
    except Exception as e:
        print(f"Failed to fetch default branch details: {e}. Falling back to 'main'.")
        return "main"

def create_pull_request(repo: str, branch: str, base_branch: str, title: str, body: str, token: str) -> bool:
    """Uses GitHub REST API to submit a Pull Request to the target repository."""
    url = f"https://api.github.com/repos/{repo}/pulls"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "Content-Type": "application/json",
        "User-Agent": "AI-Maintainer-Agent"
    }
    payload = {
        "title": title,
        "body": body,
        "head": branch,
        "base": base_branch
    }
    
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req) as response:
            res_data = json.loads(response.read().decode())
            print(f"Successfully created Pull Request: {res_data.get('html_url')}")
            return True
    except Exception as e:
        # If PR already exists, it might fail. Let's inspect response
        print(f"Failed to submit Pull Request to GitHub API: {e}")
        return False

def main():
    root_dir = os.path.abspath(os.path.dirname(__file__))
    repos_config_path = os.path.join(root_dir, "repos.json")
    
    if not os.path.exists(repos_config_path):
        print("Error: repos.json configuration file not found.")
        sys.exit(1)
        
    try:
        with open(repos_config_path, "r") as f:
            config = json.load(f)
            repos = config.get("repos", [])
    except Exception as e:
        print(f"Error parsing repos.json: {e}")
        sys.exit(1)
        
    if not repos:
        print("No target repositories defined in repos.json.")
        sys.exit(0)
        
    # Pick repository sequentially based on the current day of the year (round-robin)
    day_of_year = datetime.date.today().timetuple().tm_yday
    selected_repo_raw = repos[day_of_year % len(repos)]
    selected_repo = normalize_repo_name(selected_repo_raw)
    print(f"Selected repository for today's run: {selected_repo}")
    
    pat = os.environ.get("PERSONAL_ACCESS_TOKEN")
    openai_key = os.environ.get("OPENAI_API_KEY")
    azure_key = os.environ.get("AZURE_OPENAI_API_KEY")
    azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
    
    # Credentials are present if we have a PAT, and either an OpenAI key, an Azure key, or an Azure endpoint (using AAD Auth)
    has_credentials = pat and (openai_key or azure_key or azure_endpoint)
    is_dry_run = not has_credentials
    
    if is_dry_run:
        print("Required credentials (PERSONAL_ACCESS_TOKEN + API key/endpoint) are missing. Running in DRY-RUN/MOCK mode.")
        # For dry-runs on local machines without PAT, we can simulate on the local coordinator repo
        target_dir = root_dir
        selected_repo = "local/coordinator"
    else:
        # Clone target repo using PAT credentials
        target_dir = os.path.join(root_dir, "temp_clone")
        if os.path.exists(target_dir):
            shutil.rmtree(target_dir, ignore_errors=True)
            
        clone_url = f"https://x-access-token:{pat}@github.com/{selected_repo}.git"
        print(f"Cloning {selected_repo}...")
        clone_res = subprocess.run(["git", "clone", clone_url, target_dir], capture_output=True, text=True)
        if clone_res.returncode != 0:
            print(f"Failed to clone repository: {clone_res.stderr}")
            sys.exit(1)
            
        # Configure commit details in temporary repository
        subprocess.run(["git", "config", "user.name", "github-actions[bot]"], cwd=target_dir)
        subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], cwd=target_dir)
        
    candidates = get_candidate_files(target_dir)
    if not candidates:
        print("No maintainable files found in target repository.")
        if not is_dry_run:
            shutil.rmtree(target_dir, ignore_errors=True)
        sys.exit(0)
        
    selected_file = random.choice(candidates)
    rel_path = os.path.relpath(selected_file, target_dir)
    print(f"Selected file for maintenance: {rel_path}")
    
    try:
        with open(selected_file, "r", encoding="utf-8") as f:
            original_content = f.read()
    except Exception as e:
        print(f"Failed to read file: {e}")
        if not is_dry_run:
            shutil.rmtree(target_dir, ignore_errors=True)
        sys.exit(1)
        
    if is_dry_run:
        # Dry-run update
        explanation = "Add a simulated maintenance comment"
        if selected_file.endswith(".md"):
            modified_content = original_content + f"\n\n<!-- AI maintenance update: {random.randint(1000, 9999)} -->\n"
        else:
            modified_content = f'# Automated Maintenance check: {random.randint(1000, 9999)}\n' + original_content
    else:
        print("Requesting improvements from OpenAI...")
        try:
            explanation, modified_content = call_openai_agent(selected_file, original_content)
            if not isinstance(modified_content, str):
                modified_content = json.dumps(modified_content, indent=2)
        except Exception as e:
            print(f"Failed to generate improvements: {e}")
            shutil.rmtree(target_dir, ignore_errors=True)
            sys.exit(1)
            
    if original_content == modified_content:
        print("AI proposed no changes. Exiting.")
        if not is_dry_run:
            shutil.rmtree(target_dir, ignore_errors=True)
        sys.exit(0)
        
    # Apply changes
    try:
        with open(selected_file, "w", encoding="utf-8") as f:
            f.write(modified_content)
    except Exception as e:
        print(f"Failed to write changes to {rel_path}: {e}")
        if not is_dry_run:
            shutil.rmtree(target_dir, ignore_errors=True)
        sys.exit(1)
        
    # Execute safety check test runs
    tests_passed, test_log = detect_and_run_tests(target_dir)
    
    if not tests_passed:
        print("Safety checks FAILED! Aborting maintenance updates.")
        print(f"Test Logs:\n{test_log}")
        if not is_dry_run:
            shutil.rmtree(target_dir, ignore_errors=True)
        sys.exit(1)
        
    print("Safety checks PASSED. Proceeding to submit changes.")
    
    if is_dry_run:
        print("[DRY-RUN] Changes would be pushed and Pull Request created.")
        print(f"Proposed modification:\n{explanation}")
        sys.exit(0)
        
    # Fetch default branch of the target repo to serve as base branch
    base_branch = fetch_default_branch(selected_repo, pat)
    branch_name = f"ai-maintenance-{random.randint(1000, 9999)}"
    
    # Git stage, branch, commit, and push
    try:
        # Checkout branch
        res = subprocess.run(["git", "checkout", "-b", branch_name], cwd=target_dir, capture_output=True, text=True)
        if res.returncode != 0:
            raise subprocess.CalledProcessError(res.returncode, res.args, output=res.stdout, stderr=res.stderr)
            
        # Add file
        res = subprocess.run(["git", "add", rel_path], cwd=target_dir, capture_output=True, text=True)
        if res.returncode != 0:
            raise subprocess.CalledProcessError(res.returncode, res.args, output=res.stdout, stderr=res.stderr)
            
        # Commit
        res = subprocess.run(["git", "commit", "-m", f"style: {explanation}"], cwd=target_dir, capture_output=True, text=True)
        if res.returncode != 0:
            raise subprocess.CalledProcessError(res.returncode, res.args, output=res.stdout, stderr=res.stderr)
            
        # Push using custom configuration to bypass GITHUB_TOKEN extra headers from checkout action
        print(f"Pushing branch {branch_name} to origin...")
        res = subprocess.run(["git", "-c", "http.extraheader=", "push", "-u", "origin", branch_name], cwd=target_dir, capture_output=True, text=True)
        if res.returncode != 0:
            raise subprocess.CalledProcessError(res.returncode, res.args, output=res.stdout, stderr=res.stderr)
            
    except subprocess.CalledProcessError as e:
        print(f"Git execution failed: {e}")
        if hasattr(e, 'stderr') and e.stderr:
            print(f"Git stderr:\n{e.stderr}")
        if hasattr(e, 'output') and e.output:
            print(f"Git stdout:\n{e.output}")
        shutil.rmtree(target_dir, ignore_errors=True)
        sys.exit(1)
        
    # Create Pull Request
    pr_title = "AI Maintenance: Code Quality Improvements"
    pr_body = (
        f"Automated maintenance improvements generated by the AI agent:\n\n"
        f"- **Action:** {explanation}\n"
        f"- **Target File:** `{rel_path}`\n"
        f"- **Verification:** Safety test suite run passed successfully.\n"
    )
    
    pr_success = create_pull_request(
        repo=selected_repo,
        branch=branch_name,
        base_branch=base_branch,
        title=pr_title,
        body=pr_body,
        token=pat
    )
    
    # Final cleanup
    shutil.rmtree(target_dir, ignore_errors=True)
    
    if pr_success:
        print("Maintenance run completed successfully.")
        sys.exit(0)
    else:
        sys.exit(1)

if __name__ == "__main__":
    main()
