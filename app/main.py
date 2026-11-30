from fastapi import FastAPI


PROJECT_NAME = "Мультиагентная система для помощи в генерации и ревью кода"

app = FastAPI(title=PROJECT_NAME)


@app.get("/")
def root() -> dict[str, str]:
    return {"name": PROJECT_NAME, "status": "ok"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
