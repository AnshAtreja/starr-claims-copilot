"""The live link on AWS: one server in Mumbai (docs/deployment/aws.md).

    python infra/aws/live.py create       make or change what stack.yaml describes
    python infra/aws/live.py secrets      copy the owner's keys from .env to AWS (the owner runs it)
    python infra/aws/live.py deploy       build this folder and switch the server to it
    python infra/aws/live.py replace      a new server, with the same data and address
    python infra/aws/live.py run status   a command of ./starr on the server: status, logs, backup
    python infra/aws/live.py shell        a session on the server, for example to add a person

On a laptop every call names one AWS profile, so no other account can be changed by accident. A push
to main runs `deploy` on GitHub, where the job has signed in before (.github/workflows/ci.yml).
"""

import argparse
import base64
import io
import json
import os
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
from dotenv import dotenv_values

STACK, ROLE, FOLDER = "starr-live", "starr-live-setup", "/starr/live"
REGION = ["--region", "ap-south-1"]
ON_GITHUB = "GITHUB_ACTIONS" in os.environ
ACCOUNT = REGION if ON_GITHUB else ["--profile", "personal/ansh", *REGION]
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OWNERS = ("GEMINI_API_KEY", "CORE_SOAP_USERNAME", "CORE_SOAP_PASSWORD")
RUNNING = ("Pending", "InProgress", "Delayed")
STDIN = "file:///dev/stdin"


def aws(*command: str, given: str | None = None, role: dict[str, str] | None = None) -> Any:
    """What the AWS CLI answers. `given` is the value of the option that says STDIN: a secret never
    stands on a command line, where other programs could read it. `role` is from `deployer`: its
    keys are used instead of the profile's."""
    done = subprocess.run(["aws", *command, *(REGION if role else ACCOUNT), "--output", "json"],
                          input=given, env=role, capture_output=True, text=True)  # fmt: skip
    if done.returncode:
        sys.exit(done.stderr.strip())
    return json.loads(done.stdout) if done.stdout.strip() else None


def deployer() -> dict[str, str]:
    """An hour in the role that deploys (DeployRole in stack.yaml), as environment variables. The
    owner's sign-in may do everything itself, but AWS's services refuse it when they act for it.
    A job on GitHub is in that role from the start."""
    if ON_GITHUB:
        return dict(os.environ)
    role = ("--role-arn", outputs()["DeployRole"], "--role-session-name", "deploy")
    keys = aws("sts", "assume-role", *role)["Credentials"]
    return os.environ | {
        "AWS_ACCESS_KEY_ID": keys["AccessKeyId"],
        "AWS_SECRET_ACCESS_KEY": keys["SecretAccessKey"],
        "AWS_SESSION_TOKEN": keys["SessionToken"],
    }


def outputs() -> dict[str, str]:
    stack = aws("cloudformation", "describe-stacks", "--stack-name", STACK)["Stacks"][0]
    return {output["OutputKey"]: output["OutputValue"] for output in stack["Outputs"]}


def put_secret(name: str, value: str) -> None:
    aws("ssm", "put-parameter", "--name", f"{FOLDER}/{name}", "--type", "SecureString",
        "--overwrite", "--value", STDIN, given=value)  # fmt: skip


def setup_role() -> str:
    """The role CloudFormation works with, for this stack alone. It may only touch the kinds of
    things that the stack consists of (setup-role.json)."""
    account = aws("sts", "get-caller-identity")["Account"]
    stack = f"arn:aws:cloudformation:ap-south-1:{account}:stack/{STACK}/*"
    trust = {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"Service": "cloudformation.amazonaws.com"},
        "Action": "sts:AssumeRole", "Condition": {"ArnLike": {"aws:SourceArn": stack}},
    }]}  # fmt: skip
    new = ROLE not in aws("iam", "list-roles", "--query", "Roles[].RoleName")
    if new:
        aws("iam", "create-role", "--role-name", ROLE, "--assume-role-policy-document", STDIN,
            given=json.dumps(trust))  # fmt: skip
    aws("iam", "put-role-policy", "--role-name", ROLE, "--policy-name", "what-the-stack-has",
        "--policy-document", f"file://{HERE / 'setup-role.json'}")  # fmt: skip
    if new:
        time.sleep(15)  # until every part of AWS knows the new role
    return f"arn:aws:iam::{account}:role/{ROLE}"


