from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
import os
import shutil
import zipfile
import subprocess
from dotenv import load_dotenv
from functools import wraps

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'default_secret_key')
APP_PASSWORD = os.getenv('APP_PASSWORD', 'admin')
RCLONE_REMOTE = os.getenv('RCLONE_REMOTE', 'gdrive')

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        password = request.form.get('password')
        if password == APP_PASSWORD:
            session['logged_in'] = True
            return redirect(url_for('index'))
        else:
            flash('密码错误', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.route('/api/list_files', methods=['GET'])
@login_required
def list_files():
    directory = request.args.get('path')
    if not directory or not os.path.isdir(directory):
        return jsonify({'error': '无效的目录路径'}), 400

    try:
        files = []
        dirs = []
        for entry in os.scandir(directory):
            if entry.is_file():
                files.append(entry.name)
            elif entry.is_dir():
                dirs.append(entry.name)
        return jsonify({'files': sorted(files), 'dirs': sorted(dirs)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/move_file', methods=['POST'])
@login_required
def move_file():
    data = request.json
    source_dir = data.get('source_dir')
    filename = data.get('filename')
    dest_dir = data.get('dest_dir')

    if not source_dir or not filename:
         return jsonify({'error': '源目录或文件名未指定'}), 400
    
    file_path = os.path.join(source_dir, filename)

    if not os.path.exists(file_path):
        return jsonify({'error': '源文件不存在'}), 400
    if not dest_dir:
        return jsonify({'error': '目标目录未指定'}), 400
    
    if not os.path.exists(dest_dir):
        try:
            os.makedirs(dest_dir)
        except Exception as e:
            return jsonify({'error': f'无法创建目标目录: {str(e)}'}), 500

    try:
        filename = os.path.basename(file_path)
        dest_path = os.path.join(dest_dir, filename)
        
        # 处理重名文件，自动重命名
        base, ext = os.path.splitext(filename)
        counter = 1
        while os.path.exists(dest_path):
            dest_path = os.path.join(dest_dir, f"{base}_{counter}{ext}")
            counter += 1

        shutil.move(file_path, dest_path)
        return jsonify({'success': True, 'new_path': dest_path})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/create_folder', methods=['POST'])
@login_required
def create_folder():
    data = request.json
    parent_dir = data.get('parent_dir')
    folder_name = data.get('folder_name')

    if not parent_dir or not folder_name:
        return jsonify({'error': '父目录或文件夹名未指定'}), 400

    new_folder_path = os.path.join(parent_dir, folder_name)
    
    if os.path.exists(new_folder_path):
        return jsonify({'error': '文件夹已存在'}), 400

    try:
        os.makedirs(new_folder_path)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/delete_item', methods=['POST'])
@login_required
def delete_item():
    data = request.json
    path = data.get('path')
    item_type = data.get('type') # 'file' or 'dir'

    if not path or not os.path.exists(path):
        return jsonify({'error': '路径不存在'}), 400

    try:
        if item_type == 'dir':
            shutil.rmtree(path)
        else:
            os.remove(path)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def _remote_dest_for(task_dir, data):
    """根据任务目录与请求参数推导 rclone 远程目标路径。"""
    remote = (data.get('remote') or RCLONE_REMOTE).strip()
    remote_subdir = data.get('remote_subdir')
    if remote_subdir is None:
        remote_subdir = os.path.basename(os.path.normpath(task_dir))
    remote_subdir = remote_subdir.strip().strip('/')
    if remote_subdir:
        return f"{remote}:{remote_subdir}/clean.zip"
    return f"{remote}:clean.zip"

@app.route('/api/zip_cleaned', methods=['POST'])
@login_required
def zip_cleaned():
    data = request.json or {}
    task_dir = (data.get('task_dir') or '').strip()

    if not task_dir or not os.path.isdir(task_dir):
        return jsonify({'error': '无效的任务目录'}), 400

    cleaned_dir = os.path.join(task_dir, 'cleaned')
    if not os.path.isdir(cleaned_dir):
        return jsonify({'error': f'未找到 cleaned 目录: {cleaned_dir}'}), 400

    zip_path = os.path.join(task_dir, 'clean.zip')

    try:
        if os.path.exists(zip_path):
            os.remove(zip_path)
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, _dirs, files in os.walk(cleaned_dir):
                for name in files:
                    file_path = os.path.join(root, name)
                    arcname = os.path.relpath(file_path, task_dir)
                    zf.write(file_path, arcname)
    except Exception as e:
        return jsonify({'error': f'压缩失败: {str(e)}'}), 500

    return jsonify({
        'success': True,
        'zip_path': zip_path,
        'size': os.path.getsize(zip_path),
    })

@app.route('/api/rclone_upload', methods=['POST'])
@login_required
def rclone_upload():
    data = request.json or {}
    task_dir = (data.get('task_dir') or '').strip()

    if not task_dir or not os.path.isdir(task_dir):
        return jsonify({'error': '无效的任务目录'}), 400

    zip_path = os.path.join(task_dir, 'clean.zip')
    if not os.path.isfile(zip_path):
        return jsonify({'error': '未找到 clean.zip，请先执行压缩'}), 400

    remote_dest = _remote_dest_for(task_dir, data)

    try:
        result = subprocess.run(
            ['rclone', 'copyto', zip_path, remote_dest],
            capture_output=True, text=True, timeout=1800
        )
    except FileNotFoundError:
        return jsonify({'error': '未找到 rclone 命令，请确认服务器已安装并配置 rclone'}), 500
    except subprocess.TimeoutExpired:
        return jsonify({'error': 'rclone 上传超时'}), 504
    except Exception as e:
        return jsonify({'error': f'上传失败: {str(e)}'}), 500

    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or f'退出码 {result.returncode}'
        return jsonify({'error': f'rclone 上传失败: {detail}'}), 500

    return jsonify({
        'success': True,
        'remote_dest': remote_dest,
        'size': os.path.getsize(zip_path),
    })

if __name__ == '__main__':
    app.run(debug=True, port=5000)
