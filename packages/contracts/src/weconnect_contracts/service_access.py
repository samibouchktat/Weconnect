from hmac import compare_digest

from pydantic import SecretStr


def trusted_service(authorization: str | None, token: SecretStr | None) -> bool:
    if authorization is None or token is None:
        return False
    scheme, _, supplied = authorization.partition(" ")
    return scheme.lower() == "bearer" and compare_digest(
        supplied.encode(),
        token.get_secret_value().encode(),
    )
