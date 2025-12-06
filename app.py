from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from database import init_db, get_db_connection
import random
import time

app = Flask(__name__)
app.secret_key = 'your_super_secret_key' # 보안을 위해 실제 배포 시 복잡한 값으로 변경해야 함

# DB 초기화
init_db()

# --- 사용자 인증 및 세션 관리 ---

@app.before_request
def check_session_timeout():
    # 1시간 동안 활동이 없으면 로그아웃
    if 'user_id' in session and time.time() - session.get('last_activity', 0) > 3600:
        session.pop('user_id', None)
        flash('세션이 만료되어 로그아웃되었습니다.', 'info')
        return redirect(url_for('login'))
    session['last_activity'] = time.time()

def login_required(f):
    def wrap(*args, **kwargs):
        if 'user_id' not in session:
            flash('로그인이 필요합니다.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    wrap.__name__ = f.__name__
    return wrap

def admin_required(f):
    def wrap(*args, **kwargs):
        if 'is_admin' not in session or not session['is_admin']:
            flash('관리자만 접근할 수 있습니다.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    wrap.__name__ = f.__name__
    return wrap

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['is_admin'] = bool(user['is_admin'])
            session['last_activity'] = time.time()
            flash(f'{user["username"]}님, 환영합니다!', 'success')
            return redirect(url_for('index'))
        else:
            flash('아이디 또는 비밀번호가 올바르지 않습니다.', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        student_id = request.form['student_id']
        username = request.form['username']
        password = request.form['password']
        hashed_password = generate_password_hash(password)
        
        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO users (name, student_id, username, password_hash) VALUES (?, ?, ?, ?)",
                (name, student_id, username, hashed_password)
            )
            conn.commit()
            flash('회원가입이 완료되었습니다. 로그인해 주세요.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('이미 존재하는 아이디 또는 학번입니다.', 'danger')
        finally:
            conn.close()
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('로그아웃되었습니다.', 'info')
    return redirect(url_for('login'))

# --- 메인 기능 및 랭킹 ---

@app.route('/')
@login_required
def index():
    return render_template('index.html', username=session['username'])

@app.route('/ranking')
@login_required
def ranking():
    conn = get_db_connection()
    # 랭킹: 최고 점수(highest_score) 기준 내림차순, 동점 시 시험을 먼저 본 사람이 상위 랭크(id가 낮을수록 먼저 가입/등록)
    users = conn.execute(
        "SELECT name, student_id, highest_score, username FROM users WHERE is_admin = 0 ORDER BY highest_score DESC, id ASC"
    ).fetchall()
    conn.close()
    return render_template('ranking.html', users=users)

# --- 학습 모드 ---

@app.route('/practice')
@login_required
def practice():
    conn = get_db_connection()
    problems = conn.execute("SELECT id, question, answer FROM problems ORDER BY id").fetchall()
    conn.close()
    return render_template('practice.html', problems=problems)

# --- 시험 모드 (핵심 로직) ---

@app.route('/test', methods=['GET', 'POST'])
@login_required
def test():
    if request.method == 'GET':
        conn = get_db_connection()
        problems = conn.execute("SELECT id, question, answer FROM problems").fetchall()
        conn.close()
        
        if len(problems) < 7:
            flash('시험을 시작할 수 없습니다. 문제가 최소 7개 이상 필요합니다.', 'danger')
            return redirect(url_for('index'))
        
        # 7문제 랜덤 출제
        test_problems = random.sample(problems, 7)
        
        # 시험 문제를 세션에 저장 (정답 포함)
        session['test_data'] = [{'id': p['id'], 'question': p['question'], 'answer': p['answer']} for p in test_problems]
        session['test_start_time'] = time.time()
        
        # 정답을 제외하고 템플릿에 전달
        display_problems = [{'id': p['id'], 'question': p['question']} for p in test_problems]
        return render_template('test.html', problems=display_problems, time_limit_seconds=600) # 10분 = 600초

    elif request.method == 'POST':
        if 'test_data' not in session or 'test_start_time' not in session:
            flash('유효하지 않은 시험 시도입니다.', 'danger')
            return redirect(url_for('index'))

        time_elapsed = time.time() - session.pop('test_start_time')
        test_problems = session.pop('test_data')
        
        if time_elapsed > 600: # 10분 초과
            flash(f'시험 시간(10분)을 초과하여 점수가 기록되지 않았습니다. ({int(time_elapsed)}초 경과)', 'danger')
            return redirect(url_for('index'))
            
        score = 0
        results = []
        
        for problem in test_problems:
            user_answer = request.form.get(f"answer_{problem['id']}", "").strip()
            # 대소문자 구분 없이 비교
            is_correct = user_answer.lower() == problem['answer'].strip().lower()
            
            if is_correct:
                score += 1
                
            results.append({
                'question': problem['question'],
                'user_answer': user_answer,
                'correct_answer': problem['answer'],
                'is_correct': is_correct
            })
            
        final_score = score * (100 // 7) # 7문제 기준 (약 14점씩), 총점 100점 근사
        
        # 최고 점수 갱신 (무제한 시도, 가장 높은 점수 등록)
        conn = get_db_connection()
        current_user = conn.execute("SELECT highest_score FROM users WHERE id = ?", (session['user_id'],)).fetchone()
        
        if current_user and final_score > current_user['highest_score']:
            conn.execute(
                "UPDATE users SET highest_score = ? WHERE id = ?",
                (final_score, session['user_id'])
            )
            conn.commit()
            flash(f'최고 점수({current_user["highest_score"]}점)를 갱신하여 {final_score}점으로 랭킹이 업데이트되었습니다!', 'success')
        else:
            flash(f'이번 시험 점수 {final_score}점은 최고 점수({current_user["highest_score"]}점)보다 낮아 랭킹이 갱신되지 않았습니다.', 'info')
        
        conn.close()
        
        # 시험 결과와 정답을 즉시 공개
        return render_template('test_result.html', score=final_score, total=7, results=results)

# --- 관리자 기능 ---

@app.route('/admin')
@admin_required
def admin_page():
    conn = get_db_connection()
    users = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    problems = conn.execute("SELECT * FROM problems ORDER BY id").fetchall()
    conn.close()
    return render_template('admin.html', users=users, problems=problems)

# 1. 문제 관리 (추가/수정/삭제)
@app.route('/admin/problem/<action>', methods=['POST'])
@admin_required
def manage_problem(action):
    conn = get_db_connection()
    try:
        if action == 'add':
            question = request.form['question']
            answer = request.form['answer']
            conn.execute(
                "INSERT INTO problems (question, answer) VALUES (?, ?)",
                (question, answer)
            )
            flash('문제가 성공적으로 추가되었습니다.', 'success')
            
        elif action == 'delete':
            problem_id = request.form['id']
            conn.execute("DELETE FROM problems WHERE id = ?", (problem_id,))
            flash('문제가 성공적으로 삭제되었습니다.', 'success')
            
        elif action == 'edit':
            problem_id = request.form['id']
            question = request.form['question']
            answer = request.form['answer']
            conn.execute(
                "UPDATE problems SET question = ?, answer = ? WHERE id = ?",
                (question, answer, problem_id)
            )
            flash('문제가 성공적으로 수정되었습니다.', 'success')
            
        conn.commit()
    except Exception as e:
        flash(f'문제 관리 오류 발생: {e}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('admin_page'))

# 2. 사용자 계정 관리 (추가/수정/삭제)
@app.route('/admin/user/<action>', methods=['POST'])
@admin_required
def manage_user(action):
    conn = get_db_connection()
    try:
        if action == 'add':
            # 계정 추가 (회원가입 로직과 유사)
            name = request.form['name']
            student_id = request.form['student_id']
            username = request.form['username']
            password = request.form['password']
            is_admin = 1 if 'is_admin' in request.form else 0
            
            if not password:
                 flash('비밀번호는 필수 입력 항목입니다.', 'danger')
                 return redirect(url_for('admin_page'))
                 
            hashed_password = generate_password_hash(password)
            conn.execute(
                "INSERT INTO users (name, student_id, username, password_hash, is_admin) VALUES (?, ?, ?, ?, ?)",
                (name, student_id, username, hashed_password, is_admin)
            )
            flash('사용자 계정이 성공적으로 추가되었습니다.', 'success')
            
        elif action == 'delete':
            user_id = request.form['id']
            if user_id == str(session['user_id']):
                flash('자기 자신의 계정은 삭제할 수 없습니다.', 'danger')
            else:
                conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
                flash('사용자 계정이 성공적으로 삭제되었습니다.', 'success')
            
        elif action == 'edit':
            # 계정 수정
            user_id = request.form['id']
            name = request.form['name']
            student_id = request.form['student_id']
            username = request.form['username']
            new_password = request.form['password']
            is_admin = 1 if 'is_admin' in request.form else 0
            
            sql = "UPDATE users SET name = ?, student_id = ?, username = ?, is_admin = ?"
            params = [name, student_id, username, is_admin]
            
            # 비밀번호 필드가 채워져 있다면 비밀번호도 업데이트
            if new_password:
                hashed_password = generate_password_hash(new_password)
                sql += ", password_hash = ?"
                params.append(hashed_password)
            
            sql += " WHERE id = ?"
            params.append(user_id)
            
            conn.execute(sql, tuple(params))
            flash('사용자 계정이 성공적으로 수정되었습니다.', 'success')
            
        conn.commit()
    except sqlite3.IntegrityError:
        flash('학번 또는 아이디가 중복되어 수정/추가할 수 없습니다.', 'danger')
    except Exception as e:
        flash(f'사용자 관리 오류 발생: {e}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('admin_page'))


if __name__ == '__main__':
    # Kali Linux 환경에서 외부 접속을 위해 host='0.0.0.0' 설정
    app.run(debug=True, host='0.0.0.0', port=5000)
