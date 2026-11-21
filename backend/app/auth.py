"""Opaque bearer credentials and expiring HttpOnly browser sessions."""
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

COOKIE = 'menuar_session'
PREVIEW_COOKIE = 'menuar_preview_session'
security = HTTPBearer(auto_error=False)


class Login(BaseModel):
    token: str = Field(min_length=1, max_length=256)


def set_owner_session(store, owner_id, request, response, *, cookie_name=COOKIE):
    session = store.create_session(owner_id)
    response.set_cookie(cookie_name, session, httponly=True, samesite='strict',
                        secure=request.url.scheme == 'https', max_age=28800, path='/')
    response.headers['Cache-Control'] = 'no-store'


def install_auth(app, store, *, cookie_name=COOKIE):
    def require_owner(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(security)):
        if 'authorization' in request.headers:
            owner = store.owner_for_token(credentials.credentials) if credentials else None
        else:
            owner = store.owner_for_session(request.cookies.get(cookie_name))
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
        set_owner_session(store, owner['id'], request, response, cookie_name=cookie_name)
        return owner

    @app.get('/auth/me')
    def me(owner: dict = Depends(require_owner)):
        return owner

    @app.post('/auth/logout', status_code=204)
    def logout(request: Request, owner: dict = Depends(require_owner)):
        token = request.cookies.get(cookie_name)
        if token:
            store.logout(token)
        response = Response(status_code=204)
        response.delete_cookie(cookie_name, path='/')
        return response

    return require_owner
