"""Owner-only dish management and explicit approval before public access."""
from typing import Annotated, Literal
from uuid import UUID
from fastapi import Depends, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator


class DishInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default='', max_length=2000)

    @field_validator('name', 'description', mode='before')
    @classmethod
    def trimmed(cls, value):
        return value.strip() if isinstance(value, str) else value


def install_dishes(app, store, require_owner, save_upload):
    def owned(dish_id, owner):
        dish = store.dish(str(dish_id), owner['id'])
        if not dish:
            raise HTTPException(404, 'dish not found')
        job = store.get(dish['job_id']) if dish['job_id'] else None
        dish['job_status'] = job['status'] if job else None
        dish['plate_diameter_cm'] = job['plate_diameter_cm'] if job else None
        dish['generation_level'] = job['generation_level'] if job else None
        dish['job_created_at'] = job['created_at'] if job else None
        dish['provider'] = job['provider'] if job and job['status'] in ('succeeded', 'failed') else None
        dish['model_url'] = f"/jobs/{dish['job_id']}/model" if dish['job_status'] == 'succeeded' else None
        dish['image_url'] = f"/dishes/{dish_id}/image" if dish['job_id'] else None
        dish['public_url'] = f'/public/dishes/{dish_id}' if dish['asset_status'] == 'published' else None
        return dish

    @app.post('/dishes', status_code=201)
    def create(body: DishInput, owner: dict = Depends(require_owner)):
        return store.create_dish(owner['id'], body.name, body.description)

    @app.get('/dishes')
    def listing(owner: dict = Depends(require_owner)):
        return [owned(d['id'], owner) for d in store.list_dishes(owner['id'])]

    @app.get('/dishes/{dish_id}')
    def detail(dish_id: UUID, owner: dict = Depends(require_owner)):
        return owned(dish_id, owner)

    @app.post('/dishes/{dish_id}/image', status_code=202)
    async def upload(dish_id: UUID, file: UploadFile,
                     plate_diameter_cm: Annotated[float | None, Form(gt=0, allow_inf_nan=False)] = None,
                     generation_level: Annotated[Literal['triposr', 'preprocessing', 'segmentation'], Form()] = 'triposr',
                     plate_outline: Annotated[str | None, Form(max_length=8192)] = None,
                     segmentation_target: Annotated[Literal['auto', 'food_only', 'food_and_plate', 'complete_meal'], Form()] = 'auto',
                     owner: dict = Depends(require_owner)):
        owned(dish_id, owner)
        return await save_upload(file, owner, str(dish_id), plate_diameter_cm=plate_diameter_cm,
                                 generation_level=generation_level, plate_outline=plate_outline,
                                 segmentation_target=segmentation_target)

    @app.get('/dishes/{dish_id}/image')
    def image(dish_id: UUID, owner: dict = Depends(require_owner)):
        dish = owned(dish_id, owner)
        path = store.root / str(dish['job_id']) / 'input.png'
        if not dish['job_id'] or not path.is_file():
            raise HTTPException(404, 'image not available')
        return FileResponse(path, media_type='image/png', headers={'Cache-Control': 'no-store'})

    @app.post('/dishes/{dish_id}/{action}')
    def transition(dish_id: UUID,
                   action: Literal['approve', 'reject', 'publish', 'unpublish', 'reopen'],
                   owner: dict = Depends(require_owner)):
        try:
            store.transition(str(dish_id), owner['id'], action)
        except LookupError:
            raise HTTPException(404, 'dish not found')
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return owned(dish_id, owner)

    def published(dish_id):
        dish = store.public_dish(str(dish_id))
        if not dish:
            raise HTTPException(404, 'published dish not found')
        return dish

    @app.get('/public/dishes/{dish_id}')
    def public_detail(dish_id: UUID):
        dish = published(dish_id)
        detail = {key: dish[key] for key in ('id', 'name', 'description', 'provider')} | {
            'model_url': f'/public/dishes/{dish_id}/model'}
        folder = store.root / dish['job_id']
        if (folder / 'model.glb').is_file() and (folder / 'model.usdz').is_file():
            detail['quick_look_url'] = f"/public/dishes/{dish_id}/ar/{dish['job_id']}/model.usdz"
        return detail

    @app.get('/public/dishes/{dish_id}/model')
    def public_model(dish_id: UUID):
        dish = published(dish_id)
        path = store.root / dish['job_id'] / 'model.glb'
        if not path.is_file():
            raise HTTPException(404, 'model file missing')
        return FileResponse(path, media_type='model/gltf-binary',
                            headers={'Cache-Control': 'no-store'})

    @app.api_route('/public/dishes/{dish_id}/ar/{job_id}/model.usdz', methods=['GET', 'HEAD'])
    def public_quick_look(dish_id: UUID, job_id: UUID):
        dish = published(dish_id)
        folder = store.root / dish['job_id']
        package = folder / 'model.usdz'
        if (dish['job_id'] != str(job_id) or not (folder / 'model.glb').is_file()
                or not package.is_file()):
            raise HTTPException(404, 'Quick Look package not available')
        return FileResponse(package, media_type='model/vnd.usdz+zip',
                            headers={'Cache-Control': 'no-store'})