def create(alert_email: str | None) -> None:
    known = aws("ssm", "get-parameters-by-path", "--path", FOLDER)["Parameters"]
    if not any(parameter["Name"].endswith("/database_password") for parameter in known):
        put_secret("database_password", secrets.token_hex(24))  # nobody ever sees it
    # Without the option the address stays as it is; an empty one takes the budget away.
    email = [] if alert_email is None else ["--parameter-overrides", f"AlertEmail={alert_email}"]
    subprocess.run(
        ["aws", "cloudformation", "deploy", "--stack-name", STACK, *ACCOUNT, *email,
         "--template-file", str(HERE / "stack.yaml"), "--role-arn", setup_role(),
         "--capabilities", "CAPABILITY_IAM",
         "--no-fail-on-empty-changeset"], check=True,
    )  # fmt: skip
    aws("cloudformation", "update-termination-protection", "--enable-termination-protection",
        "--stack-name", STACK)  # fmt: skip
    print("the address: https://" + outputs()["HostName"])


def copy_secrets() -> None:
    """Only names are printed. The values go from .env to Parameter Store and nowhere else."""
    values = dotenv_values(ROOT / ".env")
    for name in OWNERS:
        if value := values.get(name):
            put_secret(name.lower(), value)
        print(f"{name}: {'copied' if value else 'empty in .env, so not copied'}")
    on_server("/usr/local/sbin/starr-secrets; [ ! -e /opt/starr/current ] ||"
              " /opt/starr/current/starr restart")  # fmt: skip


def deploy() -> None:
    made, version = outputs(), datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    app, web = f"{made['AppImage']}:{version}", f"{made['WebImage']}:{version}"
    for dockerfile, image in (("app.Dockerfile", app), ("web.Dockerfile", web)):
        subprocess.run(
            ["docker", "build", "--quiet", "--platform", "linux/arm64", "--tag", image,
             "--provenance=false",  # one entry in the registry for each version, not three
             "--file", f"infra/{dockerfile}", "."], check=True, cwd=ROOT, stdout=subprocess.DEVNULL,
        )  # fmt: skip
    push([app, web])
    # Only the names go; what was built stays, so the next build is quick.
    subprocess.run(["docker", "image", "rm", app, web], check=True, stdout=subprocess.DEVNULL)
    folder = f"/opt/starr/{version}"
    parcel = base64.b64encode(pack(app, web, made["HostName"])).decode()
    on_server(f"mkdir -p {folder} && echo {parcel} | base64 -d | tar -xz -C {folder}"
              f" && sh {folder}/switch.sh")  # fmt: skip
    wait_for(f"https://{made['HostName']}/healthz")


def replace() -> None:
    """For a newer system, or when a server is broken. The data disk and the address move over."""
    old = outputs()["ServerId"]
    server = aws("ec2", "describe-instances", "--instance-ids", old)["Reservations"][0][
        "Instances"
    ][0]
    if server["ImageId"] in (HERE / "stack.yaml").read_text():
        sys.exit("First name another image in stack.yaml: only that makes another server.")
    aws("ec2", "stop-instances", "--instance-ids", old)  # so the database closes its files
    aws("ec2", "wait", "instance-stopped", "--instance-ids", old)
    named = ("--stack-name", STACK, "--logical-resource-id", "Data")
    disk = aws("cloudformation", "describe-stack-resource", *named)["StackResourceDetail"]
    aws("ec2", "detach-volume", "--volume-id", disk["PhysicalResourceId"])
    create(None)
    deploy()


def wait_for(url: str) -> None:
    """The first time, the web server needs some seconds to get its certificate."""
    for _ in range(40):
        with suppress(httpx2.HTTPError):
            if httpx2.get(url, timeout=10, trust_env=False).status_code == 200:
                print(url, "answers")
                return
        time.sleep(3)
    sys.exit(f"{url} does not answer")


