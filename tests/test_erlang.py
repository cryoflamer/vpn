"""Temporary offline EUnit launcher for the Gateway Runner PoC (#132)."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def test_eunit(capfd):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["ERL_FLAGS"] = "+S 2:2 +SDcpu 1 +SDio 1 +A 2"
    erlc = shutil.which("erlc", path=env["PATH"])
    erl = shutil.which("erl", path=env["PATH"])
    assert erlc and erl, "OTP compiler/runtime missing from reviewed image"

    with tempfile.TemporaryDirectory(prefix="vpn-eunit-") as directory:
        with capfd.disabled():
            subprocess.run(
                [
                    erlc, "-o", directory,
                    str(root / "src/session/vpn_replay_window.erl"),
                    str(root / "test/session/vpn_replay_window_tests.erl"),
                ],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=60,
            )
            subprocess.run(
                [
                    erl, "-noshell", "-pa", directory, "-eval",
                    'case eunit:test(vpn_replay_window_tests, [verbose]) of '
                    'ok -> halt(0); _ -> halt(1) end.',
                ],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=60,
            )
