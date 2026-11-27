from openleadscore.core.errors import BlockedError, NotFoundError, PipelineError, TransientError


def test_error_carries_code_and_detail() -> None:
    error = TransientError("timeout", "https://shop.example/ timeout")
    assert isinstance(error, PipelineError)
    assert (error.code, error.detail) == ("timeout", "https://shop.example/ timeout")
    assert str(error) == "timeout: https://shop.example/ timeout"


def test_error_without_detail() -> None:
    assert str(NotFoundError("dns")) == "dns"
    assert BlockedError("blocked").detail is None


def test_stop_errors() -> None:
    from openleadscore.core.errors import AuthError, ModelNotFoundError, QuotaError, StopRunError

    assert all(
        issubclass(kind, StopRunError) for kind in (AuthError, QuotaError, ModelNotFoundError)
    )
