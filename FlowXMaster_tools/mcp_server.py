import os
import logging
from datetime import datetime
from pathlib import Path

# Using FastMCP as specified by the user
# from mcp.server.fastmcp import FastMCP
from config import LOG_DIR
from src.server import mcp


# ================== 初始化和环境配置 ==================


# 1. 初始化logging设置
save_log = True    # 是否保存日志到文件

# 初始化 logging 配置（先调用 basicConfig 设置控制台输出）
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

if save_log:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = f"FlowMaster_tools_{timestamp}.log"
    # 添加log文件处理器，将日志保存到 'FlowMaster_tools.log' 文件
    file_handler = logging.FileHandler(LOG_DIR / log_filename)
    file_handler.setLevel(logging.INFO)
    # 为文件处理器设置相同的格式器
    logging.getLogger().addHandler(file_handler)
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(formatter)
    # logging.getLogger().addHandler(file_handler)
# logging.info("Logging is set up.")


# ================== 导入 MCP 工具 ==================
### `generate_3d_model_from_image` (根据图片生成三维模型)
from tools.gain_3d_model import generate_3d_model_from_image

# FIXME: 有许多个_create_log_summary() 看看能不能用 LogSummarizer 进行合并
# TODO: 该函数重复定义, 在refine_mesh.py中改名为 _create_log_summary_detailed()
# def _create_log_summary(log_text: str, max_summary_lines: int = 50, max_summary_chars: int = 2000) -> str:
#     """
#     Creates a condensed summary of a log, including errors, warnings, and the last few lines.

#     This optimized version includes more specific keywords to catch common OpenFOAM
#     configuration and boundary condition errors.
#     """
#     lines = log_text.splitlines()
#     critical_summary_lines = []
    
#     # 增强的错误/警告关键字列表，包括常见的配置和边界条件错误
#     error_warning_keywords = [
#         "error", "fatal", "failed", "warning", "exception", "returncode",
#         "unknown patch field type", # 边界条件类型错误
#         "unknown patch",              # 边界名称错误或缺失
#         "cannot find dictionary",   # 字典文件缺失
#         "is undefined in dictionary",# 参数缺失
#         "bad entry",                  # 配置文件格式错误
#         "incorrect number of cell", # 网格错误
#         "divergence",                 # 求解器发散
#         "terminated with signal"      # 进程异常终止
#     ]
    
#     # 细化的排除列表，用于去除OpenFOAM启动和常规运行时的噪音
#     log_exclusion_phrases = [
#         # --- OpenFOAM 通用启动和横幅信息 ---
#         "OpenFOAM",
#         "| ========= ",
#         "|     \\  /    O peration",
#         "|    \\ /   A nd",
#         "Build ", "Arch ", "Exec ", "Date ", "Host ", "PID ",
#         "in file POSIX.C at line",
#         "trapFpe: Floating point exception trapping enabled", # 浮点异常捕获信息，非错误
        
#         # --- snappyHexMesh 诊断信息 ---
#         "Checking faces in error :",
#         "Displacement scaling for error reduction set to 0.",
#         "errorReduction",
#         "Restoring neighbours of faces in error.",
#         "These will be restored to their original faces.",
        
#         # --- 求解器常规输出 ---
#         "Time =",
#         "smoothSolver: Solving for",
#         "GAMG: Solving for",
#         "Finalising parallel run",
#         "PISO loop", "SIMPLE loop",
#         "MCorr loop",
#         "Solving for",
#         "DILUPBiCG",
#         "DICPrecond",
        
#         # --- 后处理和I/O信息 ---
#         "Create mesh for time =",
#         "VTK mesh topology:",
#         "Wrote in",
#         "End:",
#         "Initial memory",
#         "Final memory"
#     ]

#     # 首先，筛选出所有包含错误/警告关键字的行
#     for line in lines:
#         contains_error_keyword = any(keyword in line.lower() for keyword in error_warning_keywords)
#         contains_exclusion_phrase = any(phrase in line for phrase in log_exclusion_phrases)

#         if contains_error_keyword and not contains_exclusion_phrase:
#             critical_summary_lines.append(line)
    
