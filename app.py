import sqlite3
import string
import random
import qrcode
import io
import base64
from flask import Flask, render_template, request, redirect, url_for, session, send_file

app = Flask(__name__)
app.secret_key = 'your_secret_key'

def init_db():
    with sqlite3.connect('database.db') as conn:
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT NOT NULL,
            password TEXT NOT NULL
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS urls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            original_url TEXT NOT NULL,
            short_code TEXT UNIQUE NOT NULL,
            password TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expiration TIMESTAMP,
            deleted INTEGER DEFAULT 0
        )''')
        c.execute('CREATE INDEX IF NOT EXISTS idx_urls_short_code ON urls(short_code)')
        c.execute('CREATE INDEX IF NOT EXISTS idx_urls_user_id ON urls(user_id)')
        c.execute('''CREATE TABLE IF NOT EXISTS clicks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url_id INTEGER,
            click_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        c.execute('CREATE INDEX IF NOT EXISTS idx_clicks_url_id ON clicks(url_id)')
        conn.commit()

init_db()

def generate_short_code(length=6):
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm = request.form['confirm_password']
        if password != confirm:
            return render_template('error.html', message='Passwords do not match')
        with sqlite3.connect('database.db') as conn:
            c = conn.cursor()
            try:
                c.execute("INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                          (username, email, password))
                conn.commit()
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                return render_template('error.html', message='Username already exists')
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = request.form['username']
        pw = request.form['password']
        with sqlite3.connect('database.db') as conn:
            c = conn.cursor()
            c.execute("SELECT id FROM users WHERE username=? AND password=?", (user, pw))
            data = c.fetchone()
            if data:
                session['user_id'] = data[0]
                session['username'] = user
                return redirect(url_for('dashboard'))
            else:
                return render_template('error.html', message='Invalid credentials')
    return render_template('login.html')

@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    page = int(request.args.get('page', 1))
    per_page = 10
    offset = (page - 1) * per_page
    if request.method == 'POST':
        orig = request.form['long_url']
        pwd = request.form.get('password') or None
        custom_code = request.form.get('custom_code') or None
        expiration_str = request.form.get('expiration') or None
        expiration = None
        if expiration_str:
            try:
                from datetime import datetime
                expiration = datetime.strptime(expiration_str, '%Y-%m-%dT%H:%M')
            except ValueError:
                return render_template('error.html', message='Invalid expiration date/time format')
        with sqlite3.connect('database.db') as conn:
            c = conn.cursor()
            if custom_code:
                # Check if custom_code is unique
                c.execute("SELECT 1 FROM urls WHERE short_code=?", (custom_code,))
                if c.fetchone():
                    return render_template('error.html', message='Custom code already in use')
                code = custom_code
            else:
                # Generate short code with limited attempts
                for _ in range(5):
                    code = generate_short_code()
                    c.execute("SELECT 1 FROM urls WHERE short_code=?", (code,))
                    if not c.fetchone():
                        break
                else:
                    return render_template('error.html', message='Failed to generate unique short code')
            c.execute("INSERT INTO urls (user_id, original_url, short_code, password, expiration) VALUES (?, ?, ?, ?, ?)",
                      (session['user_id'], orig, code, pwd, expiration))
            conn.commit()
    with sqlite3.connect('database.db') as conn:
        c = conn.cursor()
        # Also check expiration to show only non-expired URLs
        from datetime import datetime
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        c.execute("SELECT id, user_id, original_url, short_code, password, created_at, expiration FROM urls WHERE user_id=? AND deleted=0 AND (expiration IS NULL OR expiration > ?) ORDER BY created_at DESC LIMIT ? OFFSET ?", (session['user_id'], current_time, per_page, offset))
        urls = c.fetchall()
        c.execute("SELECT COUNT(*) FROM urls WHERE user_id=? AND deleted=0 AND (expiration IS NULL OR expiration > ?)", (session['user_id'], current_time))
        total = c.fetchone()[0]
    from datetime import datetime
    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    total_pages = (total + per_page - 1) // per_page
    return render_template('dashboard.html', urls=urls, username=session.get('username'), page=page, total_pages=total_pages, current_time=current_time)

@app.route('/delete/<code>', methods=['GET'])
def delete_url(code):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    with sqlite3.connect('database.db') as conn:
        c = conn.cursor()
        # Soft delete: set deleted=1 if URL belongs to logged-in user
        c.execute("UPDATE urls SET deleted=1 WHERE short_code=? AND user_id=?", (code, session['user_id']))
        conn.commit()
    return redirect(url_for('activity_log'))

@app.route('/permanent-delete/<code>', methods=['POST'])
def permanent_delete_url(code):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    with sqlite3.connect('database.db') as conn:
        c = conn.cursor()
        # Permanently delete the URL if it belongs to the logged-in user
        c.execute("DELETE FROM urls WHERE short_code=? AND user_id=?", (code, session['user_id']))
        conn.commit()
    return redirect(url_for('activity_log'))

@app.route('/qr/<code>')
def qr_code(code):
    from datetime import datetime
    with sqlite3.connect('database.db') as conn:
        c = conn.cursor()
        c.execute("SELECT short_code, expiration FROM urls WHERE short_code=?", (code,))
        url = c.fetchone()
        if not url:
            return render_template('error.html', message='Invalid or expired link')
        short_code, expiration = url
        if expiration:
            try:
                expiration_dt = datetime.strptime(expiration, '%Y-%m-%d %H:%M:%S')
                if datetime.now() > expiration_dt:
                    return render_template('error.html', message='Cannot show QR code, link has expired')
            except Exception:
                pass
    url_full = request.host_url + 's/' + code
    img = qrcode.make(url_full)
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    encoded = base64.b64encode(buffer.read()).decode()
    img_str = f"data:image/png;base64,{encoded}"
    return render_template('qr_code.html', short_code=code, qr_code=img_str)

@app.route('/s/<short_code>', methods=['GET', 'POST'])
def redirect_short_url(short_code):
    from datetime import datetime
    with sqlite3.connect('database.db') as conn:
        c = conn.cursor()
        c.execute("SELECT id, original_url, password, expiration FROM urls WHERE short_code=?", (short_code,))
        url = c.fetchone()
        if not url:
            return render_template('error.html', message='Invalid or expired link')
        url_id, orig, pwd, expiration = url
        if expiration:
            try:
                expiration_dt = datetime.strptime(expiration, '%Y-%m-%d %H:%M:%S')
                if datetime.now() > expiration_dt:
                    return render_template('error.html', message='This link has expired')
            except Exception:
                # If expiration format is invalid, ignore expiration check
                pass
        if pwd:
            if request.method == 'POST':
                if request.form['password'] != pwd:
                    return render_template('password_check.html', short_code=short_code)
            else:
                return render_template('password_check.html', short_code=short_code)
        c.execute("INSERT INTO clicks (url_id) VALUES (?)", (url_id,))
        conn.commit()
        return redirect(orig)

@app.route('/activity-log')
def activity_log():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    page = int(request.args.get('page', 1))
    per_page = 10
    offset = (page - 1) * per_page
    with sqlite3.connect('database.db') as conn:
        c = conn.cursor()
        c.execute('''
            SELECT urls.original_url, urls.short_code, urls.created_at, urls.deleted, urls.expiration, MAX(clicks.click_time) as last_visited
            FROM urls
            LEFT JOIN clicks ON urls.id = clicks.url_id
            WHERE urls.user_id = ?
            GROUP BY urls.id
            ORDER BY urls.created_at DESC
            LIMIT ? OFFSET ?
        ''', (session['user_id'], per_page, offset))
        activities = c.fetchall()
        c.execute("SELECT COUNT(*) FROM urls WHERE user_id=?", (session['user_id'],))
        total = c.fetchone()[0]
    base_url = request.host_url
    from datetime import datetime
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # Format last_visited datetime for each activity
    formatted_activities = []
    for activity in activities:
        last_visited = activity[5]
        if last_visited:
            try:
                # Parse as UTC time
                from datetime import timezone
                last_visited_dt = datetime.strptime(last_visited, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
                # Convert to local time
                local_dt = last_visited_dt.astimezone()
                last_visited_str = local_dt.strftime('%b %d, %Y %I:%M %p')
            except Exception:
                last_visited_str = last_visited
        else:
            last_visited_str = 'Not visited'
        formatted_activities.append(activity[:5] + (last_visited_str,) + activity[6:])

    total_pages = (total + per_page - 1) // per_page
    return render_template('activity_log.html', activities=formatted_activities, base_url=base_url, page=page, total_pages=total_pages, now=now)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', message='Page not found'), 404

from flask import jsonify

from flask import jsonify, session

@app.route('/api/chatbot', methods=['POST'])
def chatbot_api():
    """
    Enhanced Chatbot API endpoint to handle user messages with more precise, context-aware, personalized, and friendly replies.
    """
    data = request.get_json()
    user_message = data.get('message', '').strip()
    user_message_lower = user_message.lower()
    page = data.get('page', '').lower()
    username = session.get('username', None)

    def contains_any(text, keywords):
        return any(keyword in text for keyword in keywords)

    def user_greeting():
        return f"{username}" if username else "there"

    def insist_login_signup():
        return "Please sign up or log in to access all features. I'm here to help you with that!"

    def random_response(responses):
        import random
        return random.choice(responses)

    # Use session to track chatbot conversation state
    if 'chatbot_state' not in session:
        session['chatbot_state'] = {}

    state = session['chatbot_state']

    # Helper functions for URL shortening and QR code generation
    import sqlite3
    import qrcode
    import io
    import base64
    from datetime import datetime

    def generate_short_code(length=6):
        import string
        import random
        return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

    def shorten_url(original_url, user_id, password=None, expiration=None):
        with sqlite3.connect('database.db') as conn:
            c = conn.cursor()
            # Generate unique short code
            for _ in range(5):
                code = generate_short_code()
                c.execute("SELECT 1 FROM urls WHERE short_code=?", (code,))
                if not c.fetchone():
                    break
            else:
                return None, "Failed to generate unique short code"
            c.execute("INSERT INTO urls (user_id, original_url, short_code, password, expiration) VALUES (?, ?, ?, ?, ?)",
                      (user_id, original_url, code, password, expiration))
            conn.commit()
            return code, None

    def generate_qr_code(url):
        img = qrcode.make(url)
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        encoded = base64.b64encode(buffer.read()).decode()
        img_str = f"data:image/png;base64,{encoded}"
        return img_str

    # Process conversation state and user input
    response = ""
    action = None

    if not username:
        # User not logged in, fallback to previous logic
        if page == 'index' or page == '':
            if contains_any(user_message_lower, ['hi', 'hello', 'hey']):
                response = "Hi, I am your Bitly friend! To continue, please sign up or log in if you already have an account."
            elif contains_any(user_message_lower, ['signup', 'sign up', 'register']):
                response = "Great! To sign up, please fill out the registration form with your username, email, and password."
                action = 'signup'
            elif contains_any(user_message_lower, ['login', 'sign in']):
                response = "If you already have an account, please use the login page to sign in."
                action = 'login'
            else:
                response = "Welcome! To use Bitly, you first need to sign up or log in. How can I assist you today?"
                action = 'signup_login_options'
        else:
            response = "Please sign up or log in to access all features. I'm here to help you with that!"
    else:
        # User is logged in, handle chatbot conversation states
        if 'expecting' not in state:
            # No ongoing conversation, check for commands
            if contains_any(user_message_lower, ['shorten url', 'shorten', 'url']):
                state['expecting'] = 'shorten_url'
                response = f"{user_greeting()}, please enter the URL you want to shorten."
            elif contains_any(user_message_lower, ['generate qr', 'qr code', 'qr']):
                state['expecting'] = 'generate_qr'
                response = f"{user_greeting()}, please enter the URL for which you want to generate a QR code."
            elif contains_any(user_message_lower, ['create password', 'password']):
                state['expecting'] = 'create_password'
                response = f"{user_greeting()}, please enter the password you want to create."
            elif contains_any(user_message_lower, ['view dashboard', 'dashboard']):
                response = f"{user_greeting()}, you can view your dashboard here: /dashboard"
            elif contains_any(user_message_lower, ['set expiration', 'expiration']):
                state['expecting'] = 'set_expiration'
                response = f"{user_greeting()}, please enter the URL for which you want to set an expiration date (YYYY-MM-DD HH:MM)."
            else:
                # If expecting input for a service
                if state.get('expecting') == 'shorten_url':
                    # Shorten the URL
                    original_url = user_message
                    code, error = shorten_url(original_url, session['user_id'])
                    if error:
                        response = f"Sorry, {user_greeting()}, I couldn't shorten the URL due to an error: {error}"
                        state.pop('expecting', None)
                    else:
                        short_url = request.host_url + 's/' + code
                        response = f"Success! Your shortened URL is: {short_url}"
                        state.pop('expecting', None)
                elif state.get('expecting') == 'generate_qr':
                    # Generate QR code for URL
                    url = user_message
                    qr_img = generate_qr_code(url)
                    response = f"Here is your QR code for {url}: <img src='{qr_img}' alt='QR Code' />"
                    state.pop('expecting', None)
                elif state.get('expecting') == 'create_password':
                    # Just echo back password creation confirmation
                    password = user_message
                    response = f"Password '{password}' has been noted. (Note: Password functionality is limited in this demo.)"
                    state.pop('expecting', None)
                elif state.get('expecting') == 'set_expiration':
                    # Set expiration date for a URL
                    expiration_input = user_message
                    # For demo, just acknowledge input
                    response = f"Expiration date '{expiration_input}' has been set. (Note: Expiration functionality is limited in this demo.)"
                    state.pop('expecting', None)
                else:
                    # Default fallback response
                    response = random_response([
                        f"Sorry {user_greeting()}, I didn't understand that. Could you please rephrase?",
                        f"I'm here to help you with URL shortening and management, {user_greeting()}.",
                        f"{user_greeting()}, please ask me about shortening URLs, generating QR codes, or managing your dashboard."
                    ])

        # Save updated state back to session
        session['chatbot_state'] = state

    # Log chatbot interaction (could be extended to save in DB or analytics)
    print(f"Chatbot interaction - User: {username}, Page: {page}, Message: {user_message}, Response: {response}")

    # Determine if an action is needed based on response keywords
    if any(keyword in user_message_lower for keyword in ['signup', 'sign up', 'register']):
        action = 'signup'
    elif any(keyword in user_message_lower for keyword in ['login', 'sign in']):
        action = 'login'
    else:
        action = None

    return jsonify({'response': response, 'action': action})

if __name__ == '__main__':
    app.run(debug=True)
