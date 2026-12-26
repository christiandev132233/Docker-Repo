# CoderCo Containers Challenge: Flask + Redis + Nginx with Docker Compose

A multi-container application made of a **Python Flask** web app and a **Redis** database, each in its own container, with an **Nginx load balancer** in front that spreads traffic across several Flask replicas. Everything is managed with **Docker Compose**.

The Flask app has two routes:

| Route | What it does |
|---|---|
| `/` | Shows a welcome message |
| `/count` | Increments a visit counter stored in Redis, shows the new value, and shows which container served the request |

---

## Architecture

```
                                      ┌─► web 1 ─┐
Browser ──► localhost:5003 ──► nginx ─┼─► web 2 ─┼──► redis ──► redis-data volume
                                      └─► web 3 ─┘
```

- **Nginx** is the only service published to the host (port 5003). It forwards each request to one of the Flask replicas in turn (round robin).
- **Flask** runs as several identical containers (replicas). They hold no data, so replicas can be added or removed freely.
- **Redis** stores the counter. Every replica talks to the same Redis, so the count stays correct no matter which replica answers.
- All containers share a private Compose network and find each other by service name (`web`, `redis`).
- Redis data is saved to a named volume, so the counter survives container restarts.
- Flask reads the Redis host from an environment variable (`REDIS_HOST`) instead of hard-coding it.

## Project structure

```
Hello-flask/
├── app.py              # Flask application
├── Dockerfile          # Image for the Flask app
├── redis/
│   └── Dockerfile      # Image for Redis (with persistence enabled)
├── nginx.conf          # Load balancer configuration
├── compose.yaml        # Defines and connects all services
├── requirements.txt    # Python dependencies (flask, redis)
├── .dockerignore       # Keeps venv out of the Docker build context
└── .gitignore          # Keeps venv out of Git
```

## The code

**app.py**

![app.py with the two routes](screenshots/06-app-py-routes.png)

```python
import os
import socket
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
    return f'Visit count: {cache.incr("visits")} (served by {socket.gethostname()})'

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5002)
```

- `cache.incr("visits")` adds 1 to the `visits` key in Redis and returns the new value. Redis does this atomically, so concurrent replicas never lose or duplicate a count.
- `socket.gethostname()` returns the container's ID. It is different for each replica, which makes the load balancing visible.
- `host='0.0.0.0'` is required so the app is reachable from outside the container.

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

**nginx.conf**

```nginx
events {}

http {
  server {
    listen 80;

    location / {
      proxy_pass http://web:5002;
    }
  }
}
```

`web` is the Compose service name. Docker's built-in DNS resolves it to the addresses of **all** the `web` replicas, and Nginx rotates through them, so the first request goes to replica 1, the second to replica 2, and so on.

**compose.yaml**

```yaml
services:
  web:
    build: .
    environment:
      - REDIS_HOST=redis
    depends_on:
      - redis

  redis:
    build: ./redis
    volumes:
      - redis-data:/data

  nginx:
    image: nginx:alpine
    ports:
      - "5003:80"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
      - web

volumes:
  redis-data:
```

Design notes:

- **`web` has no `ports:` line.** If several replicas each tried to publish the same host port, only the first would succeed and the rest would fail with "port is already allocated". Only Nginx publishes a host port, and the replicas are reached privately over the Compose network.
- **`web` has no `container_name:`.** Replicas need unique names, which Compose generates (`web-1`, `web-2`, ...).
- **`"5003:80"`** means host port 5003 forwards to port 80 inside the Nginx container.
- **`:ro`** mounts `nginx.conf` read-only.

---

## How to run it

```bash
git clone <your-repo-url>
cd Hello-flask
docker compose up --build --scale web=3
```

`--scale web=3` starts three Flask containers from the same image. Check them:

```bash
docker compose ps
```

Then open:

- Welcome page: http://localhost:5003/
- Visit counter: http://localhost:5003/count (refresh to watch it increase)

### Prove the load balancing works

```bash
for i in 1 2 3 4 5 6; do curl -s localhost:5003/count; echo; done
```

The count goes up by exactly 1 each time, while the container ID after "served by" rotates between the three replicas. Output from my run:

