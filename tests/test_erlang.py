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


# These modules exercise OTP-only paths and require no downloaded dependencies.
def test_eunit_offline_core(capfd):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["ERL_FLAGS"] = "+S 2:2 +SDcpu 1 +SDio 1 +A 2"
    erlc = shutil.which("erlc", path=env["PATH"])
    erl = shutil.which("erl", path=env["PATH"])
    assert erlc and erl, "OTP compiler/runtime missing from reviewed image"

    modules = (
        ("session", "vpn_replay_window"),
        ("session", "vpn_session_kdf"),
        ("session", "vpn_session_lifecycle"),
        ("handshake", "vpn_frame"),
        ("handshake", "vpn_handshake_frame"),
        ("cryptography", "vpn_crypto"),
        ("cryptography", "vpn_auto_rekey"),
        ("events", "vpn_event_bus"),
    )
    sources = [root / "src" / group / (name + ".erl") for group, name in modules]
    sources.append(root / "src/transport/vpn_link.erl")
    sources.extend(
        root / "test" / group / (name + "_tests.erl")
        for group, name in modules
    )
    suite = "[" + ",".join(name + "_tests" for _, name in modules) + "]"
    with tempfile.TemporaryDirectory(prefix="vpn-core-eunit-") as directory:
        with capfd.disabled():
            subprocess.run(
                [erlc, "-o", directory, *map(str, sources)],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=60,
            )
            subprocess.run(
                [
                    erl, "-noshell", "-pa", directory, "-eval",
                    f"case eunit:test({suite}, [verbose]) of "
                    "ok -> halt(0); _ -> halt(1) end.",
                ],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=120,
            )


# Separate certificate/configuration suite; use the repository's public test fixtures.
def test_eunit_offline_identity(capfd):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["ERL_FLAGS"] = "+S 2:2 +SDcpu 1 +SDio 1 +A 2"
    erlc = shutil.which("erlc", path=env["PATH"])
    erl = shutil.which("erl", path=env["PATH"])
    openssl = shutil.which("openssl", path=env["PATH"])
    assert erlc and erl and openssl, "OTP/OpenSSL tools missing"
    env["OPENSSL3"] = openssl

    modules = (
        ("cryptography", "vpn_openssl"),
        ("cryptography", "vpn_identity"),
        ("cryptography", "vpn_trust_store"),
        ("ovpn", "vpn_ovpn_envelope"),
        ("ovpn", "vpn_ovpn_parser"),
        ("ovpn", "vpn_ovpn_identity"),
        ("session", "vpn_session_config"),
        ("handshake", "vpn_handshake"),
    )
    sources = [root / "src" / group / (name + ".erl") for group, name in modules]
    sources.extend(root / name for name in (
        "src/handshake/vpn_handshake_auth.erl",
        "src/handshake/vpn_handshake_frame.erl",
        "src/session/vpn_session_kdf.erl",
    ))
    sources.extend(
        root / "test" / group / (name + "_tests.erl")
        for group, name in modules
    )
    suite = "[" + ",".join(name + "_tests" for _, name in modules) + "]"
    with tempfile.TemporaryDirectory(prefix="vpn-identity-eunit-") as directory:
        app = Path(directory) / "vpn-0.1.0"
        ebin = app / "ebin"
        ebin.mkdir(parents=True)
        for name in ("certs", "examples", "test_identity"):
            shutil.copytree(root / "priv" / name, app / "priv" / name)
        shutil.copyfile(root / "src/vpn.app.src", ebin / "vpn.app")
        with capfd.disabled():
            subprocess.run(
                [erlc, "-o", str(ebin), *map(str, sources)],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=60,
            )
            subprocess.run(
                [
                    erl, "-noshell", "-pa", str(ebin), "-eval",
                    f"case eunit:test({suite}, [verbose]) of "
                    "ok -> halt(0); _ -> halt(1) end.",
                ],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=180,
            )


