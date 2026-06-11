from py_args_autocomplete.context import build_request


def test_plain_words_pass_through():
    req = build_request(["python", "x.py", "--input", "in1"], 3, "bash")
    assert req.words == ["python", "x.py", "--input", "in1"]
    assert req.cur == "in1"
    assert req.prev == "--input"


def test_cursor_past_end_materializes_empty_word():
    req = build_request(["python", "x.py", "--input"], 3, "bash")
    assert req.cur == ""
    assert req.prev == "--input"


def test_bash_equals_refusion_partial_value():
    # bash splits `--mode=fa` into ['--mode', '=', 'fa'] with cursor on 'fa'
    req = build_request(["x", "--mode", "=", "fa"], 3, "bash")
    assert req.words == ["x", "--mode=fa"]
    assert req.cur == "--mode=fa"


def test_bash_equals_refusion_cursor_on_equals():
    # `--mode=` with cursor right after '=': cursor word is '='
    req = build_request(["x", "--mode", "="], 2, "bash")
    assert req.words == ["x", "--mode="]
    assert req.cur == "--mode="


def test_bash_equals_refusion_used_arg_earlier_in_line():
    req = build_request(["x", "--mode", "=", "fast", "--other"], 4, "bash")
    assert req.words == ["x", "--mode=fast", "--other"]
    assert req.cur == "--other"


def test_zsh_words_not_refused():
    req = build_request(["x", "--mode=fa"], 1, "zsh")
    assert req.words == ["x", "--mode=fa"]
    assert req.cur == "--mode=fa"


def test_equals_not_fused_for_non_option_words():
    req = build_request(["x", "a", "=", "b"], 3, "bash")
    assert req.words == ["x", "a", "=", "b"]
