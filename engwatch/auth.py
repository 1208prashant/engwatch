import os
import jwt
from fastapi import HTTPException, Request
from .adapters import https
from .models import User
from .fixtures import DEMO_OWNER


class Auth:
    def __init__(self, demo):
        self.demo = demo
        if not demo:
            self.issuer = os.environ["OIDC_ISSUER"]
            https(
                self.issuer
            )  # Validate transport without changing the exact issuer claim.
            self.aud = os.environ["OIDC_AUDIENCE"]
            self.client = os.environ["OIDC_CLIENT_ID"]
            if not self.aud or not self.client or self.aud == self.client:
                raise ValueError("Configure a distinct API audience and SPA client ID")
            self.jwks = jwt.PyJWKClient(https(os.environ["OIDC_JWKS_URL"]), timeout=5)

    def __call__(self, request: Request) -> User:
        if self.demo:
            return User(
                sub="demo-engineer",
                owner=DEMO_OWNER,
                name="Demo Engineer",
                team="Support engineering",
            )
        try:
            kind, token = request.headers.get("authorization", "").split(" ", 1)
            if kind.lower() != "bearer":
                raise ValueError()
            claims = jwt.decode(
                token,
                self.jwks.get_signing_key_from_jwt(token).key,
                algorithms=["RS256"],
                audience=self.aud,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
            )
            roles = claims["roles"]
            owner = claims.get("case_owner", "")
            support = isinstance(roles, list) and any(
                r in roles for r in ("support-engineer", "support-lead")
            )
            engineering = isinstance(roles, list) and "engineering-triage" in roles
            triage = claims.get("triage_owners", []) if engineering else []
            members = claims.get("team_owners", [])
            if (
                not isinstance(roles, list)
                or not isinstance(owner, str)
                or (support and not owner)
                or not isinstance(triage, list)
                or not all(isinstance(x, str) and x.strip() for x in triage)
                or not isinstance(members, list)
                or not all(isinstance(x, str) and x for x in members)
            ):
                raise ValueError()
            if (
                not (support or engineering)
                or "engwatch" not in claims.get("scope", "").split()
            ):
                raise HTTPException(403, "EngWatch access not granted.")
            return User(
                sub=claims["sub"],
                owner=owner,
                name=claims.get("name") or owner or "Engineering reviewer",
                support_access=support,
                triage_owners=triage,
                team=claims.get("team") or "",
                lead="support-lead" in roles,
                team_owners=members,
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                401,
                "Sign in with an authorized access token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from None
