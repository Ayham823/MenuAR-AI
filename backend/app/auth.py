"""Opaque bearer credentials and expiring HttpOnly browser sessions."""
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

COOKIE = 'menuar_session'
security = HTTPBearer(auto_error=False)


class Login(BaseModel):
    token: str = Field(min_length=1, max_length=256)


def install_auth(app, store):
    def require_owner(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(security)):
        if 'authorization' in request.headers:
            owner = store.owner_for_token(credentials.credentials) if credentials else None
        else:
            owner = store.owner_for_session(request.cookies.get(COOKIE))
            if owner and request.method not in ('GET', 'HEAD', 'OPTIONS'):
                if request.headers.get('x-menuar-action') != '1':
                    raise HTTPException(403, 'same-origin action header required')
        if not owner:
            raise HTTPException(401, 'valid owner credentials required', headers={'WWW-Authenticate': 'Bearer'})
        return owner

    @app.middleware('http')
    async def same_origin_writes(request: Request, call_next):
        origin = request.headers.get('origin')
        if request.method not in ('GET', 'HEAD', 'OPTIONS') and origin:
            if origin != f'{request.url.scheme}://{request.url.netloc}':
                from fastapi.responses import JSONResponse
                return JSONResponse({'detail': 'cross-origin writes are not accepted'}, status_code=403)
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post('/auth/session')
    def login(body: Login, request: Request, response: Response):
        owner = store.owner_for_token(body.token)
        if not owner:
            raise HTTPException(401, 'invalid credentials')
        session = store.create_session(owner['id'])
        response.set_cookie(COOKIE, session, httponly=True, samesite='strict',
                            secure=request.url.scheme == 'https', max_age=28800, path='/')
        response.headers['Cache-Control'] = 'no-store'
        return owner

    @app.get('/auth/me')
    def me(owner: dict = Depends(require_owner)):
        return owner

    @app.post('/auth/logout', status_code=204)
    def logout(request: Request, owner: dict = Depends(require_owner)):
        token = request.cookies.get(COOKIE)
        if token:
            store.logout(token)
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path='/')
        return response

    return require_owner
