#!/bin/bash

# ==========================================
# 配置区域
# ==========================================
PORT=9120
CONDA_ENV="safetensors_move"
PID_FILE="safetensors_move.pid"
LOG_FILE="safetensors_move.log"
# ==========================================

# 1. 检查服务是否已在运行
if [[ -f "$PID_FILE" ]]; then
  OLD_PID="$(cat "$PID_FILE" || true)"
  if [[ -n "${OLD_PID:-}" ]] && kill -0 "$OLD_PID" 2>/dev/null; then
    echo "❌ Service already running. PID=$OLD_PID"
    echo "提示: 如需重启，请先执行 ./stop.sh 或手动 kill $OLD_PID"
    exit 1
  else
    # PID 文件存在但进程不在，清理过期文件
    echo "⚠️  Found stale PID file. Removing..."
    rm -f "$PID_FILE"
  fi
fi

# 2. 初始化 Conda 环境
# 检查常见的 conda.sh 位置
CONDA_SH_LOCATIONS=(
    "/opt/miniconda/etc/profile.d/conda.sh"
    "/opt/anaconda3/etc/profile.d/conda.sh"
    "$HOME/miniconda3/etc/profile.d/conda.sh"
    "$HOME/anaconda3/etc/profile.d/conda.sh"
)

CONDA_SH=""
for loc in "${CONDA_SH_LOCATIONS[@]}"; do
    if [[ -f "$loc" ]]; then
        CONDA_SH="$loc"
        break
    fi
done

if [[ -z "$CONDA_SH" ]]; then
    # 尝试从当前环境变量推断
    if [[ -n "$CONDA_EXE" ]]; then
        CONDA_BASE=$(dirname $(dirname "$CONDA_EXE"))
        if [[ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]]; then
            CONDA_SH="$CONDA_BASE/etc/profile.d/conda.sh"
        fi
    fi
fi

if [[ -z "$CONDA_SH" ]]; then
   echo "❌ conda.sh not found. Please check your conda installation."
   exit 1
fi

# 加载 Conda
source "$CONDA_SH"

# 3. 检查并激活环境
if ! conda env list | grep -q "$CONDA_ENV"; then
    echo "⚠️  Environment '$CONDA_ENV' does not exist."
    echo "🚀 Creating environment '$CONDA_ENV'..."
    conda create -n "$CONDA_ENV" python=3.10 -y
fi

echo "🔄 Activating conda environment: $CONDA_ENV"
conda activate "$CONDA_ENV"

# 4. 安装/检查依赖 (首次运行时有用)
echo "📦 Checking dependencies..."

# 如果 requirements.txt 存在，先尝试批量安装
if [[ -f "requirements.txt" ]]; then
    pip install -r requirements.txt || echo "⚠️  Failed to install from requirements.txt, trying manual install..."
fi

# 手动检查关键依赖，确保不会因为 requirements.txt 问题导致启动失败
# 注意：dotenv 模块对应的包名是 python-dotenv
if ! python -c "import flask" &> /dev/null; then
    echo "⚠️  Flask module not found. Installing..."
    pip install flask
fi

if ! python -c "import dotenv" &> /dev/null; then
    echo "⚠️  python-dotenv module not found. Installing..."
    pip install python-dotenv
fi

if ! python -c "import gunicorn" &> /dev/null; then
    echo "⚠️  Gunicorn module not found. Installing..."
    pip install gunicorn
fi

# 5. 启动服务 (使用 python -m gunicorn 运行 Flask，确保路径正确)
echo "🚀 Starting service on port $PORT..."
# -w 4: 4个工作进程
# -b 0.0.0.0:$PORT: 绑定地址和端口
# --timeout 1800: worker 超时 30 分钟，避免压缩+上传大文件时被提前杀掉
# --access-logfile: 访问日志
# --error-logfile: 错误日志
# app:app : 模块名:应用实例名
nohup python -m gunicorn -w 4 --timeout 1800 -b 0.0.0.0:"$PORT" app:app > "$LOG_FILE" 2>&1 &

NEW_PID=$!
echo "$NEW_PID" > "$PID_FILE"
echo "✅ Service started successfully!"
echo "   PID: $NEW_PID"
echo "   Log: $LOG_FILE"
echo "   URL: http://localhost:$PORT"
