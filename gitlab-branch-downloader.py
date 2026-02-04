#!/usr/bin/env python3

import argparse
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote
import requests
from zipfile import ZipFile

# ---------------------------------------------
# 🔐 PUT YOUR TOKEN HERE
# ---------------------------------------------
GITLAB_TOKEN = "-KZkMC6Wog2U5CDX2MRr"    # <-- replace with your GitLab token
# ---------------------------------------------


def log(msg):
    print(msg, flush=True)


def fail(msg, code=1):
    print(f"ERROR: {msg}", file=sys.stderr, flush=True)
    sys.exit(code)


def get_headers():
    return {"PRIVATE-TOKEN": GITLAB_TOKEN}


def resolve_project_id(base_url, project_path_or_id):
    # If numeric project ID
    if project_path_or_id.isdigit():
        return int(project_path_or_id)

    encoded_path = quote(project_path_or_id, safe='')
    url = f"{base_url}/api/v4/projects/{encoded_path}"

    resp = requests.get(url, headers=get_headers(), timeout=30)
    if resp.status_code == 200:
        return resp.json()["id"]
    fail(f"Cannot resolve project: HTTP {resp.status_code} {resp.text}")


def download_branch_archive(base_url, project_id, branch):
    url = f"{base_url}/api/v4/projects/{project_id}/repository/archive.zip"
    resp = requests.get(
        url,
        headers=get_headers(),
        params={"sha": branch},
        stream=True,
        timeout=120,
    )

    if resp.status_code != 200:
        fail(f"Branch download failed: {resp.status_code} {resp.text}")

    buffer = io.BytesIO()
    for chunk in resp.iter_content(1024 * 1024):
        if chunk:
            buffer.write(chunk)
    return buffer.getvalue()


def safe_extract(zip_bytes, dest):
    with ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        prefix = names[0].split("/")[0] + "/" if names and names[0].endswith("/") else None

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)

            for member in zf.infolist():
                name = member.filename
                if prefix and name.startswith(prefix):
                    name = name[len(prefix):]

                if not name:
                    continue

                target = tmp / name
                target.parent.mkdir(parents=True, exist_ok=True)

                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    with zf.open(member) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)

            # Merge tmp into destination folder
            for item in tmp.iterdir():
                dest_path = dest / item.name
                if item.is_dir():
                    if dest_path.exists():
                        shutil.rmtree(dest_path)
                    shutil.copytree(item, dest_path)
                else:
                    shutil.copy2(item, dest_path)


def main():
    parser = argparse.ArgumentParser(description="GitLab Branch Downloader")
    parser.add_argument("--base-url", default="https://gitlab.com")
    parser.add_argument("--project", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--dest", required=True)
    parser.add_argument("--clean", action="store_true")

    args = parser.parse_args()

    if not GITLAB_TOKEN or "xxxx" in GITLAB_TOKEN:
        fail("Token not set. Update GITLAB_TOKEN in script.")

    dest = Path(args.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    if args.clean:
        for x in dest.iterdir():
            if x.is_file():
                x.unlink()
            else:
                shutil.rmtree(x)

    log("Resolving project ID...")
    project_id = resolve_project_id(args.base_url, args.project)

    log(f"Downloading branch '{args.branch}'...")
    zip_data = download_branch_archive(args.base_url, project_id, args.branch)

    log(f"Extracting into: {dest}")
    safe_extract(zip_data, dest)

    log("✅ Done!")


if __name__ == "__main__":
    main()