import os
import re
import shlex
import subprocess
import tempfile
import uuid


class OpenSSHTransport:
    """Small password-capable SSH transport using only Python and OpenSSH."""

    def __init__(self, hostname, username, password, port=22):
        if not re.fullmatch(r"[A-Za-z0-9_.:-]+", hostname):
            raise ValueError("Enter a valid router hostname or IP address.")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", username):
            raise ValueError("Enter a valid SSH username.")
        if not 1 <= int(port) <= 65535:
            raise ValueError("SSH port must be between 1 and 65535.")

        self.hostname = hostname
        self.username = username
        self.password = password
        self.port = int(port)

    def _run(self, remote_command, input_data=None):
        askpass_source = (
            "#!/bin/sh\n"
            "printf '%s\\n' \"$ASTERGUI_SSH_PASSWORD\"\n"
        )
        with tempfile.TemporaryDirectory(prefix="astergui-") as temp_dir:
            askpass_path = os.path.join(temp_dir, "askpass")
            with open(askpass_path, "w", encoding="utf-8") as askpass:
                askpass.write(askpass_source)
            os.chmod(askpass_path, 0o700)

            environment = os.environ.copy()
            environment.update({
                "ASTERGUI_SSH_PASSWORD": self.password,
                "SSH_ASKPASS": askpass_path,
                "SSH_ASKPASS_REQUIRE": "force",
            })
            environment.setdefault("DISPLAY", "astergui:0")
            command = [
                "ssh",
                "-p", str(self.port),
                "-o", "ConnectTimeout=5",
                "-o", "NumberOfPasswordPrompts=1",
                "-o", "PreferredAuthentications=password,keyboard-interactive",
                "-o", "PubkeyAuthentication=no",
                "-o", "StrictHostKeyChecking=accept-new",
                f"{self.username}@{self.hostname}",
                remote_command,
            ]
            try:
                result = subprocess.run(
                    command,
                    input=input_data,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=environment,
                    timeout=30,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise RuntimeError(
                    "OpenSSH client not found. Install or enable the system 'ssh' client."
                ) from exc
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("SSH operation timed out.") from exc

        if result.returncode:
            detail = result.stderr.decode("utf-8", errors="replace").strip()
            if not detail:
                detail = result.stdout.decode("utf-8", errors="replace").strip()
            raise RuntimeError(detail or f"SSH command failed with exit status {result.returncode}.")
        return result.stdout

    def read_file(self, path):
        return self._run(f"cat -- {shlex.quote(path)}").decode("utf-8")

    def run(self, remote_command):
        return self._run(remote_command)

    def replace_file(self, path, content, reload_command=None):
        backup_path = path + ".astergui.bak"
        temp_path = f"{path}.astergui.{uuid.uuid4().hex}.tmp"
        script = (
            "set -e; "
            f"cp -p -- {shlex.quote(path)} {shlex.quote(backup_path)}; "
            f"cp -p -- {shlex.quote(path)} {shlex.quote(temp_path)}; "
            f"cat > {shlex.quote(temp_path)}; "
            f"mv -f -- {shlex.quote(temp_path)} {shlex.quote(path)}; "
        )
        if reload_command:
            reload = shlex.quote(reload_command)
            script += (
                f"if output=$(asterisk -rx {reload} 2>&1) && "
                "! printf '%s' \"$output\" | grep -Eiq 'failed|error|unable|no such command'; then "
                "printf '%s\\n' \"$output\"; "
                "else "
                f"cp -p -- {shlex.quote(backup_path)} {shlex.quote(path)}; "
                f"if restore_output=$(asterisk -rx {reload} 2>&1); then "
                "printf 'Reload failed; prior configuration restored. %s\\n' \"$output\" >&2; "
                "else "
                "printf 'Reload and rollback reload failed. %s %s\\n' \"$output\" \"$restore_output\" >&2; "
                "fi; "
                "exit 1; fi"
            )
        self._run(script, content.encode("utf-8"))
