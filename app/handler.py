"""AWS Lambda ASGI entrypoint powered by Mangum."""

from mangum import Mangum

from app.main import app

# Disable lifespan per invocation in Lambda to minimize cold-start overhead.
handler = Mangum(app, lifespan="off")

