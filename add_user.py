import sqlite3

def add_user():
    name = input("Введите имя: ").strip()
    login = input("Введите логин: ").strip()
    password = input("Введите пароль: ").strip()
    

    print("Введите роль (1 - user или 2 - moderator): ")
    chosen = int(input())
    if chosen == 1:
        role = 'user'
    elif chosen == 2:
        role = 'moderator'
    else:
        print('1 или 2')
        return 0
        
    studgroup = input("Введите учебную группу: ").strip() or None

    conn = sqlite3.connect('DB.db')
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO users (name, studgroup, role, login, password) 
            VALUES (?, ?, ?, ?, ?)
        ''', (name, studgroup, role, login, password))
        conn.commit()
        print(f"\nПользователь '{login}' с ролью '{role}' добавлен в базу.")
    except sqlite3.IntegrityError:
        print(f"\nПользователь с логином '{login}' уже существует или другая ошибка.")
    finally:
        conn.close()
        input("\nтыкни энтер и ливай")

if __name__ == '__main__':
    add_user()