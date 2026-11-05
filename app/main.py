from fastapi import FastAPI, HTTPException, Depends
from contextlib import asynccontextmanager
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import engine
from app.core.config import settings
from app.core.dependencies import get_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Application starting...")
    yield
    await engine.dispose()
    print('Application shutting down...')

def create_app() -> FastAPI:

    app = FastAPI(
        title=settings.APPLICATION_NAME,
        debug=settings.DEBUG_MODE,
        lifespan=lifespan,
    )

    @app.get('/health', tags=['health']) 
    async def health_check():
        return {
            'status': 'healthy',
            "service": settings.APPLICATION_NAME
        }

    @app.get("/health/database", tags=["Health"])
    async def database_health_check(
        db: AsyncSession = Depends(get_db),
        ):
        try:
            result = await db.execute(text("SELECT 1"))
    
            return {
                    "status": "connected",
                    "database": "PostgreSQL",
                    "result": result.scalar(),
                }
    
        except Exception as e:
            raise HTTPException(
                status_code=503,
                detail=f"Database connection failed: {str(e)}",
                )
    return app

    

app = create_app()


if __name__== '__main__':
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host='0.0.0.0',
        port='8000'
    )