#     # 其次，添加日志末尾的几行，以提供上下文
#     last_lines = []
#     # 确保只添加不包含在排除列表中的最后几行
#     for line in reversed(lines):
#         if not any(phrase in line for phrase in log_exclusion_phrases):
#             last_lines.insert(0, line)
#             if len(last_lines) >= 15: # 最多添加15行作为上下文
#                 break

#     # 合并关键行和上下文，并去重
#     combined_lines = list(set(critical_summary_lines + last_lines))
#     # 保持原始日志的顺序，重新排序
#     combined_lines.sort(key=lambda x: lines.index(x) if x in lines else 0)

#     # 格式化输出
#     if critical_summary_lines and last_lines:
#         summary_text = "\n".join(critical_summary_lines) + "\n\n--- 最后日志行 (Last Log Lines) ---\n" + "\n".join(last_lines)
#     else:
#         summary_text = "\n".join(combined_lines)

#     # 截断以控制总字符数
#     if len(summary_text) > max_summary_chars:
#         summary_text = summary_text[:max_summary_chars] + "\n... (Log summary truncated for brevity)"
    
#     return summary_text.strip()


### `extract_pdf_text` (从PDF中提取文字)
from tools.extract_text import extract_pdf_text


### `parse_simulation_conditions` (解析仿真工况, 生成openfoam算例的简单描述、求解器等基本信息)
from tools.parse_simulation_conditions import parse_simulation_conditions


### `process_mesh_and_extract_boundaries` (把.msh网格转变为OpenFOAM格式, 并修改'patch->empty'和提取边界条件)
from tools.process_mesh import process_mesh_and_extract_boundaries


### `generate_snappy_mesh_from_stl` (用snappyHexMesh生成细化网格)
from tools.refine_mesh import generate_snappy_mesh_from_stl  # _create_log_summary()重复定义，函数里面改名为 _create_log_summary_detailed()


### `auto_configure_openfoam_case`
from tools.config_openfoam_case import auto_configure_openfoam_case


### `retrieve_of_case_template`
from tools.retrive_OF_case_template import retrieve_of_case_template


### `manage_openfoam_case_files` (整合工具)
from tools.manage_openfoam_case import manage_openfoam_case_files


# TODO: 该函数重复定义, 在run_openfoam_case.py中改名为 _create_log_summary_simple()
# def _create_log_summary(log_content: str) -> str:
#     """A placeholder for a function that summarizes the log content."""
#     # This is a simple implementation. A real implementation might use
#     # regex to find key phrases like 'Finalising parallel run' or 'Time = ...'
#     if not log_content:
#         return "Log is empty or not available."
    
#     lines = log_content.strip().split('\n')
    
#     # Check for errors
#     if "FOAM FATAL ERROR" in log_content:
#         return "Simulation failed with a fatal OpenFOAM error."
#     if "Error" in log_content:
#         return "Simulation failed with an unspecified error."

#     # Look for the last few time steps to summarize progress
#     time_lines = [line for line in lines if "Time = " in line]
#     if time_lines:
#         last_time_line = time_lines[-1].strip()
#         summary = f"Simulation ran successfully. Last logged time step: {last_time_line}"
#         return summary
    
#     return "Simulation completed, but log summary could not be generated."


### `run_openfoam_simulation` ()
from tools.run_openfoam_case import run_openfoam_simulation


### `get_openfoam_case_file_structure`
from tools.get_OF_case_file_structure import get_openfoam_case_file_structure


### `perform_web_search`
from tools.web_search import perform_web_search

### `paraview相关的MCP工具`
from tools.post_process_with_paraview import show_model_mesh, show_stl_model, post_process_openfoam_results


import threading
import time
def send_heartbeat_thread():
    """
    在单独的线程中运行心跳日志。
    注意：这只能保持 Python 进程活跃，无法直接防止 SSE 网络连接超时。
    """
    while True:
        try:
            logging.info("Sending heartbeat (process alive)...")
            time.sleep(30)
        except Exception as e:
            logging.error(f"Heartbeat thread error: {e}")
            break

if __name__ == "__main__":
    logging.info("Starting ChatCFD MCP Tools server...")

    # 使用守护线程启动心跳，这样主程序退出时线程也会自动退出
    heartbeat_thread = threading.Thread(target=send_heartbeat_thread, daemon=True)
    heartbeat_thread.start()
    
    # 直接运行 mcp.run，它会管理自己的事件循环
    mcp.run(transport="sse")