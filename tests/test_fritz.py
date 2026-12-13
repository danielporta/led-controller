"""FRITZ!Box login: challenge-response examples from AVM's AHA documentation."""

from led_controller.fritz import login_response


def test_pbkdf2_response():
    challenge = "2$10000$5A1711$2000$5A1722"
    assert login_response(challenge, "1example!") == (
        "5A1722$1798a1672bca7c6463d6b245f82b53703b0f50813401b03e4045a5861e689adb"
    )


def test_md5_response():
    assert login_response("1234567z", "äbc") == "1234567z-9e224a41eeefa284df7bb0f26c2913e2"
