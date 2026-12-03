"""Start one worker; SQLite and in-process job state require one instance."""
import os
import uvicorn

if __name__ == "__main__":
    os.environ["CINECREW_PRODUCTION"] = "1"
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), workers=1)