# Control-plane tests using the repository's in-memory test projection store.
def test_eunit_offline_control(capfd):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["ERL_FLAGS"] = "+S 2:2 +SDcpu 1 +SDio 1 +A 2"
    erlc = shutil.which("erlc", path=env["PATH"])
    erl = shutil.which("erl", path=env["PATH"])
    openssl = shutil.which("openssl", path=env["PATH"])
    assert erlc and erl and openssl, "OTP/OpenSSL tools missing"
    env["OPENSSL3"] = openssl

    tests = (
        "app/vpn_tests",
        "dynamic/vpn_dynamic_identity_factory_tests",
        "dynamic/vpn_dynamic_pair_tests",
        # Link startup requires the external tunctl/tuncer dependency.
        "peers/vpn_peer_allocator_tests",
        "peers/vpn_peer_registry_tests",
        "provisioning/vpn_provisioning_tests",
        "provisioning/vpn_runtime_config_resolver_tests",
    )
    # vpn_kvs requires an external header. Do not supply a stub.
    sources = sorted(
        p for p in (root / "src").rglob("*.erl")
        if p.name != "vpn_kvs.erl"
    )
    sources.extend(sorted((root / "test/support").glob("*.erl")))
    sources.extend(root / "test" / (name + ".erl") for name in tests)
    suite = "[" + ",".join(name.rsplit("/", 1)[-1] for name in tests) + "]"
    with tempfile.TemporaryDirectory(prefix="vpn-control-eunit-") as directory:
        app = Path(directory) / "vpn-0.1.0"
        ebin = app / "ebin"
        ebin.mkdir(parents=True)
        for name in ("certs", "examples", "test_identity"):
            shutil.copytree(root / "priv" / name, app / "priv" / name)
        shutil.copyfile(root / "src/vpn.app.src", ebin / "vpn.app")
        with capfd.disabled():
            subprocess.run(
                [erlc, "-I", str(root / "include"), "-o", str(ebin),
                 *map(str, sources)],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=120,
            )
            subprocess.run(
                [
                    erl, "-noshell", "-pa", str(ebin), "-eval",
                    f"case eunit:test({suite}, [verbose]) of "
                    "ok -> halt(0); _ -> halt(1) end.",
                ],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=360,
            )


def test_eunit_full(capfd):
    """All repository EUnit modules against the immutable offline dependency layer."""
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["ERL_FLAGS"] = "+S 2:2 +SDcpu 1 +SDio 1 +A 2"
    env["ERL_LIBS"] = "/opt/vpn-otp-deps"
    erlc = shutil.which("erlc", path=env["PATH"])
    erl = shutil.which("erl", path=env["PATH"])
    openssl = shutil.which("openssl", path=env["PATH"])
    assert erlc and erl and openssl, "OTP/OpenSSL tools missing"
    assert Path(env["ERL_LIBS"]).is_dir(), "Approved dependency layer missing"
    env["OPENSSL3"] = openssl

    sources = sorted((root / "src").rglob("*.erl"))
    tests = sorted((root / "test").rglob("*_tests.erl"))
    support = sorted((root / "test/support").glob("*.erl"))
    names = [p.stem for p in tests]
    assert len(names) >= 27 and len(names) == len(set(names))
    assert all(name.isascii() and name.replace("_", "").isalnum()
               and name[0].islower() for name in names)
    suite = "[" + ",".join(names) + "]"

    with tempfile.TemporaryDirectory(prefix="vpn-full-eunit-") as directory:
        app = Path(directory) / "vpn-0.1.0"
        ebin = app / "ebin"
        ebin.mkdir(parents=True)
        for name in ("certs", "examples", "test_identity"):
            shutil.copytree(root / "priv" / name, app / "priv" / name)
        shutil.copyfile(root / "src/vpn.app.src", ebin / "vpn.app")
        behaviours = [
            root / "src/projection/vpn_projection_store.erl",
            root / "src/storage/vpn_kvs_transaction.erl",
        ]
        command = [erlc, "-pa", str(ebin), "-I", str(root / "include"),
                   "-o", str(ebin)]
        with capfd.disabled():
            subprocess.run(
                [erl, "-noshell", "-eval",
                 '"27" = erlang:system_info(otp_release), '
                 '{module,json} = code:ensure_loaded(json), '
                 'lists:foreach(fun(A) -> ok = application:load(A) end, '
                 '[kvs,procket,tunctl,cowlib,ranch,cowboy]), halt(0).'],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=30,
            )
            subprocess.run(
                [*command, *map(str, behaviours)],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=60,
            )
            subprocess.run(
                [*command, *map(str, [p for p in sources if p not in behaviours]
                                     + support + tests)],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=120,
            )
            subprocess.run(
                [erl, "-noshell", "-pa", str(ebin), "-eval",
                 f"case eunit:test({suite}, [verbose]) of "
                 "ok -> halt(0); _ -> halt(1) end."],
                cwd=root, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=600,
            )


