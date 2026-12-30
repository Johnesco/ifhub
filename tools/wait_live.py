#!/usr/bin/env python3
"""Wait until a push is actually online.

    python tools/wait_live.py <game>...        a game's own site
    python tools/wait_live.py --hub            the hub
    python tools/wait_live.py <game> --hub --timeout 600

A push to GitHub is not a published site: the Pages workflow has to run first. For each
target this waits for the workflow run of the commit the remote branch is at, says
whether it succeeded, and then asks the live address. Exit code 0 when everything named
is live, 1 otherwise.

It reads only: nothing is pushed, re-run or changed.
"""

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import git, output, paths
import build_games

POLL_SECONDS = 10


def deploy_branch(repo_dir: Path) -> str:
    """The remote's default branch, which is the one Pages deploys; else the one checked out."""
    r = subprocess.run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
                       cwd=repo_dir, capture_output=True, text=True)
    name = r.stdout.strip()
    return name.split("/", 1)[1] if r.returncode == 0 and "/" in name else git.current_branch(repo_dir)


def remote_head(repo_dir: Path, branch: str) -> str:
    r = subprocess.run(["git", "ls-remote", "origin", f"refs/heads/{branch}"],
                       cwd=repo_dir, capture_output=True, text=True)
    return r.stdout.split("\t")[0].strip() if r.returncode == 0 else ""


def latest_run(repo: str, sha: str) -> dict | None:
    """The newest workflow run for this commit, or None when GitHub has none yet."""
    r = subprocess.run(
        ["gh", "run", "list", "--repo", f"{paths.GH_ORG}/{repo}", "--commit", sha, "--limit", "1",
         "--json", "status,conclusion,headSha,url"],
        capture_output=True, text=True)
    if r.returncode != 0:
        return None
    runs = json.loads(r.stdout or "[]")
    return runs[0] if runs else None


def answers(url: str) -> bool:
    # a query string nobody else uses, so a cached copy of an older deploy is not what answers
    probe = f"{url}{'&' if '?' in url else '?'}t={int(time.time())}"
    try:
        with urllib.request.urlopen(urllib.request.Request(probe, method="HEAD"), timeout=20) as r:
            return r.status < 400
    except Exception:
        return False


def wait_for(label: str, repo: str, repo_dir: Path, url: str, timeout: int) -> bool:
    if not git.has_remote(repo_dir):
        output.fail(f"{label}: no remote; it has never been published")
        return False
    branch = deploy_branch(repo_dir)
    sha = remote_head(repo_dir, branch)
    if not sha:
        output.fail(f"{label}: the remote has no branch {branch}")
        return False
    if git.current_branch(repo_dir) != branch:
        output.warn(f"{label}: checked out on {git.current_branch(repo_dir)}; checking {branch}, the branch that deploys")
    elif git.ahead_count(repo_dir):
        output.warn(f"{label}: {git.ahead_count(repo_dir)} local commit(s) are not pushed; checking what was pushed")
    deadline = time.time() + timeout
    said_waiting = False
    while True:
        run = latest_run(repo, sha)
        if run and run["status"] == "completed":
            if run["conclusion"] != "success":
                output.fail(f"{label}: deploy of {sha[:7]} ended '{run['conclusion']}': {run['url']}")
                return False
            break
        if time.time() > deadline:
            output.fail(f"{label}: no finished deploy of {sha[:7]} after {timeout}s")
            return False
        if not said_waiting:
            print(f"  {label}: waiting for the deploy of {sha[:7]}...")
            said_waiting = True
        time.sleep(POLL_SECONDS)
    if not answers(url):
        output.fail(f"{label}: deploy of {sha[:7]} succeeded but {url} does not answer")
        return False
    output.ok(f"{label}: {sha[:7]} is live at {url}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Wait for a Pages deploy and check the live address.")
    parser.add_argument("games", nargs="*", metavar="game", help="Game folder name(s)")
    parser.add_argument("--hub", action="store_true", help="Wait for the hub's own deploy")
    parser.add_argument("--timeout", type=int, default=300, help="Seconds to wait per target (default 300)")
    args = parser.parse_args()
    if not args.games and not args.hub:
        parser.error("name a game, or use --hub")

    site = f"https://{paths.GH_ORG.lower()}.github.io"
    dirs = build_games.discover_game_dirs()
    ok = True
    for name in args.games:
        if name not in dirs:
            output.fail(f"{name}: not a game folder under any workspace root")
            ok = False
            continue
        ok = wait_for(name, name, dirs[name], f"{site}/{name}/play.html", args.timeout) and ok
    if args.hub:
        ok = wait_for("hub", paths.HUB_ROOT.name, paths.HUB_ROOT, f"{site}/ifhub/games.json", args.timeout) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
