"""
认证相关API - 用于 vue-vben-admin 前端登录认证
"""
import jwt
import time
from typing import Optional
from fastapi import APIRouter, HTTPException, Request, Response, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

router = APIRouter(prefix="/api", tags=["认证"])

# JWT 配置
JWT_SECRET = "REDACTED"
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE = 7200  # 2小时
REFRESH_TOKEN_EXPIRE = 604800  # 7天

# 模拟用户数据
MOCK_USERS = [
    {
        "id": 0,
        "password": "123456",
        "realName": "Vben",
        "roles": ["super"],
        "username": "vben",
        "homePath": "/dashboard/overview",
        "avatar": "https://unpkg.com/@vbenjs/static-source@0.1.7/source/avatar-v1.webp"
    },
    {
        "id": 1,
        "password": "123456",
        "realName": "Admin",
        "roles": ["admin"],
        "username": "admin",
        "homePath": "/dashboard/overview",
        "avatar": "https://unpkg.com/@vbenjs/static-source@0.1.7/source/avatar-v1.webp"
    },
    {
        "id": 2,
        "password": "123456",
        "realName": "Jack",
        "roles": ["user"],
        "username": "jack",
        "homePath": "/dashboard/overview",
        "avatar": "https://unpkg.com/@vbenjs/static-source@0.1.7/source/avatar-v1.webp"
    },
]

# 权限码
MOCK_CODES = {
    "vben": ["AC_100100", "AC_100110", "AC_100120", "AC_100010"],
    "admin": ["AC_100010", "AC_100020", "AC_100030"],
    "jack": ["AC_1000001", "AC_1000002"],
}

# 存储刷新令牌（简单实现，生产环境应使用Redis等）
# 格式: {username: {"token": str, "exp": int}}
refresh_tokens = {}

security = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: dict
    error: Optional[str] = None


def create_access_token(user: dict) -> str:
    """创建访问令牌"""
    payload = {
        "id": user["id"],
        "username": user["username"],
        "realName": user["realName"],
        "roles": user["roles"],
        "exp": int(time.time()) + ACCESS_TOKEN_EXPIRE,
        "iat": int(time.time()),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    return token


def create_refresh_token(user: dict) -> str:
    """创建刷新令牌"""
    payload = {
        "id": user["id"],
        "username": user["username"],
        "exp": int(time.time()) + REFRESH_TOKEN_EXPIRE,
        "iat": int(time.time()),
        "type": "refresh"
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    # 清理过期的刷新令牌
    now = int(time.time())
    expired_users = [u for u, v in refresh_tokens.items() if isinstance(v, dict) and v.get("exp", 0) < now]
    for u in expired_users:
        del refresh_tokens[u]
    refresh_tokens[user["username"]] = {"token": token, "exp": int(time.time()) + REFRESH_TOKEN_EXPIRE}
    return token


def verify_token(token: str) -> Optional[dict]:
    """验证令牌"""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Optional[dict]:
    """获取当前用户"""
    if not credentials:
        return None
    token = credentials.credentials
    payload = verify_token(token)
    if not payload:
        return None
    # 查找用户
    for user in MOCK_USERS:
        if user["username"] == payload.get("username"):
            return user
    return None


@router.post("/auth/login")
async def login(request: LoginRequest, response: Response):
    """登录接口"""
    try:
        username = request.username
        password = request.password
        
        if not username or not password:
            raise HTTPException(status_code=400, detail="用户名和密码不能为空")
        
        # 查找用户
        user = None
        for u in MOCK_USERS:
            if u["username"] == username and u["password"] == password:
                user = u
                break
        
        if not user:
            return {
                "code": -1,
                "message": "用户名或密码错误",
                "data": None,
                "error": "用户名或密码错误"
            }
        
        # 生成令牌
        access_token = create_access_token(user)
        refresh_token = create_refresh_token(user)
        
        # 设置刷新令牌到Cookie
        response.set_cookie(
            key="refreshToken",
            value=refresh_token,
            httponly=True,
            max_age=REFRESH_TOKEN_EXPIRE,
            samesite="lax"
        )
        
        # 返回用户信息和访问令牌
        user_data = {
            "id": user["id"],
            "username": user["username"],
            "realName": user["realName"],
            "roles": user["roles"],
            "homePath": user.get("homePath", "/dashboard/overview"),
            "avatar": user.get("avatar", ""),
            "accessToken": access_token,
        }
        
        return {
            "code": 0,
            "message": "ok",
            "data": user_data,
            "error": None
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "code": 500,
            "message": f"Internal Server Error: {str(e)}",
            "data": None,
            "error": str(e)
        }


@router.post("/auth/refresh")
async def refresh_token(request: Request, response: Response):
    """刷新访问令牌"""
    # 从Cookie获取刷新令牌
    refresh_token_value = request.cookies.get("refreshToken")
    
    if not refresh_token_value:
        return {
            "code": -1,
            "message": "刷新令牌不存在",
            "data": None,
            "error": "Unauthorized"
        }
    
    # 验证刷新令牌
    payload = verify_token(refresh_token_value)
    if not payload or payload.get("type") != "refresh":
        response.delete_cookie("refreshToken")
        return {
            "code": -1,
            "message": "刷新令牌无效或已过期",
            "data": None,
            "error": "Unauthorized"
        }
    
    # 查找用户
    username = payload.get("username")
    user = None
    for u in MOCK_USERS:
        if u["username"] == username:
            user = u
            break
    
    if not user:
        return {
            "code": -1,
            "message": "用户不存在",
            "data": None,
            "error": "Unauthorized"
        }
    
    # 生成新的访问令牌
    new_access_token = create_access_token(user)
    
    return {
        "code": 0,
        "message": "ok",
        "data": new_access_token,
        "error": None,
        "status": 0
    }


@router.post("/auth/logout")
async def logout(response: Response, credentials: HTTPAuthorizationCredentials = Depends(security)):
    """退出登录"""
    # 清除刷新令牌Cookie
    response.delete_cookie("refreshToken")
    
    if credentials:
        payload = verify_token(credentials.credentials)
        if payload:
            username = payload.get("username")
            if username in refresh_tokens:
                del refresh_tokens[username]
    
    return {
        "code": 0,
        "message": "ok",
        "data": None,
        "error": None
    }


@router.get("/auth/codes")
async def get_codes(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """获取用户权限码"""
    if not credentials:
        return {
            "code": -1,
            "message": "未授权",
            "data": [],
            "error": "Unauthorized"
        }
    
    payload = verify_token(credentials.credentials)
    if not payload:
        return {
            "code": -1,
            "message": "令牌无效",
            "data": [],
            "error": "Unauthorized"
        }
    
    username = payload.get("username", "")
    codes = MOCK_CODES.get(username, [])
    
    return {
        "code": 0,
        "message": "ok",
        "data": codes,
        "error": None
    }


@router.get("/user/info")
async def get_user_info(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """获取当前用户信息"""
    if not credentials:
        raise HTTPException(status_code=401, detail="未授权")
    
    payload = verify_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="令牌无效或已过期")
    
    # 查找用户
    username = payload.get("username")
    user = None
    for u in MOCK_USERS:
        if u["username"] == username:
            user = u
            break
    
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    
    user_info = {
        "id": user["id"],
        "username": user["username"],
        "realName": user["realName"],
        "roles": user["roles"],
        "homePath": user.get("homePath", "/dashboard/overview"),
        "avatar": user.get("avatar", ""),
    }
    
    return {
        "code": 0,
        "message": "ok",
        "data": user_info,
        "error": None
    }
