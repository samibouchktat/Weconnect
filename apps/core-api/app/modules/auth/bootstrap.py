import argparse
import asyncio
import warnings
from getpass import GetPassWarning, getpass

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import create_engine
from app.core.settings import Settings
from app.modules.auth.security import hash_password
from app.modules.users.models import AccountStatus, Role, User
from app.modules.users.schemas import ClientCreate

BOOTSTRAP_LOCK = 38151473012162664


async def bootstrap(payload: ClientCreate) -> bool:
    engine = create_engine(Settings())
    try:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": BOOTSTRAP_LOCK})
            if await db.scalar(select(User.id).where(User.role == Role.ADMIN).limit(1)):
                return False
            if await db.scalar(select(User.id).where(User.email == payload.email)):
                raise SystemExit("L’adresse appartient déjà à un compte.")
            db.add(
                User(
                    email=payload.email,
                    first_name=payload.first_name,
                    last_name=payload.last_name,
                    password_hash=await hash_password(payload.password),
                    role=Role.ADMIN,
                    status=AccountStatus.ACTIVE,
                )
            )
            return True
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Créer le premier administrateur WEConnect.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--first-name", required=True)
    parser.add_argument("--last-name", required=True)
    args = parser.parse_args()
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            password = getpass("Mot de passe (12 caractères minimum) : ")
            confirmation = getpass("Confirmer le mot de passe : ")
        except (GetPassWarning, EOFError, KeyboardInterrupt):
            raise SystemExit("Exécutez l’initialisation dans un terminal interactif.") from None
    if password != confirmation:
        raise SystemExit("Les mots de passe diffèrent.")
    try:
        payload = ClientCreate(
            email=args.email,
            first_name=args.first_name,
            last_name=args.last_name,
            password=password,
        )
    except ValidationError:
        raise SystemExit("Adresse, nom ou mot de passe invalide.") from None
    if asyncio.run(bootstrap(payload)):
        print("Administrateur initial créé.")
    else:
        print("Un administrateur existe déjà.")


if __name__ == "__main__":
    main()
