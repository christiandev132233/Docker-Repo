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