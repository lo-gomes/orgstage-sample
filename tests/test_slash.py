def test_the_slash_is_settled():
    with open("service/app.py") as f:
        assert "/healthz/" in f.read()
