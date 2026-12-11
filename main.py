from flask import *
import sqlite3
import os
import time as t
from functools import wraps
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['SECRET_KEY'] = '123'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = 'cache'

if not os.path.exists('cache'):
    os.makedirs('cache')

def get_db():
    db = sqlite3.connect('DB.db', check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        avatar TEXT NULL
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS to_check (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name TEXT NOT NULL,
        text TEXT NULL,
        media TEXT NULL,
        moderation_status TEXT NOT NULL DEFAULT '000',
        created_time INTEGER NOT NULL
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name TEXT NOT NULL,
        text TEXT NULL,
        media TEXT NULL,
        time INTEGER NOT NULL,
        reactions TEXT NULL
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        studgroup TEXT NULL,
        role TEXT DEFAULT 'user',
        login TEXT UNIQUE,
        password TEXT NOT NULL
    )''')
    
    cursor.execute("SELECT COUNT(*) FROM groups")
    if cursor.fetchone()[0] == 0:
        defaults = [('ИИМРТ', '#0077ff'), ('ФБФВИЖ', '#0d9488'), ('ИИГУ', '#e8472b'), ('ИПЧ', '#9333ea'), ('ПИШ', '#d97706'), ('Важное', "#3ed906"), ('Подслушано УУНиТ', "#8c06d9"), ('Узнай больше сегодня', "#fb54e2")]
        for name, color in defaults:
            cursor.execute("INSERT INTO groups (name, avatar) VALUES (?, ?)", (name, color))
            
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO users (name, role, login, password) VALUES (?, ?, ?, ?)", 
                       ('Админ', 'moderator', 'admin', 'admin'))
        
    conn.commit()
    conn.close()

init_db()

def media_dec(s): # тип строки "медиа_id|медиа_id|медиа_id" в массив ["медиа_id", "медиа_id", "медиа_id"]
    return [id for id in s.split('|')]

def media_enc(m): # обратно предыдущей
    s = ''
    for id in m:
        s = f'{s}{id}|'
    return s[:-1]

def react_dec(s): # тип строки "a_12|b_34|c_56" в массив [["a", 12], ["b", 34], ["c", 56]]
    m = []
    for a in s.split('|'):
        x, y = a.split('_')
        m.append([x, int(y)])
    return m

def react_enc(m): # обратно предыдущей
    s = ''
    for a in m:
        s = f'{s}{a[0]}_{str(a[1])}|'
    return s[:-1]

#print(media_dec("медиа_id|медиа_id|медиа_id"))
#print(media_enc(["медиа_id", "медиа_id", "медиа_id"]))
#print(react_dec("a_12|b_34|c_56"))
#print(react_enc([["a", 12], ["b", 34], ["c", 56]]))

# тестил функции

def log(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Необходима авторизация'}), 401
        return f(*args, **kwargs)
    return decorated_function

def mod(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Необходима авторизация'}), 401
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT role FROM users WHERE user_id = ?', (session['user_id'],))
        user = cursor.fetchone()
        conn.close()
        if not user or user['role'] != 'moderator':
            return jsonify({'error': 'Доступ запрещен'}), 403
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/posts')
def get_posts():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM posts ORDER BY time DESC LIMIT 50')
    posts = cursor.fetchall()
    conn.close()
    
    posts_list = []
    for post in posts:
        posts_list.append({
            'id': post['id'],
            'group_name': post['group_name'],
            'text': post['text'],
            'media': media_dec(post['media']),
            'time': post['time'],
            'reactions': react_dec(post['reactions']) if post['reactions'] else []
        })
    return jsonify(posts_list)

@app.route('/api/create_post', methods=['POST'])
@log
def create_post():
    data = request.get_json()
    text = data.get('text', '').strip()
    
    if len(text) > 2000:
        return jsonify({'error': 'Текст не должен превышать 2000 символов'}), 400
    if not text:
        return jsonify({'error': 'Текст обязателен'}), 400
    
    group_name = data.get('group_name', '').strip()
    if not group_name:
        return jsonify({'error': 'Укажите паблик'}), 400
    
    media_ids = data.get('media', [])
    if len(media_ids) > 10:
        return jsonify({'error': 'Максимум 10 медиа'}), 400
    
    current_time = int(t.time())
    media_string = media_enc(media_ids)
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        '''INSERT INTO to_check (group_name, text, media, moderation_status, created_time) 
           VALUES (?, ?, ?, '000', ?)''',
        (group_name, text, media_string, current_time)
    )
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': 'Пост отправлен на модерацию'})

@app.route('/api/upload_media', methods=['POST'])
@log
def upload_media():
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не найден'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)
    
    if file_size > 10 * 1024 * 1024:
        return jsonify({'error': 'Файл превышает 10 МБ'}), 400
    
    media_id = f"{int(t.time() * 1000)}_{secure_filename(file.filename)}"
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], media_id)
    file.save(file_path)
    
    return jsonify({'success': True, 'media_id': media_id})

@app.route('/api/media/<media_id>')
def serve_media(media_id):
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], media_id)
    if os.path.exists(file_path):
        return send_from_directory('cache', media_id)
    return jsonify({'error': 'Файл не найден'}), 404

@app.route('/api/pending_posts')
@log
@mod
def get_pending_posts():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM to_check ORDER BY created_time ASC')
    posts = cursor.fetchall()
    conn.close()
    
    posts_list = []
    for post in posts:
        status = post['moderation_status']
        approved_count = status.count('1')
        posts_list.append({
            'id': post['id'],
            'group_name': post['group_name'],
            'text': post['text'],
            'media': media_dec(post['media']),
            'status': status,
            'approved_count': approved_count,
            'created_time': post['created_time']
        })
    return jsonify(posts_list)

@app.route('/api/approve_post/<int:post_id>', methods=['POST'])
@log
@mod
def approve_post(post_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM to_check WHERE id = ?', (post_id,))
    post = cursor.fetchone()
    
    if not post:
        conn.close()
        return jsonify({'error': 'Пост не найден'}), 404
    
    status = list(post['moderation_status'])
    for i in range(len(status)):
        if status[i] == '0':
            status[i] = '1'
            break
    
    new_status = ''.join(status)
    cursor.execute('UPDATE to_check SET moderation_status = ? WHERE id = ?', (new_status, post_id))
    
    if new_status == '111':
        cursor.execute(
            '''INSERT INTO posts (group_name, text, media, time, reactions) 
               VALUES (?, ?, ?, ?, NULL)''',
            (post['group_name'], post['text'], post['media'], post['created_time'])
        )
        cursor.execute('DELETE FROM to_check WHERE id = ?', (post_id,))
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': f'Одобрено {new_status.count("1")}/3', 'published': new_status == '111'})

@app.route('/api/reject_post/<int:post_id>', methods=['POST'])
@log
@mod
def reject_post(post_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT media FROM to_check WHERE id = ?', (post_id,))
    post = cursor.fetchone()
    
    if post and post['media']:
        media_ids = media_dec(post['media'])
        for media_id in media_ids:
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], media_id)
            if os.path.exists(file_path):
                os.remove(file_path)
    
    cursor.execute('DELETE FROM to_check WHERE id = ?', (post_id,))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': 'Пост отклонен'})

@app.route('/api/edit_post/<int:post_id>', methods=['PUT'])
@log
@mod
def edit_post(post_id):
    data = request.get_json()
    text = data.get('text', '').strip()
    media_ids = data.get('media', [])
    
    if len(text) > 2000:
        return jsonify({'error': 'Текст не должен превышать 2000 символов'}), 400
    if not text:
        return jsonify({'error': 'Текст обязателен'}), 400
    if len(media_ids) > 10:
        return jsonify({'error': 'Максимум 10 медиа'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT media FROM to_check WHERE id = ?', (post_id,))
    pending_post = cursor.fetchone()
    
    if pending_post:
        old_media = media_dec(pending_post['media']) if pending_post['media'] else []
        new_media = media_ids
        
        removed_media = [m for m in old_media if m not in new_media]
        for media_id in removed_media:
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], media_id)
            if os.path.exists(file_path):
                os.remove(file_path)
        
        cursor.execute('UPDATE to_check SET text = ?, media = ? WHERE id = ?', 
                       (text, media_enc(media_ids), post_id))
    else:
        cursor.execute('SELECT media FROM posts WHERE id = ?', (post_id,))
        published_post = cursor.fetchone()
        
        if published_post:
            old_media = media_dec(published_post['media']) if published_post['media'] else []
            new_media = media_ids
            
            removed_media = [m for m in old_media if m not in new_media]
            for media_id in removed_media:
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], media_id)
                if os.path.exists(file_path):
                    os.remove(file_path)
            
            cursor.execute('UPDATE posts SET text = ?, media = ? WHERE id = ?', 
                           (text, media_enc(media_ids), post_id))
        else:
            conn.close()
            return jsonify({'error': 'Пост не найден'}), 404
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': 'Пост обновлен'})

@app.route('/api/delete_post/<int:post_id>', methods=['DELETE'])
@log
@mod
def delete_post(post_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT media FROM to_check WHERE id = ?', (post_id,))
    pending_post = cursor.fetchone()
    
    if pending_post:
        if pending_post['media']:
            media_ids = media_dec(pending_post['media'])
            for media_id in media_ids:
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], media_id)
                if os.path.exists(file_path):
                    os.remove(file_path)
        
        cursor.execute('DELETE FROM to_check WHERE id = ?', (post_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Пост удален'})
    
    cursor.execute('SELECT media FROM posts WHERE id = ?', (post_id,))
    published_post = cursor.fetchone()
    
    if published_post:
        if published_post['media']:
            media_ids = media_dec(published_post['media'])
            for media_id in media_ids:
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], media_id)
                if os.path.exists(file_path):
                    os.remove(file_path)
        
        cursor.execute('DELETE FROM posts WHERE id = ?', (post_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Пост удален'})
    
    conn.close()
    return jsonify({'error': 'Пост не найден'}), 404

@app.route('/api/user_info')
@log
def get_user_info():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT user_id, name, studgroup, role FROM users WHERE user_id = ?', (session['user_id'],))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        return jsonify({'error': 'Пользователь не найден'}), 404
    
    return jsonify({
        'user_id': user['user_id'],
        'name': user['name'],
        'studgroup': user['studgroup'],
        'role': user['role']
    })

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    login = data.get('login')
    password = data.get('password')
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE login = ? AND password = ?', (login, password))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        session['user_id'] = user['user_id']
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'Неверный логин или пароль'}), 401

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True})

@app.route('/api/groups', methods=['GET'])
def get_groups():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT name, avatar FROM groups')
    groups_data = cursor.fetchall()
    conn.close()
    return jsonify([{'name': g['name'], 'avatar': g['avatar']} for g in groups_data])

if __name__ == '__main__':
    app.run(debug=True)