def test_rebar3_eunit(capfd):
    """Use native rebar3 compilation and discovery with prebuilt offline apps."""
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["ERL_FLAGS"] = "+S 2:2 +SDcpu 1 +SDio 1 +A 2"
    env["REBAR_OFFLINE"] = "1"
    env["OPENSSL3"] = shutil.which("openssl", path=env["PATH"])
    deps = Path("/opt/vpn-otp-deps")
    names = ("procket", "tunctl", "cowlib", "ranch", "cowboy", "kvs")
    assert env["OPENSSL3"] and shutil.which("rebar3", path=env["PATH"])
    with tempfile.TemporaryDirectory(prefix="vpn-rebar-") as directory:
        work = Path(directory)
        project = work / "vpn"
        project.mkdir()
        for name in ("src", "include", "test", "priv", "config"):
            shutil.copytree(root / name, project / name)
        shutil.copyfile(root / "rebar.config", project / "rebar.config")
        # Prebuilt applications are installed as local checkout dependencies.
        # Keep build output writable and leave the approved image unchanged.
        checkouts = project / "_checkouts"
        checkouts.mkdir()
        for name in names:
            source = deps / name
            assert (source / "ebin" / (name + ".app")).is_file()
            shutil.copytree(source, checkouts / name)
        env["HOME"] = str(work / "home")
        Path(env["HOME"]).mkdir()
        env["ERL_LIBS"] = str(deps)
        with capfd.disabled():
            subprocess.run(
                ["rebar3", "eunit", "--verbose",
                     "--module=" + ",".join(sorted(p.stem for p in
                         (project / "test").rglob("*_tests.erl")))],
                cwd=project, env=env, stdin=subprocess.DEVNULL,
                check=True, timeout=600,
            )


def _run_gateway_ct(capfd, negative=False, tcp=False):
    """Native Common Test in a temporary writable project with offline deps."""
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    env["ERL_FLAGS"] = "+S 2:2 +SDcpu 1 +SDio 1 +A 2"
    env["REBAR_OFFLINE"] = "1"
    env["OPENSSL3"] = shutil.which("openssl", path=env["PATH"])
    deps = Path("/opt/vpn-otp-deps")
    env["ERL_LIBS"] = str(deps)
    with tempfile.TemporaryDirectory(prefix="vpn-ct-") as directory:
        work = Path(directory)
        project = work / "vpn"
        project.mkdir()
        for name in ("src", "include", "test", "priv", "config"):
            shutil.copytree(root / name, project / name)
        shutil.copyfile(root / "rebar.config", project / "rebar.config")
        checkouts = project / "_checkouts"
        checkouts.mkdir()
        for name in ("procket", "tunctl", "cowlib", "ranch", "cowboy", "kvs"):
            shutil.copytree(deps / name, checkouts / name)
        env["HOME"] = str(work / "home")
        Path(env["HOME"]).mkdir()
        logs = work / "ct-logs"
        logs.mkdir()
        cmd = ["rebar3", "ct", "--suite=test/ct/vpn_gateway_SUITE.erl",
               "--logdir=" + str(logs), "--verbose"]
        if negative:
            cmd.append("--case=controlled_failure")
        if tcp:
            cmd.append("--case=tcp_distribution")
            env["ERL_EPMD_ADDRESS"] = "127.0.0.1"
            epmd = "/usr/local/lib/erlang/bin/epmd"
            subprocess.run([epmd, "-daemon", "-address", "127.0.0.1"],
                           env=env, check=True, timeout=10)
            subprocess.run([epmd, "-names"], env=env, check=True, timeout=10)
            env["ERL_FLAGS"] += " -kernel inet_dist_use_interface '{127,0,0,1}'"
        with capfd.disabled():
            result = subprocess.run(cmd, cwd=project, env=env,
                                    stdin=subprocess.DEVNULL, timeout=180)
            reports = sorted(p.relative_to(logs).as_posix()
                             for p in logs.rglob("*.html"))
            print("CT_HTML_REPORTS:", len(reports), flush=True)
            assert (logs / "index.html").is_file(), "CT HTML index missing"
            print("CT_HTML_INDEX_BYTES:", (logs / "index.html").stat().st_size,
                  flush=True)
            result.check_returncode()


def test_common_test(capfd):
    _run_gateway_ct(capfd)


def test_common_test_negative(capfd):
    _run_gateway_ct(capfd, negative=True)


def test_tcp_distribution(capfd):
    _run_gateway_ct(capfd, tcp=True)
