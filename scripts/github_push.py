#!/usr/bin/env python3
"""Push the Trophic project to GitHub using the token in .env.

Safety:
  * reads the token from .env (never prints it; redacts it from any output)
  * excludes .env, .setup/, .firecrawl/, __pycache__, *.pyc
  * clones into a temporary directory, so existing remote history is preserved
  * refuses to stage .env
  * sets the required GitHub topics
  * deletes the temporary clone so no token is left in a .git/config
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
TOKEN_KEYS = ["GITHUB_cLASSIC_TOKEN", "GITHUB_TOKEN", "GH_TOKEN", "TOKEN"]
TOPICS = [
    "relate", "relate-neo4j-hackathon", "neo4j", "graph-database",
    "food-web", "cypher", "hackathon", "data-visualization", "resilience",
]


def read_env():
    env = {}
    if not ENV_PATH.exists():
        return env
    for raw in ENV_PATH.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def redact(text, token):
    return text.replace(token, "***") if token else text


def parse_repo_url(url):
    """Accept https://github.com/owner/repo(.git) or git@github.com:owner/repo.git."""
    value = (url or "").strip()
    if value.startswith("git@"):
        path = value.split(":", 1)[1]
    else:
        path = urllib.parse.urlparse(value).path
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) >= 2 and parts[0] and parts[1]:
        return parts[0], parts[1]
    return None, None


def api(method, path, token, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "trophic-push",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        "https://api.github.com" + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode(errors="replace")
        raise RuntimeError(f"GitHub API {method} {path} -> {exc.code}: {body_text[:300]}") from None


def git(*args, cwd):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        ["git", *args], cwd=str(cwd), env=env, capture_output=True, text=True)


def main():
    env = read_env()
    token = next((env[k] for k in TOKEN_KEYS if env.get(k)), None)
    if not token:
        print("No token found in .env (looked for: " + ", ".join(TOKEN_KEYS) + ")")
        return 1

    try:
        _, user = api("GET", "/user", token)
        actor_login, actor_id = user["login"], user["id"]
    except Exception as exc:
        print("Could not authenticate:", redact(str(exc), token))
        return 1

    repo_url = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TROPHIC_REPO_URL")
    if repo_url:
        owner, name = parse_repo_url(repo_url)
        if not owner or not name:
            print("Could not parse repo URL:", repo_url)
            return 1
        try:
            _, repo = api("GET", f"/repos/{owner}/{name}", token)
        except Exception as exc:
            print("Could not read repo:", redact(str(exc), token))
            return 1
    else:
        _, repos = api("GET", "/user/repos?per_page=100&sort=updated", token)
        matches = [r for r in repos if r["name"].lower() == "trophic"]
        if not matches:
            matches = [r for r in repos if r["name"].lower().startswith("trophic")]
        if not matches:
            print(f"No repo named 'Trophic' found for {actor_login}.")
            return 1
        repo = matches[0]
        owner, name = repo["owner"]["login"], repo["name"]
    branch = repo.get("default_branch") or "main"
    print(f"repo:    https://github.com/{owner}/{name}  (branch {branch})")
    print(f"owner:   {owner}")

    empty = False
    try:
        api("GET", f"/repos/{owner}/{name}/commits?per_page=1", token)
    except Exception as exc:
        if "409" in str(exc) or "404" in str(exc):
            empty = True
        else:
            print("Could not read commits:", redact(str(exc), token))
            return 1
    print("remote: ", "empty" if empty else "has commits (history preserved)")

    # topics first, so the README checklist can reflect the result
    topics_ok = False
    try:
        _, current = api("GET", f"/repos/{owner}/{name}/topics", token)
        names = sorted(set(current.get("names", [])) | set(TOPICS))
        api("PUT", f"/repos/{owner}/{name}/topics", token, {"names": names})
        topics_ok = True
        print("topics:  " + ", ".join(names))
    except Exception as exc:
        print("topics:  could not set —", redact(str(exc), token))

    if topics_ok:
        readme = ROOT / "README.md"
        text = readme.read_text()
        text = text.replace(
            "- [ ] Add topics **`relate`** (required) and **`relate-neo4j-hackathon`** (recommended)",
            "- [x] Topics **`relate`** (required) and **`relate-neo4j-hackathon`** (recommended)")
        readme.write_text(text)

    # clone into an ignored temp directory
    tmp = ROOT / ".setup" / "push"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.parent.mkdir(parents=True, exist_ok=True)
    quoted = urllib.parse.quote(token, safe="")
    auth_url = f"https://x-access-token:{quoted}@github.com/{owner}/{name}.git"
    cloned = git("clone", auth_url, str(tmp), cwd=ROOT)
    if cloned.returncode != 0:
        print("clone failed:", redact((cloned.stderr or cloned.stdout).strip()[:400], token))
        return 1

    skip_top = {".git", ".env", ".setup", ".firecrawl", "__pycache__", ".DS_Store"}
    for entry in ROOT.iterdir():
        if entry.name in skip_top:
            continue
        dest = tmp / entry.name
        if entry.is_dir():
            shutil.copytree(
                entry, dest, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
        else:
            shutil.copy2(entry, dest)

    git("config", "user.name", actor_login, cwd=tmp)
    git("config", "user.email",
        f"{actor_id}+{actor_login}@users.noreply.github.com", cwd=tmp)
    git("add", "-A", cwd=tmp)

    staged = git("diff", "--cached", "--name-only", cwd=tmp).stdout.splitlines()
    forbidden = [p for p in staged if p == ".env" or p.startswith(".env.")
                 and p != ".env.example" or p.startswith(".setup/") or p.startswith(".firecrawl/")]
    if forbidden:
        print("refusing to push sensitive paths:", forbidden)
        return 1

    commit = git("commit", "-m", "Trophic: counterfactual food-web resilience on Relate", cwd=tmp)
    if commit.returncode != 0 and "nothing to commit" not in (commit.stdout + commit.stderr):
        print("commit failed:", redact((commit.stderr or commit.stdout).strip()[:400], token))
        return 1

    push = git("push", auth_url, f"HEAD:{branch}", cwd=tmp)
    if push.returncode != 0:
        print("push failed:", redact((push.stderr or push.stdout).strip()[:400], token))
        return 1

    log = git("log", "-1", "--oneline", cwd=tmp).stdout.strip()
    files = len(git("ls-files", cwd=tmp).stdout.splitlines())
    print(f"pushed:  {log}")
    print(f"files:   {files}")
    print(f"url:     https://github.com/{owner}/{name}")

    shutil.rmtree(tmp, ignore_errors=True)
    print("cleaned: temporary clone removed (no token left on disk)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
