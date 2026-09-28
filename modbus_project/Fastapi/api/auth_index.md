# api/auth.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/auth.py`
- **类型**: API路由模块
- **用途**: 认证相关API，用于vue-vben-admin前端登录认证
- **规模**: 约346行代码

## 功能描述
提供完整的JWT认证功能，支持vue-vben-admin前端框架的认证需求。

## JWT配置
```python
JWT_SECRET = "REDACTED"
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE = 7200      # 2小时
REFRESH_TOKEN_EXPIRE = 604800   # 7天
```

## API端点

### 1. 登录
```python
@router.post("/auth/login")
async def login(request: LoginRequest, response: Response)
```
**请求体：**
```json
{
    "username": "admin",
    "password": "123456"
}
```

**响应：**
```json
{
    "code": 0,
    "message": "ok",
    "data": {
        "id": 1,
        "username": "admin",
        "realName": "Admin",
        "roles": ["admin"],
        "homePath": "/dashboard/overview",
        "avatar": "...",
        "accessToken": "..."
    }
}
```

### 2. 刷新访问令牌
```python
@router.post("/auth/refresh")
async def refresh_token(request: Request, response: Response)
```
从Cookie中获取refreshToken并验证

### 3. 退出登录
```python
@router.post("/auth/logout")
async def logout(response: Response, credentials: HTTPAuthorizationCredentials = Depends(security))
```
清除refreshToken Cookie，删除内存中的刷新令牌

### 4. 获取权限码
```python
@router.get("/auth/codes")
async def get_codes(credentials: HTTPAuthorizationCredentials = Depends(security))
```

### 5. 获取用户信息
```python
@router.get("/user/info")
async def get_user_info(credentials: HTTPAuthorizationCredentials = Depends(security))
```

## 模拟用户数据
```python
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
    }
]
```

## 权限码
```python
MOCK_CODES = {
    "vben": ["AC_100100", "AC_100110", "AC_100120", "AC_100010"],
    "admin": ["AC_100010", "AC_100020", "AC_100030"],
    "jack": ["AC_1000001", "AC_1000002"]
}
```

## 刷新令牌存储
```python
# 格式: {username: {"token": str, "exp": int}}
refresh_tokens = {}
```

## 核心函数

### 创建访问令牌
```python
def create_access_token(user: dict) -> str
```
payload包含: id, username, realName, roles, exp, iat

### 创建刷新令牌
```python
def create_refresh_token(user: dict) -> str
```
payload包含: id, username, exp, iat, type="refresh"
自动清理过期的刷新令牌

### 验证令牌
```python
def verify_token(token: str) -> Optional[dict]
```
处理 ExpiredSignatureError 和 InvalidTokenError

### 获取当前用户
```python
def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Optional[dict]
```

## 数据模型

### LoginRequest
```python
class LoginRequest(BaseModel):
    username: str
    password: str
```

### TokenResponse
```python
class TokenResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: dict
    error: Optional[str] = None
```

## 依赖
- `jwt` (PyJWT)
- `time`
- `fastapi.APIRouter, HTTPException, Request, Response, Depends`
- `fastapi.security.HTTPBearer, HTTPAuthorizationCredentials`
- `pydantic.BaseModel`

## 安全特性
- Access Token 2小时过期
- Refresh Token 7天过期
- HttpOnly Cookie存储refreshToken
- SameSite=Lax保护
- 自动清理过期刷新令牌

*索引更新时间: 2026-03-19*
