# Docker Challenge
# CoderCo Containers Challenge: Flask + Redis with Docker Compose

A multi-container application made of a **Python Flask** web app and a **Redis** database, each in its own container and managed together with **Docker Compose**.

The Flask app has two routes:

| Route | What it does |
|---|---|
| `/` | Shows a welcome message |
| `/count` | Increments a visit counter stored in Redis and shows the new value |

---

## Architecture

```
Browser ──► localhost:5003 ──► [ web container : Flask on 5002 ] ──► [ redis container : 6379 ]
                                                                          │
                                                                  redis-data volume
```

- Both containers share a private Compose network, so Flask reaches Redis by its service name (`redis`).
- Redis data is saved to a named volume, so the counter survives container restarts.
- Flask reads the Redis host from an environment variable (`REDIS_HOST`) instead of hard-coding it.

## Project structure

```
Hello-flask/
├── app.py              # Flask application
├── Dockerfile          # Image for the Flask app
├── redis/
│   └── Dockerfile      # Image for Redis (with persistence enabled)
├── compose.yaml        # Defines and connects both services
├── requirements.txt    # Python dependencies (flask, redis)
├── .dockerignore       # Keeps venv out of the Docker build context
└── .gitignore          # Keeps venv out of Git
```

## The code

**app.py**

![app.py with the two routes](screenshots/06-app-py-routes.png)

```python
import os
import redis
from flask import Flask

app = Flask(__name__)
cache = redis.Redis(host=os.getenv("REDIS_HOST", "localhost"),
                    port=int(os.getenv("REDIS_PORT", 6379)),
                    decode_responses=True)

@app.route('/')
def home():
    return 'Welcome to My Flask App'

@app.route('/count')
def count():
    return f'Visit count: {cache.incr("visits")}'

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5002)
```

`cache.incr("visits")` adds 1 to the `visits` key in Redis and returns the new value. `host='0.0.0.0'` is required so the app is reachable from outside the container.

**Dockerfile** (Flask app)

![Flask Dockerfile](screenshots/07-flask-dockerfile.png)

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5002
CMD ["python", "app.py"]
```

`requirements.txt` is copied and installed **before** the rest of the code, so Docker can cache the dependency layer and rebuilds stay fast when only `app.py` changes.

**redis/Dockerfile**

![Redis Dockerfile](screenshots/08-redis-dockerfile.png)

```dockerfile
FROM redis:7-alpine
CMD ["redis-server", "--appendonly", "yes"]
```

`--appendonly yes` makes Redis log every write to disk, so the counter is not lost if the container stops.

**compose.yaml**

![compose.yaml](screenshots/09-compose-yaml.png)

```yaml
services:
  web:
    build: .
    ports:
      - "5003:5002"
    environment:
      - REDIS_HOST=redis
    depends_on:
      - redis

  redis:
    build: ./redis
    volumes:
      - redis-data:/data

volumes:
  redis-data:
```

---

## How to run it

```bash
git clone <your-repo-url>
cd Hello-flask
docker compose up --build
```

Then open:

- Welcome page: http://localhost:5003/
- Visit counter: http://localhost:5003/count (refresh to watch it increase)

Check the value stored in Redis:

```bash
docker compose exec redis redis-cli get visits
```

Stop everything:

```bash
docker compose down        # keeps the Redis data volume
docker compose down -v     # also deletes the volume (counter resets)
```

### Results

![Both containers starting with Docker Compose](screenshots/10-compose-up-logs.png)

![Welcome page](screenshots/12-welcome-page.png)

![Visit count page](screenshots/11-count-route.png)

---

## Bonus tasks

| Bonus | Status |
|---|---|
| Persistent storage for Redis (named volume `redis-data`) | Done |
| Redis connection settings from environment variables (`REDIS_HOST`, `REDIS_PORT`) | Done |
| Scale the Flask service behind a load balancer | Not done yet |

---

## Errors I faced and how I fixed them

This section is a log of what went wrong while building the project, why it happened, and what fixed it.

### 1. `source venv\Scripts\activate`: No such file or directory

**What happened:** I tried to activate my virtual environment and got `No such file or directory`.

**Why:** My terminal in VS Code is **WSL (Ubuntu)**, but I typed the **Windows** path. On Windows a venv has a `Scripts` folder and uses backslashes. On Linux it has a `bin` folder and uses forward slashes. In bash the backslash is also an escape character, so the path turned into `venvScriptsactivate`.

**Fix:**

```bash
python3 -m venv venv
source venv/bin/activate
pip install flask
```

The prompt then starts with `(venv)`, which shows the environment is active.

![Flask installed inside the virtual environment](screenshots/01-flask-installed-in-venv.png)

**Lesson:** match the commands to the shell you are actually using. WSL uses Linux paths.

---

### 2. `python3: can't open file '.../app.py': [Errno 2] No such file or directory`

