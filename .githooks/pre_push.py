import os
import subprocess
import sys
from importlib.util import find_spec


def git_output(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def require_local_commit(sha: str, description: str) -> None:
    result = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"], stderr=subprocess.DEVNULL, check=False
    )
    if result.returncode:
        raise ValueError(f"{description} {sha} is unavailable locally. Fetch the remote history.")


def find_remote_head(remote: str) -> str:
    try:
        output = git_output("ls-remote", "--exit-code", "--", remote, "HEAD")
    except subprocess.CalledProcessError as error:
        if error.returncode == 2:
            raise ValueError("the remote has no default branch with a commit to compare against.") from error
        raise ValueError("could not read the remote default branch.") from error
    remote_head = output.split(b"\t", 1)[0].decode("ascii")
    require_local_commit(remote_head, "remote default branch commit")
    return remote_head


def changed_python_paths(remote: str, first_update: tuple[str, str, str]) -> list[str]:
    updates = [first_update]
    for line in sys.stdin.buffer:
        _, tip, ref, previous = line.split()
        if tip.strip(b"0") and tip != previous:
            updates.append((tip.decode("ascii"), os.fsdecode(ref), previous.decode("ascii")))

    paths = set()
    remote_head = None
    for tip, ref, previous in updates:
        if previous.strip("0"):
            require_local_commit(previous, "remote commit")
            base = previous
        else:
            if remote_head is None:
                remote_head = find_remote_head(remote)
            try:
                base = git_output("merge-base", remote_head, tip).decode("ascii").strip()
            except subprocess.CalledProcessError as error:
                if error.returncode == 1:
                    raise ValueError(
                        f"{ref} has no common ancestor with the remote default branch."
                    ) from error
                raise
        subprocess.run(["git", "diff", "--check", base, tip, "--"], check=True)
        changed = git_output(
            "diff", "--name-only", "-z", "--no-renames", "--diff-filter=AMT", base, tip, "--"
        )
        paths.update(os.fsdecode(path) for path in changed.split(b"\0") if path.endswith(b".py"))
    return sorted(paths)


def main(remote: str, tip: str, ref: str, previous: str) -> int:
    try:
        print("pre-push: checking whitespace in outgoing changes.", flush=True)
        paths = changed_python_paths(remote, (tip, ref, previous))
        if find_spec("ruff") is None:
            raise ValueError("Ruff is missing from .venv. Install requirements-dev.txt.")

        print("pre-push: running Ruff lint.", flush=True)
        test_paths = [path for path in paths if path.startswith("tests/")]
        ruff = [sys.executable, "-m", "ruff"]
        subprocess.run([*ruff, "check", "--", "app", "scripts", "run.py", *test_paths], check=True)

        if paths:
            print("pre-push: checking Ruff formatting for outgoing Python files.", flush=True)
            subprocess.run([*ruff, "format", "--check", "--", *paths], check=True)
    except ValueError as error:
        print(f"pre-push: {error}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        return error.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
