#!/bin/bash

# ParaView 5.13.3 完整环境配置脚本
# 结合了服务器端配置和 OSMesa 专用配置的优点

echo "🚀 配置 ParaView 完整环境..."

# 设置 ParaView 根目录
# ParaView root is configured through PARAVIEW_ROOT or PARAVIEW_DIR.
: "${PARAVIEW_ROOT:=${PARAVIEW_DIR:-}}"
: "${PARAVIEW_ROOT:?Set PARAVIEW_ROOT or PARAVIEW_DIR before running this script}"
export PARAVIEW_ROOT
# 检查 ParaView 安装
if [ ! -d "$PARAVIEW_ROOT" ]; then
    echo "❌ 错误: ParaView 安装目录不存在: $PARAVIEW_ROOT"
    exit 1
fi

echo "✅ ParaView 安装目录: $PARAVIEW_ROOT"

# === 核心环境变量设置 ===

# 强制使用 ParaView 的库路径（优先使用自带的 OSMesa）
export LD_LIBRARY_PATH="$PARAVIEW_ROOT/lib:$PARAVIEW_ROOT/lib/mesa:$LD_LIBRARY_PATH"

# Python 路径
export PYTHONPATH="$PARAVIEW_ROOT/lib/python3.10/site-packages:$PYTHONPATH"

# 可执行文件路径
export PATH="$PARAVIEW_ROOT/bin:$PATH"

# === OpenGL 和 Mesa 配置 ===

# 强制使用软件渲染
export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"

# Mesa 版本覆盖
export MESA_GL_VERSION_OVERRIDE="${MESA_GL_VERSION_OVERRIDE:-3.3}"
export MESA_GLSL_VERSION_OVERRIDE="${MESA_GLSL_VERSION_OVERRIDE:-330}"

# ParaView 特定环境变量
export PARAVIEW_USE_OSMESA="${PARAVIEW_USE_OSMESA:-1}"
export PARAVIEW_USE_OFFSCREEN_RENDERING="${PARAVIEW_USE_OFFSCREEN_RENDERING:-1}"

# 强制使用 OSMesa 库
export OSMESA_LIBRARY="$PARAVIEW_ROOT/lib/mesa/libOSMesa.so"

# 设置显示为离屏（避免 X11 问题）
export DISPLAY="${DISPLAY:-:99}"

# === 环境验证 ===

echo ""
echo "🔍 验证环境配置..."

# 检查关键库文件
echo "📦 检查关键库文件："
if [ -f "$OSMESA_LIBRARY" ]; then
    echo "   ✅ OSMesa 库存在: $OSMESA_LIBRARY"
else
    echo "   ❌ OSMesa 库不存在: $OSMESA_LIBRARY"
fi

if [ -f "$PARAVIEW_ROOT/bin/pvpython" ]; then
    echo "   ✅ pvpython 存在: $PARAVIEW_ROOT/bin/pvpython"
else
    echo "   ❌ pvpython 不存在: $PARAVIEW_ROOT/bin/pvpython"
fi

# 检查 ParaView Python 模块
echo "🐍 检查 ParaView Python 模块："
if [ -f "$PARAVIEW_ROOT/lib/python3.10/site-packages/paraview/simple.py" ]; then
    echo "   ✅ ParaView Python 模块存在"
else
    echo "   ❌ ParaView Python 模块不存在"
    exit 1
fi

# 检查 pvpython
echo "⚙️  检查 pvpython："
if command -v pvpython >/dev/null 2>&1; then
    echo "   ✅ pvpython 可用"
    pvpython --version
else
    echo "   ❌ pvpython 不可用"
    exit 1
fi

# === 环境信息显示 ===

echo ""
echo "📋 环境配置完成："
echo "   PARAVIEW_ROOT: $PARAVIEW_ROOT"
echo "   LD_LIBRARY_PATH: $LD_LIBRARY_PATH"
echo "   PYTHONPATH: $PYTHONPATH"
echo "   OSMESA_LIBRARY: $OSMESA_LIBRARY"
echo "   DISPLAY: $DISPLAY"
echo "   LIBGL_ALWAYS_SOFTWARE: $LIBGL_ALWAYS_SOFTWARE"
echo "   MESA_GL_VERSION_OVERRIDE: $MESA_GL_VERSION_OVERRIDE"
echo "   PARAVIEW_USE_OSMESA: $PARAVIEW_USE_OSMESA"

# === 功能测试 ===

echo ""
echo "🧪 测试 ParaView 基本功能..."
python3 -c "
import sys
sys.path.insert(0, '$PARAVIEW_ROOT/lib/python3.10/site-packages')
try:
    import paraview
    print('✅ ParaView 模块导入成功')
    print(f'   版本: {paraview.__version__}')
except Exception as e:
    print(f'❌ ParaView 模块导入失败: {e}')
    sys.exit(1)
"

if [ $? -eq 0 ]; then
    echo ""
    echo "🎉 环境配置成功！现在可以运行 ParaView 脚本了"
    echo ""
    echo "💡 推荐使用方法："
    echo "   1. 设置环境: source setup_paraview_complete.sh"
    echo "   2. 运行脚本: pvpython --force-offscreen-rendering your_script.py"
    echo "   3. 简单测试: pvpython --force-offscreen-rendering test_simple.py"
    echo ""
    echo "💡 如果仍有问题："
    echo "   1. 检查 Mesa 库: sudo apt install libosmesa6-dev libgl1-mesa-dev"
    echo "   2. 使用 xvfb: xvfb-run -a -s '-screen 0 1920x1080x24' pvpython your_script.py"
    echo "   3. 查看详细日志: pvpython --force-offscreen-rendering your_script.py 2>&1 | tee log.txt"
else
    echo "❌ 环境配置失败，请检查上述错误信息"
    exit 1
fi