**What happened:** Flask installed fine, but running `python3 app.py` failed.

**Why:** My `app.py` had been created **inside the `venv` folder** (`Hello-flask/venv/app.py`) instead of in the project folder. I was running the command from `Hello-flask`, where the file didn't exist. A venv folder should only contain Python's own files.

**Fix:** move the file out and run it:

```bash
mv venv/app.py .
python app.py
```

![Moving app.py out of venv and running it locally](screenshots/02-app-running-locally.png)

**Lesson:** the Explorer tree shows exactly where a file lives. Check it before debugging the code.

---

### 3. `ERROR: invalid tag "Hello-flask": repository name must be lowercase`

**What happened:** `docker build -t Hello-flask .` failed before building anything.

**Why:** Docker image names must be **lowercase**.

**Fix:**

```bash
docker build -t hello-flask .
```

![Successful docker build](screenshots/03-docker-build.png)

---

### 4. `failed to compute cache key: "/requirements.txt": not found`

**What happened:** the build stopped at `COPY requirements.txt .`.

**Why:** the Dockerfile asked for `requirements.txt`, but my file was named **`requirement.txt`** (missing the "s"). Docker can only copy files that exist under the exact name.

**Fix:** rename the file so it matches the Dockerfile:

```bash
mv requirement.txt requirements.txt
```

---

### 5. `Bind for 0.0.0.0:5002 failed: port is already allocated`

**What happened:** `docker compose up` created the Redis container but the web container failed to start.

**Why:** an older container I had started earlier (`hello_world`, from `docker run -d -p 5002:5002 --name hello_world hello-flask`) was still running and already owned host port 5002. Only one thing can use a host port at a time.

![The earlier container still running on 5002](screenshots/04-docker-run.png)

![The same container in Docker Desktop](screenshots/05-container-running-docker-desktop.png)

**Fix:** find it, remove it, and map the new app to a different host port:

```bash
docker ps                      # find what owns 0.0.0.0:5002
docker rm -f hello_world       # remove the old container
```

In `compose.yaml` I used `"5003:5002"`, so the app is reached on port **5003** from my browser.

**Lesson:** `docker ps` shows which container owns which port. Only the host side of a port mapping has to be unique.

---

### 6. `failed to read dockerfile: open Dockerfile: no such file or directory` (with Compose)

**What happened:** `docker compose up --build` found my `compose.yaml` but then couldn't find the Dockerfile.

**Why:** `compose.yaml` was saved **one folder above** `Hello-flask`. Compose searches parent folders for a compose file and uses that folder as the project root. `build: .` then pointed at the wrong folder, which had no Dockerfile.

**Fix:** move `compose.yaml` into `Hello-flask`, next to the Dockerfile, and run Compose from that folder.

---

### 7. The web container was running Redis instead of Flask

**What happened:** `docker compose up` worked and there were no errors, but the `web-1` logs said `Redis is starting` instead of `Serving Flask app`. The page also didn't load.

**Why (two causes):**

1. I had pasted the Redis lines (`FROM redis:7-alpine` and its `CMD`) into the **same** Dockerfile as Flask. With two `FROM` lines, Docker treats the file as a multi-stage build and the **last stage becomes the final image**, so my image turned into Redis and `python app.py` never ran.
2. In `compose.yaml` I had `build: ./redis` under the **web** service and `image: redis:7-alpine` under **redis**, which are swapped. So `web` was building the Redis Dockerfile.

**Fix:**

