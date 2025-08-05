from flask import Flask, request, jsonify

app = Flask(__name__)

# Home route
@app.route('/')
def home():
    return "Welcome to the Test Flask API!"

# GET route
@app.route('/api/test/get', methods=['GET'])
def test_get():
    return jsonify({
        "message": "GET request received!",
        "status": "success"
    })

# POST route
@app.route('/api/test', methods=['POST'])
def test_post():
    data = request.get_json()
    name = data.get('name', 'Guest')
    return jsonify({
        "message": f"Hello, {name}!",
        "status": "success"
    })

if __name__ == '__main__':
    app.run(debug=True)
