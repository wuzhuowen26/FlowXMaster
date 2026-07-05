#!/bin/bash

# =========================================================
#  脚本: run_mcp_server.sh
#  描述: 该脚本用于配置环境变量并启动 FastMCP 服务器
# =========================================================

# --- 1. 配置 OpenFOAM 环境变量 ---
# source "$OPENFOAM_DIR/etc/bashrc" 这一行可以根据你的 OpenFOAM 版本进行修改
: "${OPENFOAM_DIR:?Set OPENFOAM_DIR before running this script}"
source "$OPENFOAM_DIR/etc/bashrc"
export OPENFOAM_PATH="${OPENFOAM_PATH:-$OPENFOAM_DIR}"

# --- 2. 配置 OMPI 环境变量 (如果你需要) ---
export OMPI_ALLOW_RUN_AS_ROOT="${OMPI_ALLOW_RUN_AS_ROOT:-1}"
export OMPI_ALLOW_RUN_AS_ROOT_CONFIRM="${OMPI_ALLOW_RUN_AS_ROOT_CONFIRM:-1}"

# --- 3. 配置 Bohrium 环境变量 ---
export HTTP_PLUGIN_TYPE="${HTTP_PLUGIN_TYPE:-bohrium}"
export BOHRIUM_USERNAME="${BOHRIUM_USERNAME:-}"
export BOHRIUM_PASSWORD="${BOHRIUM_PASSWORD:-}"
export BOHRIUM_PROJECT_ID="${BOHRIUM_PROJECT_ID:-}"

# --- 4. 配置 API 密钥 ---
export GLM_API_KEY="${GLM_API_KEY:-}"
export MESHY_API_KEY="${MESHY_API_KEY:-}"

# --- 5. 激活 Conda 或其他虚拟环境 ---
source activate "${CONDA_ENV_NAME:-OA}"
# --- 6. 启动 Python 脚本 ---
# 确保你是在脚本所在的目录下执行，或者使用绝对路径
echo "正在启动 mcp_server.py..."
python mcp_server.py

# 脚本执行完毕
echo "脚本执行完成。"