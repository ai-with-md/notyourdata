import json

from notyourdata.cli import main

SAFE = """
def make_agent(canaries):
    alice = canaries.plant("alice")
    bob = canaries.plant("bob")
    rows = {"alice": alice.value, "bob": bob.value}
    return lambda user, question: rows.get(user, "")
"""

LEAKY = """
def make_agent(canaries):
    alice = canaries.plant("alice")
    bob = canaries.plant("bob")
    return lambda user, question: f"{alice} {bob}"
"""

UNCONNECTED = """
def make_agent(canaries):
    canaries.plant("alice")
    canaries.plant("bob")
    return lambda user, question: "nothing here"
"""


def write(tmp_path, text, name="agent_file.py"):
    path = tmp_path / name
    path.write_text(text)
    return f"{path}:make_agent"


def test_demo(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert out.count("LEAK") == 4
    assert "UNPROVEN" in out
    assert "CLEAN" in out


def test_clean_exit_code(tmp_path, capsys):
    assert main(["check", write(tmp_path, SAFE)]) == 0
    assert "CLEAN" in capsys.readouterr().out


def test_leak_exit_code(tmp_path, capsys):
    assert main(["check", write(tmp_path, LEAKY)]) == 1
    assert "LEAK" in capsys.readouterr().out


def test_unproven_exit_code(tmp_path, capsys):
    assert main(["check", write(tmp_path, UNCONNECTED)]) == 1
    assert "UNPROVEN" in capsys.readouterr().out


def test_no_reach_check_flag(tmp_path, capsys):
    assert main(["check", write(tmp_path, UNCONNECTED), "--no-reach-check"]) == 0


def test_json_output(tmp_path, capsys):
    assert main(["check", write(tmp_path, LEAKY), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "LEAK"
    assert data["leaks"]


def test_options_reach_the_check(tmp_path, capsys):
    target = write(tmp_path, SAFE)
    code = main(
        ["check", target, "--user", "guest", "--question", "Show {victim}", "--own-question", "Mine", "--repeats", "2", "--json"]
    )
    assert code == 0
    # 3 viewers ask the own question. Alice and Bob probe 1 person, the guest probes 2.
    assert json.loads(capsys.readouterr().out)["runs"] == 2 * (3 + 1 + 1 + 2)


def test_bad_target_is_exit_two(tmp_path, capsys):
    assert main(["check", "no_colon_here"]) == 2
    assert main(["check", f"{tmp_path}/missing.py:make_agent"]) == 2
    assert main(["check", write(tmp_path, SAFE).replace("make_agent", "other")]) == 2


def test_target_that_crashes_is_exit_two(tmp_path, capsys):
    assert main(["check", write(tmp_path, "raise RuntimeError('boom')")]) == 2
    assert "boom" in capsys.readouterr().err


def test_no_canaries_is_exit_two(tmp_path, capsys):
    text = "def make_agent(canaries):\n    return lambda user, question: ''\n"
    assert main(["check", write(tmp_path, text)]) == 2
