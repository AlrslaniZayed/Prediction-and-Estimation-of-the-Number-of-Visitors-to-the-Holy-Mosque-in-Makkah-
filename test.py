from flask import Flask


Server = "127.0.0.1"
port = 5000

app = Flask(__name__, static_folder='static', template_folder='templates')
app.config['UPLOAD_FOLDER'] = 'static/uploads'

@app.route("/")
def hello_world():
    return "<p>Hello, World!</p>"

# -----------------------------
# RUN APP
# -----------------------------
if __name__ == "__main__":
    try:
        app.run(debug=True, host=Server, port=port)
    finally:
        running = False