- Keep **one image per Dockerfile**: the Flask Dockerfile contains only Flask lines, and the Redis Dockerfile lives in its own `redis/` folder.
- In `compose.yaml`: `web` uses `build: .` and `redis` uses `build: ./redis`.
- Remove the bad image and rebuild without the cache:

```bash
docker compose down
docker rmi hello-flask-web
docker compose build --no-cache web
docker compose up
```

I checked the build output: it should say `FROM python:3.12-slim` for `web`. A build context of only a few bytes (`2B`) was a clue that Docker was building the tiny `redis` folder instead of my app.

**Lesson:** read the container logs. `Serving Flask app` versus `Redis is starting` immediately showed which process was really running.

---

### 8. `the Dockerfile cannot be empty`

**What happened:** `docker compose up --build` failed with this message even though the Dockerfile looked full in VS Code.

**Why:** the files were **unsaved**. The tabs showed a white dot, and Docker reads files from **disk**, not from the editor. The saved versions were empty.

**Fix:** save the files (`Ctrl+S`, or **File > Save All**) and turn on **File > Auto Save** so it doesn't happen again.

---

### 9. `ERR_EMPTY_RESPONSE` and `ERR_CONNECTION_REFUSED` in the browser

**What happened:** the containers were running but the browser showed an error, or showed an old page.

**Why (three separate causes I ran into):**

- **Mismatched ports:** my compose file said `"5003:5002"` (host 5003, container 5002), but at one point `app.py` was listening on 5003 inside the container. Docker forwarded traffic to port 5002, where nothing was listening, which gave `ERR_EMPTY_RESPONSE`.
- **Wrong URL:** the app was published on host port **5003**, but I was visiting `localhost:5002`, which gave `ERR_CONNECTION_REFUSED`.
- **An old container on 5002:** `localhost:5002` once showed "Welcome to My Flask App" from the old `hello_world` container, so `redis-cli get visits` returned `(nil)` because that old app doesn't use Redis.

**Fix:** the number on the **right** of the port mapping must match the port in `app.py`, and the number on the **left** is the one to type in the browser:

```yaml
ports:
  - "5003:5002"    # browser:5003 → container:5002 (app.py uses port=5002)
```

---

### 10. Flask log says port 5002, but I visit 5003. Is that wrong?

**Not an error, but it confused me.** The log line `Running on http://172.21.0.3:5002` is printed from **inside** the container, where Flask really does listen on 5002. Docker listens on 5003 on my computer and forwards to 5002. The `GET / ... 200` lines in the log show my browser requests arriving.

---

### 11. `/count` returned `404 Not Found`

**What happened:** the welcome page worked, but `http://localhost:5003/count` returned 404.

**Why:** the running image still contained an older `app.py` without the `/count` route. Files are copied into the image at build time, so editing a file doesn't change a running container.

**Fix:** add the route, then rebuild:

```bash
docker compose up --build
```

**Lesson:** after any code change, rebuild the image.

---

### 12. `venv/` was staged by Git

**What happened:** `git status` listed hundreds of files from `venv/` as ready to commit.

**Why:** I ran `git add .` before creating a `.gitignore`.

**Fix:**

```bash
git rm -r --cached venv        # unstage only, does not delete the folder
printf 'venv/\n.venv/\n__pycache__/\n*.pyc\n.env\n' > .gitignore
git add .
git ls-files                   # should list only the project files
```

**Lesson:** create `.gitignore` before the first `git add`, and always check `git status`.

---

## Key takeaways

| Topic | What I learned |
|---|---|
| WSL vs Windows | Use Linux paths and `bin/activate` inside WSL |
| Image names | Must be lowercase |
| Dockerfile | One image per Dockerfile; with several `FROM` lines the last stage wins |
| Ports | `"HOST:CONTAINER"`: the right number must match the app, the left is what the browser uses |
| Rebuilding | Code is baked into the image, so rebuild after changes (`--build`) |
| Saving | Docker reads files from disk, so save before building |
| Compose | Services reach each other by service name (`redis`); run Compose from the folder with `compose.yaml` |
| Logs | `docker compose logs` and `docker ps` show what is really running |
| Git | Add `.gitignore` before the first commit |
