import sqlite3
from werkzeug.security import generate_password_hash

DB_NAME = 'quiz_db.db'

# 요청하신 리눅스 명령어 문제 20개
INITIAL_PROBLEMS = [
    ("현재 작업 디렉토리의 파일 목록을 확인하는 명령어는?", "ls"),
    ("파일의 내용을 화면에 출력하는 명령어는?", "cat"),
    ("현재 디렉토리를 변경하는 명령어는?", "cd"),
    ("새로운 디렉토리를 생성하는 명령어는?", "mkdir"),
    ("파일이나 디렉토리를 삭제하는 명령어는?", "rm"),
    ("파일이나 디렉토리를 복사하는 명령어는?", "cp"),
    ("파일이나 디렉토리의 이름을 변경하거나 이동하는 명령어는?", "mv"),
    ("현재 로그인된 사용자 이름을 확인하는 명령어는?", "whoami"),
    ("현재 시스템의 날짜와 시간을 출력하는 명령어는?", "date"),
    ("현재 실행 중인 프로세스 목록을 확인하는 명령어는?", "ps"),
    ("시스템의 CPU, 메모리 사용량을 실시간으로 보여주는 명령어는?", "top"),
    ("원격 서버에 보안 접속하는 명령어는?", "ssh"),
    ("데비안 계열에서 패키지 설치 및 관리 명령어는?", "apt"),
    ("파일이나 디렉토리에 대한 접근 권한을 변경하는 명령어는?", "chmod"),
    ("파일의 소유자를 변경하는 명령어는?", "chown"),
    ("사용자가 입력한 명령어의 위치(경로)를 찾는 명령어는?", "which"),
    ("사용자 매뉴얼 페이지를 보는 명령어는?", "man"),
    ("네트워크 연결 상태를 확인하는 명령어는?", "netstat"),
    ("웹 페이지의 내용을 다운로드하는 명령어는?", "wget"),
    ("시스템을 종료하거나 재부팅하는 명령어는?", "shutdown"),
]

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    
    # 1. 사용자 테이블 (is_admin, highest_score 포함)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            student_id TEXT UNIQUE NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin BOOLEAN NOT NULL DEFAULT 0,
            highest_score INTEGER NOT NULL DEFAULT 0
        );
    ''')
    
    # 2. 문제 테이블
    conn.execute('''
        CREATE TABLE IF NOT EXISTS problems (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            answer TEXT NOT NULL
        );
    ''')
    
    # 관리자 계정 생성 (ID: admin, PW: password)
    admin_username = 'admin'
    admin_password = 'password'
    
    # 관리자 계정이 없으면 추가
    cursor = conn.execute("SELECT id FROM users WHERE username = ?", (admin_username,))
    if cursor.fetchone() is None:
        hashed_password = generate_password_hash(admin_password)
        conn.execute(
            "INSERT INTO users (name, student_id, username, password_hash, is_admin) VALUES (?, ?, ?, ?, ?)",
            ('관리자', '99999999', admin_username, hashed_password, 1)
        )
    
    # 문제가 없으면 초기 문제 20개 추가
    cursor = conn.execute("SELECT COUNT(*) FROM problems")
    if cursor.fetchone()[0] == 0:
        for question, answer in INITIAL_PROBLEMS:
            conn.execute(
                "INSERT INTO problems (question, answer) VALUES (?, ?)",
                (question, answer)
            )

    conn.commit()
    conn.close()

if __name__ == '__main__':
    # 이 파일을 직접 실행하여 DB 초기화
    init_db()
    print(f"데이터베이스 파일 '{DB_NAME}'이(가) 생성/초기화되었습니다.")
    print("관리자 계정: admin / password")