def pack(app: str, web: str, host: str) -> bytes:
    """What the server needs beside the images: the Compose file, the scripts and the settings."""
    settings = (HERE / "live.env").read_text()
    settings += f"\nAPP_IMAGE={app}\nWEB_IMAGE={web}\n"
    settings += f"SITE_ADDRESS={host}\nPUBLIC_BASE_URL=https://{host}\n"
    files = [ROOT / "infra" / name for name in ("compose.yaml", "starr", "nightly.sh", "backup.sh")]
    parcel = io.BytesIO()
    with tarfile.open(fileobj=parcel, mode="w:gz") as tar:
        for path in (*files, HERE / "switch.sh"):
            tar.add(path, path.name, filter=as_root)
        entry = tarfile.TarInfo("settings.env")
        entry.size = len(settings.encode())
        tar.addfile(entry, io.BytesIO(settings.encode()))
    return parcel.getvalue()


def as_root(entry: tarfile.TarInfo) -> tarfile.TarInfo:
    entry.uid = entry.gid = 0
    entry.uname = entry.gname = "root"
    return entry


def push(images: list[str]) -> None:
    """With a login of its own that is thrown away, so nothing is left in the owner's Docker."""
    where = ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]
    here = subprocess.run(where, capture_output=True, text=True, check=True).stdout.strip()
    password = subprocess.run(["aws", "ecr", "get-login-password", *REGION], env=deployer(),
                              capture_output=True, text=True, check=True).stdout  # fmt: skip
    login = tempfile.mkdtemp()
    docker = ["docker", "--config", login, "--host", here]
    try:
        subprocess.run([*docker, "login", "--username", "AWS", "--password-stdin",
                        images[0].split("/")[0]], input=password, text=True, check=True,
                       capture_output=True)  # fmt: skip
        for image in images:
            subprocess.run(
                [*docker, "push", "--quiet", image], check=True, stdout=subprocess.DEVNULL
            )
            print("pushed", image.split("/", 1)[1])
    finally:
        shutil.rmtree(login)


def on_server(script: str) -> None:
    """Runs a script on the server as root through Systems Manager, and prints what it says."""
    server, role = outputs()["ServerId"], deployer()
    sent = aws("ssm", "send-command", "--document-name", "AWS-RunShellScript", "--instance-ids",
               server, "--parameters", STDIN, role=role,
               given=json.dumps({"commands": [script], "executionTimeout": ["1200"]}))  # fmt: skip
    which = ("--command-id", sent["Command"]["CommandId"], "--instance-id", server)
    time.sleep(2)
    while (result := aws("ssm", "get-command-invocation", *which, role=role))["Status"] in RUNNING:
        time.sleep(2)
    print((result["StandardOutputContent"] + result["StandardErrorContent"]).strip())
    if result["Status"] != "Success":
        sys.exit(f"on the server: {result['Status']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    create_ = commands.add_parser("create", help="make or change the AWS resources")
    create_.add_argument("--alert-email", help="gets a mail when the month costs too much")
    commands.add_parser("secrets", help="copy the owner's keys from .env to AWS")
    commands.add_parser("deploy", help="build, and switch the server to the new version")
    commands.add_parser("replace", help="a new server, with the same data and address")
    run = commands.add_parser("run", help="a command of ./starr on the server")
    run.add_argument("words", nargs="+")
    commands.add_parser("shell", help="a session on the server")
    args = parser.parse_args()
    match args.command:
        case "create":
            create(args.alert_email)
        case "secrets":
            copy_secrets()
        case "deploy":
            deploy()
        case "replace":
            replace()
        case "run":
            on_server(" ".join(["/opt/starr/current/starr", *args.words]))
        case "shell":
            os.execvp("aws", ["aws", "ssm", "start-session", *ACCOUNT, "--target",
                              outputs()["ServerId"]])  # fmt: skip


if __name__ == "__main__":
    main()
