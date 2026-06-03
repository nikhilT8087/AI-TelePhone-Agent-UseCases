from fastapi import Depends, HTTPException, Header, Request , status
from jose import jwt, JWTError
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import os
from app.services.internal_requests import call_internal_get
from app.services.authorization import check_user_authorization
from typing import Callable
from dotenv import load_dotenv
load_dotenv()



TOKEN_SECRET = os.getenv("TOKEN_SECRET")
SERVICE_SECRET = os.getenv("SERVICE_SECRET")
bearer_scheme = HTTPBearer(auto_error=True)

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)
):
    """
    Validate JWT token and return current user.
    """

    try:

        # Extract token
        token = credentials.credentials

        # JWT Structure Check
        parts = token.split(".")

        if len(parts) != 3:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid JWT structure"
            )

        # Check if internal service request
        is_internal = False

        # Choose secret
        secret = SERVICE_SECRET if is_internal else TOKEN_SECRET

        # Read JWT Header
        try:
            header = jwt.get_unverified_header(token)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid JWT header"
            )

        # Read JWT Claims Without Verification
        try:
            claims = jwt.get_unverified_claims(token)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid JWT claims"
            )

        # Algorithm Debug
        token_alg = header.get("alg")

        # Detect Microsoft/Azure Token
        issuer = claims.get("iss", "")

        if "windows.net" in issuer or token_alg == "RS256":

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=(
                    "You are sending Microsoft/Azure OAuth token "
                    "instead of backend JWT token"
                )
            )

        # Decode JWT
        try:
            decoded = jwt.decode(
                token,
                secret,
                algorithms=["HS256"]
            )

        except JWTError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"JWT Decode Error: {str(e)}"
            )

        # INTERNAL SERVICE
        if is_internal:

            return {
                **decoded,
                "scope": "internal",
                "userType": "internal-service"
            }

        # EXTERNAL USER VALIDATION

        user_id = decoded.get("userId")


        if not user_id:

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: userId missing"
            )

        # Fetch Users

        res = await call_internal_get(
            "/userService/user/newList?pageNo=1&limit=1000"
        )

        if not res.get("status"):

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized"
            )

        users = res.get("data", [])

        matched_user = next(
            (u for u in users if u["id"] == user_id),
            None
        )

        if not matched_user:

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )

        return matched_user

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Authentication failed: {str(e)}"
        )

# --------------------------------------------------------
# Dependency: Permission check for a given module+action
# --------------------------------------------------------
def authorize(permission: str, module_name: str):
    async def dependency(request: Request):
        user = getattr(request.state, "user", None)
        # Block if user not attached in request
        if not user:
            raise HTTPException(status_code=403, detail="User context missing in request")
        
        # Call permission-checking logic (based on role & module)
        auth_result = await check_user_authorization(user, permission, module_name)
        if not auth_result["authorized"]:
            raise HTTPException(status_code=403, detail=auth_result["message"])

        # Attach authorized user info in request.state if needed later
        request.state.auth_user = auth_result["user"]
    return dependency  # Just return the function


def get_authorized_user(permission: str, module_name: str) -> Callable:
    async def wrapper(
        request: Request,
        current_user: dict = Depends(get_current_user),
    ):
        request.state.user = current_user  # Ensures availability before authorize()
        auth_result = await check_user_authorization(current_user, permission, module_name)
        if not auth_result["authorized"]:
            raise HTTPException(status_code=403, detail=auth_result["message"])
        return current_user
    return wrapper
