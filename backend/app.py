from flask import Flask, request, jsonify
import time
import os

app = Flask(__name__)

@app.route("/images")
def images():
    time.sleep(0.05)  # simulate work
    return jsonify({
        "service": "mibox",
        "endpoint": "images",
        "path": request.path
    })

@app.route("/metadata")
def metadata():
    time.sleep(0.02)
    return jsonify({
        "service": "mibox",
        "endpoint": "metadata",
        "path": request.path
    })

@app.route("/users/metadata")
def users_metadata():
    time.sleep(0.02)
    return jsonify({
        "service": "users",
        "endpoint": "metadata",
        "path": request.path
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
