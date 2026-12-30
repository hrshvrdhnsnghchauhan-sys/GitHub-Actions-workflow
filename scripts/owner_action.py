"""Owner-dispatched actions. Read inputs as data, never shell commands."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from scripts import codex_pipeline as c
from scripts.codex_pipeline import OWNER, gh_api, require


def number(value):
    require(re.fullmatch(r"[1-9][0-9]{0,9}", str(value)), "Invalid number")
    return int(value)


def text(value, maximum=4000):
    require(isinstance(value, str) and 0 < len(value.strip()) <= maximum and
            "\0" not in value, "Invalid approved text")
    return value


def queue_entry(repo, issue, policy):
    entries = json.loads((c.ROOT / "cloud-queue.json").read_text())["approved_issues"]
    matches = [x for x in entries if x["repository"] == repo and x["issue_number"] == issue]
    require(len(matches) == 1 and matches[0]["approved"] is True and
            matches[0]["approved_by"] == OWNER and matches[0]["policy_url"] == policy,
            "Missing or stale owner approval in cloud-queue.json")
    entry = matches[0]
    c.validate_target(repo, issue, policy, True, entry["setup_command"], entry["test_command"])
    return entry


def post(path, **fields):
    result = subprocess.run(["gh", "api", path, "--method", "POST", "--input", "-"],
                            input=json.dumps(fields), text=True, capture_output=True, check=True)
    data = json.loads(result.stdout)
    print("GitHub accepted the request:", data["html_url"])


def comments(path):
    # Never assume an empty history if a page was truncated.
    rows = gh_api(path + "?per_page=100")
    require(len(rows) < 100, "Long thread, review manually")
    return rows


def check_pr(root, pr, sha):
    require(c.SHA.fullmatch(sha), "Expected exact PR head SHA")
    current = gh_api(f"{root}/pulls/{pr}")
    require(current["state"] == "open" and current["user"]["login"] == OWNER and
            current["head"]["sha"] == sha, "PR closed, foreign or changed")
    return current


def prepare_action(inputs):
    repo = inputs["repository"]
    issue = number(inputs["number"])
    policy = inputs["policy"]
    require(inputs["approved"] in (True, "true"), "Approval required")
    c.validate_target(repo, issue, policy, True, "", "validation")
    c.allow_external_write(repo)
    root = "repos/" + repo
    meta = gh_api(root)
    require(meta["full_name"] == repo and not meta["private"] and not meta["archived"],
            "Repository moved, private or archived")
    action = inputs["operation"]
    d = json.loads(inputs["details"])
    require(isinstance(d, dict), "Expected JSON object")
    if action == "reply":
        require(set(d) in ({"head", "comment_id", "body"}, {"head", "comment_id", "body", "conversation"}),
                "Expected head, comment_id and body")
        check_pr(root, issue, d["head"])
        comment = number(d["comment_id"])
        reply = text(d["body"])
        if d.get("conversation") is True:
            path = f"{root}/issues/{issue}/comments"
            rows = comments(path)
            require(any(x["id"] == comment and x["user"]["login"] != OWNER
                        and x["user"]["type"] == "User" for x in rows), "Need a human PR comment")
            require(not any(x["id"] > comment and x["user"]["login"] == OWNER
                            for x in rows), "Already responded, continue manually")
            return lambda: post(path, body=reply)
        require("conversation" not in d, "Omit conversation for inline replies")
        thread = f"{root}/pulls/{issue}/comments"
        rows = comments(thread)
        require(any(x["id"] == comment and "in_reply_to_id" not in x and
                    x["user"]["login"] != OWNER and x["user"]["type"] == "User" and
                    x.get("position") is not None for x in rows), "Need current human inline root comment")
        require(not any(x.get("in_reply_to_id") == comment and x["user"]["login"] == OWNER
                        for x in rows), "Already replied, continue manually")
        return lambda: post(f"{thread}/{comment}/replies", body=reply)

    item = gh_api(f"{root}/issues/{issue}")
    require(item["state"] == "open" and not item.get("pull_request") and not item["locked"]
            and all(a["login"] == OWNER for a in item["assignees"]), "Issue unavailable")
    if action == "claim":
        require(set(d) == {"body"} and not item["assignees"], "Need an unassigned issue and exact claim text")
        body = text(d["body"], 500)
        path = f"{root}/issues/{issue}/comments"
        require(not any(x["user"]["login"] == OWNER and x["body"].strip() == body.strip()
                        for x in comments(path)), "Already requested")
        return lambda: post(path, body=body)

    require(action in ("pr", "push"), "Unknown action")
    entry = queue_entry(repo, issue, policy)
    fork = OWNER + "/" + repo.split("/")[1]
    own = gh_api("repos/" + fork)
    require(own["fork"] and own["full_name"] == fork and own["parent"]["full_name"] == repo
            and not own["private"], "Need your public fork of this project")
    branch = f"gsoc-issue-{issue}"
    require(branch != own["default_branch"], "Cannot push to default branch")
    default = meta["default_branch"]
    require(re.fullmatch(r"[A-Za-z0-9_.\-/]+", default) and not default.startswith("-"), "Unsafe default branch")
    previous = gh_api(f"{root}/pulls", "-X", "GET", "-f", "state=all", "-f", f"head={OWNER}:{branch}")
    if action == "pr":
        require(set(d) == {"head", "title", "body", "base"} and not previous, "Unexpected fields or duplicate PR")
        commit = gh_api(f"repos/{fork}/commits/{branch}")
        require(commit["sha"] == d["head"] and c.SHA.fullmatch(d["head"]) and
                gh_api(f"{root}/commits/{default}")["sha"] == d["base"] and
                len(commit["parents"]) == 1 and commit["parents"][0]["sha"] == d["base"] and
                re.search(r"^GSoC-tested-patch: [a-f0-9]{64}$", commit["commit"]["message"], re.M),
                "Need exact reviewed fork commit from a tested push and current upstream base")
        title, body = text(d["title"], 120), text(d["body"])
        require(re.search(r"\bAI\b", body, re.I), "Include accurate AI disclosure per project rules")
        return lambda: post(f"{root}/pulls", head=f"{OWNER}:{branch}", base=default, title=title, body=body)

    require(set(d) in ({"base", "title", "patch_b64", "sha256"},
                       {"base", "title", "patch_b64", "sha256", "pr"}), "Unexpected push fields")
    base = d["base"]
    require(c.SHA.fullmatch(base) and c.DIGEST.fullmatch(d["sha256"]), "Invalid base or digest")
    title = text(d["title"], 120)
    require("\n" not in title and "\r" not in title, "One-line commit title required")
    source = repo
    if "pr" in d:
        current = check_pr(root, number(d["pr"]), base)
        require(current["head"]["repo"]["full_name"] == fork and current["head"]["ref"] == branch,
                "Can only update the approved issue branch")
        source = fork
    else:
        require(not previous and gh_api(f"{root}/commits/{default}")["sha"] == base, "Existing PR or stale base")
    patch = Path("change.patch")
    patch.write_bytes(base64.b64decode(d["patch_b64"], validate=True))
    require(c.patch_digest(patch) == d["sha256"], "Wrong patch bytes")
    plan = dict(repo=source, base=base)
    c.checkout(plan, "patched")
    c.apply("patched", patch)
    c.git("patched", "diff", "--cached", "--check")

    def push():
        c.git("patched", "config", "user.name", OWNER)
        c.git("patched", "config", "user.email", "235242139+" + OWNER + "@users.noreply.github.com")
        c.git("patched", "commit", "-m", title, "-m", "GSoC-tested-patch: " + d["sha256"])
        c.git("patched", "remote", "add", "fork", "https://github.com/" + fork + ".git")
        # New branches must be absent. Updates are fast-forward children of the verified PR tip.
        if "pr" not in d:
            require(not c.git("patched", "ls-remote", "fork", "refs/heads/" + branch,
                              capture=True).strip(), "Branch already exists")
        c.git("patched", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
              "push", "fork", f"HEAD:refs/heads/{branch}")
        print("Pushed", c.git("patched", "rev-parse", "HEAD", capture=True).strip())

    if os.environ.get("GSOC_PHASE") == "check":
        c.checkout(plan, "baseline")
        results = [c.test_container(folder, entry["setup_command"], entry["test_command"],
                                    folder + ".log") for folder in ("baseline", "patched")]
        print("Baseline and patched exit codes:", results)
        require(0 <= results[0] < 124 and results[1] == 0, "Testing failed")
    return push


def main(phase):
    c.check_actor()
    require(phase in ("check", "write") and os.environ["GITHUB_RUN_ATTEMPT"] == "1" and
            os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch", "Only a fresh owner dispatch")
    require(os.environ.get("GH_TOKEN"), "Missing credential for this phase")
    if phase == "write":
        require(gh_api("user")["login"] == OWNER, "Token owner mismatch")
    os.environ["GSOC_PHASE"] = phase
    inputs = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["inputs"]
    require(gh_api(f"repos/{c.CONTROLLER}/commits/main")["sha"] == os.environ["GITHUB_SHA"],
            "Controller changed. Recheck the queue and dispatch a fresh approval.")
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        operation = prepare_action(inputs)
        if phase == "write":
            operation()
        else:
            print("Preflight passed, no external writes")
        os.chdir(c.ROOT)


if __name__ == "__main__":
    main(sys.argv[1])
