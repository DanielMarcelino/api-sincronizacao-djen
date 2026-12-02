from api.v1.api import app as api_v1  # noqa


if __name__ == '__main__':
    import uvicorn

    uvicorn.run('main:api_v1', host='0.0.0.0', port=8000,
                log_level='info', reload=True)
