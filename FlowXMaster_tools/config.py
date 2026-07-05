import os
from pathlib import Path
from dotenv import load_dotenv


load_dotenv()


# 1. 路径设置
ROOT_DIR = Path(__file__).parent.resolve()  # .resolve把可能存在的软链接、相对路径段（如 ../）全部解析成规范、绝对的物理路径。
LOG_DIR = ROOT_DIR / "logs"              # logging日志目录
PV_SCRIPT_DIR = ROOT_DIR / "pv_scripts"  # ParaView脚本目录

if os.path.exists(LOG_DIR) == False:
    os.makedirs(LOG_DIR)

# 2. 配置ParaView脚本路径
PV_SHOW_STL_SCRIPT = PV_SCRIPT_DIR / "pv_show_stl.py"
PV_SHOW_MESH_SCRIPT = PV_SCRIPT_DIR / "pv_show_mesh.py"
PV_SHOW_POST_SCRIPT = PV_SCRIPT_DIR / "pv_show_post_png.py"

# 3. 配置 ZhipuAI 和 Meshy API（调用 GLM-4.5V 识别图片用）
GLM_API_KEY = os.environ.get("GLM_API_KEY", "")
Meshy_API_KEY = os.environ.get("MESHY_API_KEY", "")

# 4. 初始化 FastMCP 服务
# mcp = FastMCP("OpenFOAMCFDSimulator", host="0.0.0.0", port=50001)