```
Visit count: 26 (served by b22c4a1a017f)
Visit count: 27 (served by 1cdeacc13797)
Visit count: 28 (served by b4f73d77a581)
Visit count: 29 (served by b22c4a1a017f)
Visit count: 30 (served by 1cdeacc13797)
Visit count: 31 (served by b4f73d77a581)
```

`docker compose ps` shows the three `web` containers behind Nginx, and the `curl` loop shows the requests rotating between them:

![docker compose ps with three web replicas, and the curl loop rotating between them](screenshots/14-curl-loop.png)

![Visit count page showing which replica served the request](screenshots/13-load-balancing.png)

Each refresh goes to the next replica, so the container ID after "served by" changes while the count keeps rising. The count comes from Redis, which is shared by all replicas.

Check the value stored in Redis:

```bash
docker compose exec redis redis-cli get visits
```

### Change the number of replicas

```bash
docker compose up -d --scale web=5
docker compose restart nginx
```

Nginx looks up the `web` addresses when it starts, so restart it after changing the replica count.

### Stop everything

```bash
docker compose down        # keeps the Redis data volume
docker compose down -v     # also deletes the volume (counter resets)
```

### Results

![Containers starting with Docker Compose](screenshots/10-compose-up-logs.png)

![Welcome page](screenshots/12-welcome-page.png)

![Visit count page](screenshots/11-count-route.png)

---

## Challenge requirements

| Requirement | Status |
|---|---|
| Flask app with `/` welcome route | Done |
| `/count` route that increments a counter in Redis | Done |
| Redis as a key-value store | Done |
| Dockerfile for the Flask app | Done |
| Dockerfile for Redis | Done (`redis/Dockerfile`) |
| Docker Compose to manage the application | Done |
| **Bonus:** persistent storage for Redis (named volume `redis-data`) | Done |
| **Bonus:** Redis connection settings from environment variables (`REDIS_HOST`, `REDIS_PORT`) | Done |
| **Bonus:** scale the Flask service behind a load balancer | Done (Nginx + `--scale web=3`) |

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

In `compose.yaml` I used host port **5003**, so the app is reached on port 5003 from my browser.

**Lesson:** `docker ps` shows which container owns which port. Only the host side of a port mapping has to be unique. The same rule is why the scaled `web` replicas don't publish any host port.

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

![compose.yaml with web building from the project folder and redis from ./redis](screenshots/09-compose-yaml.png)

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

**Fix:** in a port mapping `"HOST:CONTAINER"`, the number on the **right** must match the port in `app.py`, and the number on the **left** is the one to type in the browser:

```yaml
ports:
  - "5003:5002"    # browser:5003 → container:5002 (app.py uses port=5002)
```

(In the final setup, the same idea applies to Nginx: `"5003:80"` publishes Nginx on 5003, and Nginx forwards to `web:5002`.)

---

### 10. Flask log says port 5002, but I visit 5003. Is that wrong?

**Not an error, but it confused me.** The log line `Running on http://172.21.0.3:5002` is printed from **inside** the container, where Flask really does listen on 5002. Docker listens on 5003 on my computer and forwards the traffic inward. The `GET / ... 200` lines in the log show my browser requests arriving.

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

### 13. Misspelled config file name (`ngnix.conf` instead of `nginx.conf`)

**What happened:** while adding the load balancer, I saved the config as `ngnix.conf` (the "g" and "n" swapped).

**Why:** `compose.yaml` mounts `./nginx.conf`. A file with a different name doesn't match, so Nginx can't load my configuration.

**Fix:** rename the file to match exactly what Compose mounts:

```bash
mv ngnix.conf nginx.conf
```

**Lesson:** names in `compose.yaml`, Dockerfiles and config files must match the real file names exactly. Same lesson as `requirement.txt` in error 4.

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
| Compose | Services reach each other by service name (`redis`, `web`); run Compose from the folder with `compose.yaml` |
| Logs | `docker compose logs` and `docker ps` show what is really running |
| Git | Add `.gitignore` before the first commit |
| Stateless apps | Keeping the counter in Redis (not in Flask) is what makes it safe to run many Flask replicas |
| Load balancing | Only the load balancer publishes a host port; replicas are reached by service name and Nginx round-robins between them |
| Scaling | `--scale web=N` adds replicas; restart Nginx after changing N |
| Exact names | A one-letter typo in a file name breaks builds and mounts |
