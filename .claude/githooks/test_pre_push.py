"""Tests for the pre-push hook, run against throwaway repos in a temp folder.
python .claude/githooks/test_pre_push.py"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp(prefix="prepush_test_"))


def run(hooks_dir, list_text):
    """Fresh hooks folder with the given protected-remotes.txt."""
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "pre-push").write_bytes((HOOKS / "pre-push").read_bytes())
    (hooks_dir / "protected-remotes.txt").write_text(list_text, encoding="utf-8")
    return hooks_dir


def git(*args, cwd=None, cfg):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": str(cfg), "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env)


def setup(name, list_text):
    base = tmp / name
    hooks = run(base / "hooks", list_text)
    cfg = base / "gitconfig"
    cfg.write_text(f"[core]\n\thooksPath = {hooks.as_posix()}\n[user]\n\tname = t\n\temail = t@example.com\n"
                   "[init]\n\tdefaultBranch = main\n", encoding="utf-8")
    bare = base / "remotes" / "org" / "repo.git"
    bare.mkdir(parents=True)
    git("init", "-q", "--bare", str(bare), cfg=cfg)
    work = base / "work"
    git("init", "-q", str(work), cfg=cfg)
    git("remote", "add", "origin", bare.as_posix(), cwd=work, cfg=cfg)
    return work, cfg


def commit(work, cfg, n):
    (work / "a.txt").write_text(str(n))
    git("add", ".", cwd=work, cfg=cfg)
    git("commit", "-qm", f"c{n}", cwd=work, cfg=cfg)


results = []
work, cfg = setup("all", "*\n")
commit(work, cfg, 1)
results.append((git("push", "-q", "origin", "main", cwd=work, cfg=cfg).returncode == 0,
                "first push of a new repo is allowed"))
commit(work, cfg, 2)
r = git("push", "-q", "origin", "main", cwd=work, cfg=cfg)
results.append((r.returncode != 0 and "refusing" in r.stderr, "push to main is refused"))
results.append((git("push", "-q", "origin", "HEAD:refs/heads/main", cwd=work, cfg=cfg).returncode != 0,
                "HEAD:refs/heads/main is refused"))
git("checkout", "-qb", "feature", cwd=work, cfg=cfg)
results.append((git("push", "-q", "origin", "feature", cwd=work, cfg=cfg).returncode == 0,
                "push of a feature branch is allowed"))

work, cfg = setup("other", "some-other-org/\n")
commit(work, cfg, 1)
git("push", "-q", "origin", "main", cwd=work, cfg=cfg)
commit(work, cfg, 2)
results.append((git("push", "-q", "origin", "main", cwd=work, cfg=cfg).returncode == 0,
                "a repo not on the list can push to main"))

work, cfg = setup("listed", "org/repo\n")
commit(work, cfg, 1)
git("push", "-q", "origin", "main", cwd=work, cfg=cfg)
commit(work, cfg, 2)
results.append((git("push", "-q", "origin", "main", cwd=work, cfg=cfg).returncode != 0,
                "a remote matching a listed line is protected"))

for ok, name in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
fails = sum(not ok for ok, _ in results)
print(f"\n{len(results) - fails}/{len(results)} passed")
sys.exit(1 if fails else 0)
