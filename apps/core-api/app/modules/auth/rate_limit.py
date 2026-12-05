from fastapi import HTTPException, Request
from redis.exceptions import RedisError

from app.modules.auth.security import digest_token

WINDOW = 60


async def limit_credentials(request: Request, account: str, category: str = "login") -> None:
    redis = request.app.state.resources.redis
    peer = request.client.host if request.client else "unavailable"
    peer_key = f"weconnect:auth:{category}:peer:{digest_token(peer)}"
    account_key = f"weconnect:auth:{category}:account:{digest_token(account)}"
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(peer_key).expire(peer_key, WINDOW, nx=True)
            pipe.incr(account_key).expire(account_key, WINDOW, nx=True)
            peer_count, _, account_count, _ = await pipe.execute()
    except RedisError:
        raise HTTPException(503, "Vérification des accès temporairement indisponible.") from None
    if peer_count > 120 or account_count > 10:
        raise HTTPException(
            429, "Trop de tentatives. Réessayez dans une minute.", headers={"Retry-After": "60"}
        )
