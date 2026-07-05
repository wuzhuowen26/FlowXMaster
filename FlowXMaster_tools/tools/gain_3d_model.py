import os
import io
import sys
import re
import time
import json
import shutil
import logging
import asyncio
import aiohttp
import requests
import subprocess
from pathlib import Path
from typing import TypedDict, Optional, List, Any, Dict

import rembg
import numpy as np
from stl import Mode, mesh
import pyvista as pv
from PIL import Image as PILImage
from zai import ZhipuAiClient

from config import GLM_API_KEY, Meshy_API_KEY
from src.server import mcp


# ========= 定义输出的3D模型信息 =========
class ModelGenerationResult(TypedDict):
    """MeshyImageTo3D 工具的结果结构。"""
    status: str
    message: str
    generated_model_path: Optional[str]
    generated_feature_edges_path: Optional[str]
    log_content: Optional[str]
    log_summary: str
    object_description: Optional[str]
    object_height: Optional[float]
    object_inlet_velocity: Optional[float]
    object_location: Optional[int]
    x_length: Optional[float]
    yz_area: Optional[float]


# ========= 主工具函数 (修正后版本) =========
@mcp.tool()
async def generate_3d_model_from_image(
    image_url1: str,
    output_model_path: str,
    output_edges_path: str,
    image_url2: Optional[str] = None,
    image_url3: Optional[str] = None,
    scale_factor: float = 1.0,
    target_height: Optional[float] = None,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
    origin_z: float = 0.0
) -> ModelGenerationResult:
    """
    从一组图像URL生成OpenFOAM CFD模拟所需的3D模型和特征边文件。

    该工具是整个 CFD 工作流的第一步。它将输入图片转换为两个关键文件：
    1. **一个 .stl 文件**：表示模型的几何形状。
    2. **一个 .eMesh 文件**：用于精细化网格的特征边文件。

    这两个文件将保存到由 `output_model_path` 和 `output_edges_path` 参数指定的本地位置。

    参数：
        image_url1 (str): 第一张图片的 URL（必填）。
        image_url2 (Optional[str]): 第二张图片的 URL（选填）。
        image_url3 (Optional[str]): 第三张图片的 URL（选填）。
        output_model_path (str): 生成的 .stl 3D 模型文件将要保存的完整本地路径。
        output_edges_path (str): 生成的 .eMesh 特征边文件将要保存的完整本地路径。
        scale_factor (float): 可选的全局缩放因子，默认为 1.0。
        target_height (Optional[float]): 可选的目标高度，用于覆盖 scale_factor。
        origin_x (float): 模型在 x 轴上的目标中心位置。
        origin_y (float): 模型在 y 轴上的目标底部位置。
        origin_z (float): 模型在 z 轴上的目标中心位置。

    返回：
        ModelGenerationResult: 包含状态、消息、以及生成的 .stl 模型路径和 .eMesh
        文件路径的字典。这些返回的路径必须作为 `generate_snappy_mesh_from_stl` 工具的
        输入参数，以继续工作流。
    """
    log_summary = "Starting Meshy Image to 3D model and feature edges generation."
    full_log_content = ""
    generated_model_path = None
    generated_feature_edges_path = None
    object_description = None
    object_height = None
    object_inlet_velocity = None
    object_location = None
    x_length = None
    yz_area = None
    
    # 将输入的URL整理成一个列表
    image_urls = [image_url1]
    if image_url2:
        image_urls.append(image_url2)
    if image_url3:
        image_urls.append(image_url3)

    # 检查URL数量
    if not image_urls:
        log_summary = f"Invalid number of input URLs. At least one URL is required."
        return {
            "status": "failure", "message": log_summary, "generated_model_path": None,
            "generated_feature_edges_path": None, "log_content": log_summary,
            "log_summary": log_summary, "object_description": None,
            "object_height": None, "object_inlet_velocity": None,
            "object_location": None, "x_length": None, "yz_area": None
        }

    # 使用第一个URL的域名作为 case_name 的一部分，确保唯一性
    try:
        case_name_from_url = re.sub(r'[^a-zA-Z0-9\-_.]', '', Path(image_urls[0]).stem)
        case_name = f"model_{case_name_from_url}_{int(time.time())}"
    except Exception:
        case_name = f"model_{int(time.time())}"
        
    temp_dir = Path("./temp_meshy") / case_name
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    # 临时文件仍使用临时目录
    temp_obj_path = temp_dir / f"{case_name}.obj"
    temp_vtk_path = temp_dir / f"{case_name}.vtk"

    old_stdout = sys.stdout
    old_stderr = sys.stderr
    redirected_output = io.StringIO()
    sys.stdout = redirected_output
    sys.stderr = redirected_output

    try:
        # 1. 异步下载图片到本地
        local_image_paths = await _download_images_from_urls(image_urls)
        
        if not local_image_paths:
            log_summary = "Image download failed."
            raise RuntimeError(log_summary)

        uploaded_urls = []
        for i, path in enumerate(local_image_paths):
            temp_transparent_image_path = temp_dir / f"{case_name}_transparent_{i}.png"
            logging.info(f"Processing downloaded image {i+1}/{len(local_image_paths)}: {path}")

            try:
                original_image = PILImage.open(path)
                transparent_image = rembg.remove(original_image)
                transparent_image.save(temp_transparent_image_path)
                logging.info(f"Background removed. Transparent image saved to {temp_transparent_image_path}")
            except Exception as e:
                log_summary = f"Background removal for image {path} failed: {e}"
                raise RuntimeError(log_summary)

            uploaded_image_url = _upload_image_to_oss_and_get_url(temp_transparent_image_path)
            if not uploaded_image_url:
                log_summary = f"Image upload failed for image {path}."
                raise RuntimeError(log_summary)

            uploaded_urls.append(uploaded_image_url)

        logging.info(f"Successfully uploaded {len(uploaded_urls)} images.")
        
        # 使用上传后的第一张图片URL进行GLM分析
        if uploaded_urls:
            object_info = _get_object_info_from_image(uploaded_urls[0])
            object_description = object_info.get("description")
            object_height = object_info.get("height")
            object_inlet_velocity = object_info.get("inlet_velocity")
            object_location = object_info.get("location")
            if object_height is not None:
                logging.info(f"Using GLM-4.5V estimated height: {object_height}")
                target_height = float(object_height)
            else:
                logging.warning("GLM-4.5V failed to estimate height. Using original target_height or scale_factor.")
            if object_inlet_velocity is not None:
                logging.info(f"Using GLM-4.5V estimated inlet velocity: {object_inlet_velocity}")
            else:
                logging.warning("GLM-4.5V failed to estimate inlet velocity. Returning None.")
            if object_location is not None:
                logging.info(f"Using GLM-4.5V estimated location: {object_location}")
            else:
                logging.warning("GLM-4.5V failed to estimate location. Returning None.")

        task_id = _create_image_to_3d_task(uploaded_urls)
        if not task_id:
            log_summary = "Meshy task creation failed."
            raise RuntimeError("Meshy task creation failed.")

        obj_download_url = await _poll_task_status(task_id)
        if not obj_download_url:
            log_summary = "Meshy task failed or did not return a valid OBJ URL."
            raise RuntimeError("Meshy task failed.")

        if not await _download_model(obj_download_url, str(temp_obj_path)):
            log_summary = "Model download failed."
            raise RuntimeError("Model download failed.")

        # 核心修正：直接将 STL 文件保存到最终输出路径
        success, x_length, yz_area = _convert_obj_to_stl(str(temp_obj_path), output_model_path,
                                                         scale_factor=scale_factor,
                                                         target_height=target_height,
                                                         origin_x=origin_x, origin_y=origin_y, origin_z=origin_z)

        if not success:
            log_summary = "OBJ to STL conversion and transformation failed."
            raise RuntimeError("OBJ to STL conversion and transformation failed.")
        
        # 这一步是关键：直接将输入参数中的路径作为返回值
        generated_model_path = output_model_path
        logging.info("STL model successfully generated.")
        
        try:
            logging.info(f"Converting STL to VTK using PyVista...")
            stl_mesh = pv.read(generated_model_path)
            stl_mesh.save(str(temp_vtk_path), binary=False)
            logging.info(f"Successfully converted STL to VTK at {temp_vtk_path}")
        except Exception as e:
            log_summary = "STL to VTK conversion failed."
            logging.error(log_summary, exc_info=True)
            raise RuntimeError("STL to VTK conversion failed.")

        # 确保输出文件路径的后缀为.eMesh
        output_edges_path_fixed = Path(output_edges_path).with_suffix('.eMesh')

        # 核心修正：将 eMesh 文件保存到最终输出路径
        if not _convert_vtk_to_emesh_with_openfoam(Path(temp_vtk_path), output_edges_path_fixed):
            log_summary = "eMesh feature edge generation failed."
            logging.warning("eMesh feature edge generation failed, but STL model was successful.")
        else:
            # 这一步是关键：直接将输入参数中的路径作为返回值
            generated_feature_edges_path = str(output_edges_path_fixed)
            logging.info("eMesh feature edges successfully generated.")

        log_summary = "3D model and feature edges generated successfully."

        return {
            "status": "success", "message": log_summary, "generated_model_path": generated_model_path,
            "generated_feature_edges_path": generated_feature_edges_path, "log_content": redirected_output.getvalue(),
            "log_summary": log_summary, "object_description": object_description,
            "object_height": object_height, "object_inlet_velocity": object_inlet_velocity,
            "object_location": object_location, "x_length": x_length, "yz_area": yz_area
        }

    except Exception as e:
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        full_log_content = redirected_output.getvalue() + f"\nError: {e}"
        logging.error(f"Error during 3D model generation: {e}", exc_info=True)
        return {
            "status": "failure", "message": f"Generation failed: {e}",
            "generated_model_path": None, "generated_feature_edges_path": None,
            "log_content": full_log_content, "log_summary": f"Generation failed: {e}",
            "object_description": None, "object_height": None,
            "object_inlet_velocity": None, "object_location": None,
            "x_length": None, "yz_area": None
        }
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        pass
        if 'temp_dir' in locals() and temp_dir.exists():
            shutil.rmtree(temp_dir)
            logging.info("Cleaned up temporary directory.")

#===============================================================================
# Helper functions
#===============================================================================

# 异步下载图片函数
async def _download_images_from_urls(image_urls: List[str]) -> List[Path]:
    """
    异步下载给定URL列表中的图片到固定的 /srv/ 目录，并按 model1.png, model2.png...命名。
    """
    output_dir = Path("/srv")
    if not output_dir.exists():
        output_dir.mkdir(parents=True, exist_ok=True)
    
    local_paths = []
    
    # 使用 aiohttp.ClientSession 来处理异步请求
    async with aiohttp.ClientSession() as session:
        tasks = []
        for i, url in enumerate(image_urls):
            # 限制最多处理三张图片
            if i >= 3:
                logging.warning("Ignoring additional URLs. Only up to 3 images will be processed.")
                break
            
            async def download_task(url, index):
                try:
                    # 尝试猜测文件扩展名，默认为.png
                    file_ext = Path(url).suffix.split('?')[0].lower()
                    if not file_ext or len(file_ext) > 5:
                        file_ext = ".png"

                    # 按固定名称和序号重命名
                    local_path = output_dir / f"model{index + 1}{file_ext}"
                    
                    logging.info(f"Downloading image {index + 1} from {url} to {local_path}...")
                    async with session.get(url) as response:
                        response.raise_for_status()  # 检查HTTP状态码
                        content = await response.read()
                        with open(local_path, 'wb') as f:
                            f.write(content)
                        logging.info(f"Image saved to {local_path}")
                        return local_path
                except aiohttp.ClientError as e:
                    logging.error(f"Failed to download image from {url}: {e}")
                    return None
                except Exception as e:
                    logging.error(f"An error occurred while downloading {url}: {e}")
                    return None

            tasks.append(download_task(url, i))
        
        # 并发执行所有下载任务
        downloaded_paths = await asyncio.gather(*tasks)
        
        # 过滤掉下载失败的None值
        local_paths = [p for p in downloaded_paths if p is not None]

    return local_paths
# 图片上传函数
def _upload_image_to_oss_and_get_url(local_file_path: Path) -> Optional[str]:
    """
    通过调用 'dp-agent artifact upload' 命令将图像上传到 Bohrium 平台，
    并返回其可访问的 URL。
    """
    command = ["dp-agent", "artifact", "upload", "-s", "https", str(local_file_path)]
    logging.info(f"Uploading image via dp-agent: {' '.join(command)}")

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False
        )

        full_output = result.stdout + result.stderr
        logging.info(f"dp-agent upload command output:\n{full_output}")

        if result.returncode != 0:
            logging.error(f"dp-agent upload failed, exit code: {result.returncode}. Error message: {result.stderr}")
            return None

        match = re.search(r'https?://[^\s]+', full_output)
        if match:
            uploaded_url = match.group(0).strip()
            logging.info(f"Successfully parsed uploaded URL: {uploaded_url}")
            return uploaded_url
        else:
            logging.error("dp-agent upload successful but no valid URL found in output. Please check dp-agent output format.")
            return None

    except FileNotFoundError:
        logging.error("Error: 'dp-agent' command not found. Please ensure dp-agent is installed and in PATH.")
        return None
    except Exception as e:
        logging.error(f"Unknown error occurred while executing dp-agent command: {e}", exc_info=True)
        return None

# 用 GLM-4.5V 对上传后的第一张图片URL进行分析
def _get_object_info_from_image(image_url: str) -> Dict[str, Any]:
    """
    调用 GLM-4.5V API 识别图片中的物体，并获取其描述、高度、流场速度以及判断其所处位置。
    """
    logging.info(f"Calling GLM-4.5V to get object info for URL: {image_url}")
    
    task_instruction = """
    识别图片中的物体。请以JSON格式返回结果，包含以下四个键：
    1. "description"：一个字符串，详细描述物体的名称和外观。
    2. "height"：一个浮点数，表示物体的特征高度。
    3. "inlet_velocity"：一个浮点数，表示对该物体进行流场模拟时的特征来流速度，单位为 m/s。如果图片中无法识别该信息，则返回一个合理的默认值，例如 10.0。
    4. "location"：一个字符串，判断对该物体进行流场模拟时，物体是位于陆地("on_land")还是位于空中("in_air")。
    """
    glm_client = ZhipuAiClient(api_key=GLM_API_KEY)

    try:
        response = glm_client.chat.completions.create(
            model="glm-4.5v",
            messages=[
                {
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": image_url
                            }
                        },
                        {
                            "type": "text",
                            "text": task_instruction
                        }
                    ],
                    "role": "user"
                }
            ],
            thinking={
                "type": "enabled"
            }
        )

        response_content = response.choices[0].message.content
        logging.info(f"GLM-4.5V response received:\n{response_content}")
        
        cleaned_content = response_content.replace("<|begin_of_box|>", "").replace("<|end_of_box|>", "").strip()
        result_json = json.loads(cleaned_content)
        
        description = result_json.get("description", "未找到描述信息。")
        height = result_json.get("height", None)
        inlet_velocity = result_json.get("inlet_velocity", 10.0)
        
        location_raw = result_json.get("location", "未知")
        location_output = 0 if location_raw.lower() == "in_air" else 1

        logging.info(f"Parsed object description: {description}")
        logging.info(f"Parsed object height: {height}")
        logging.info(f"Parsed object inlet velocity: {inlet_velocity}")
        logging.info(f"Parsed object location (raw): {location_raw}, mapped to integer: {location_output}")

        return {
            "description": description,
            "height": height,
            "inlet_velocity": inlet_velocity,
            "location": location_output # 返回转换后的整数值
        }
        
    except Exception as e:
        logging.error(f"Failed to get object info from GLM-4.5V: {e}")
        return {
            "description": "API调用失败。",
            "height": None,
            "inlet_velocity": None,
            "location": None # 失败时返回 None
        }

# Meshy API 函数 (修改为支持多URL)
def _create_image_to_3d_task(image_urls: List[str]) -> Optional[str]:
    """
    调用 Meshy API 创建一个新的 multi-image-to-3d 任务并返回任务 ID。
    """
    url = "https://api.meshy.ai/openapi/v1/multi-image-to-3d"

    headers = {
        "Authorization": f"Bearer {Meshy_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "image_urls": image_urls,
        "should_remesh": True,
        "should_texture": False,
        "enable_pbr": False,
        "target_polycount": 100000,
    }

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        result = response.json()
        task_id = result.get('result')
        logging.info(f"Meshy task created successfully, Task ID: {task_id}")
        return task_id
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to create Meshy task: {e}")
        return None

# 查询Meshy任务状态函数
async def _poll_task_status(task_id: str) -> Optional[str]:
    """
    轮询 Meshy API 的任务状态直到完成，并返回 OBJ 下载 URL。
    """
    status_url = f"https://api.meshy.ai/openapi/v1/image-to-3d/{task_id}"
    headers = {
        "Authorization": f"Bearer {Meshy_API_KEY}"
    }

    while True:
        try:
            response = requests.get(status_url, headers=headers)
            response.raise_for_status()
            status_data = response.json()
            
            status = status_data.get('status')
            progress = status_data.get('progress')
            logging.info(f"Meshy task {task_id} status: {status}, progress: {progress}%")

            if status == 'SUCCEEDED':
                model_urls = status_data.get('model_urls')
                obj_url = model_urls.get('obj') if model_urls else None
                if obj_url:
                    logging.info(f"Task succeeded. OBJ download URL: {obj_url}")
                    return obj_url
                else:
                    logging.error("Task succeeded but no OBJ download URL found.")
                    return None
            elif status in ['FAILED', 'CANCELED']:
                error_message = status_data.get('task_error', {}).get('message', 'Unknown error')
                logging.error(f"Meshy task failed or was canceled. Reason: {error_message}")
                return None
            
            await asyncio.sleep(10)  # 每隔10秒轮询一次

        except requests.exceptions.RequestException as e:
            logging.error(f"Failed to poll Meshy task status: {e}")
            return None

# 下载Meshy生成的三维模型函数
async def _download_model(url: str, filename: str) -> bool:
    """异步从 URL 下载文件到本地路径。
    """
    try:
        logging.info(f"Downloading model(async) from {url} to {filename}...")
        # 使用 aiohttp 替代 requests
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                response.raise_for_status() 
                
                # 异步地将响应流写入文件
                with open(filename, 'wb') as f:
                    # 异步迭代内容块
                    async for chunk in response.content.iter_chunked(8192):
                        f.write(chunk)

        logging.info(f"Model downloaded successfully to {os.path.abspath(filename)}")
        return True
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to download model: {e}")
        return False

# --- 修改后的函数: 使用手动解析数据进行转换 ---
def _convert_obj_to_stl(obj_file_path: str, stl_file_path: str, scale_factor: float = 1.0, 
                       target_height: Optional[float] = None,
                       origin_x: float = 0.0, origin_y: float = 0.0, origin_z: float = 0.0) -> tuple[bool, Optional[float], Optional[float]]:
    """
    使用手动解析的数据将 .obj 文件转换为 .stl 文件，并进行缩放和位置调整。
    同时计算并返回模型的x方向长度和yz平面截面积。
    """
    x_length = None
    yz_area = None
    
    try:
        logging.info(f"Converting OBJ file '{obj_file_path}' to STL file '{stl_file_path}'...")
        
        # 使用自定义函数手动加载 OBJ 数据
        vertices, faces = _manual_load_obj(obj_file_path)

        if vertices.size == 0 or faces.size == 0:
            logging.error("Manual OBJ loading failed or file is empty.")
            return False, x_length, yz_area

        # 从手动加载的顶点和面数据创建一个新的网格对象
        mesh_object = mesh.Mesh(np.zeros(faces.shape[0], dtype=mesh.Mesh.dtype))
        for i, f in enumerate(faces):
            for j in range(3):
                mesh_object.vectors[i][j] = vertices[f[j], :]

        # 获取模型边界以计算尺寸
        min_coords = np.min(mesh_object.vectors.reshape(-1, 3), axis=0)
        max_coords = np.max(mesh_object.vectors.reshape(-1, 3), axis=0)
        
        # 步骤 1: 调整模型尺寸
        current_height = max_coords[1] - min_coords[1]
        
        final_scale_factor = scale_factor
        if target_height is not None and current_height > 1e-6:
            final_scale_factor = target_height / current_height
            logging.info(f"Scaling the model to target height {target_height} using a factor of {final_scale_factor}...")
        elif scale_factor != 1.0:
            logging.info(f"Scaling the model by a factor of {scale_factor}...")
        
        if final_scale_factor != 1.0:
            mesh_object.vectors *= final_scale_factor

        # 步骤 2: 调整模型原点位置
        scaled_min_coords = np.min(mesh_object.vectors.reshape(-1, 3), axis=0)
        scaled_max_coords = np.max(mesh_object.vectors.reshape(-1, 3), axis=0)
        
        scaled_center_coords = (scaled_min_coords + scaled_max_coords) / 2
        
        translation_vector = np.array([
            origin_x - scaled_center_coords[0],
            origin_y - scaled_min_coords[1],
            origin_z - scaled_center_coords[2]
        ])
        
        if not np.allclose(translation_vector, 0):
            logging.info(f"Translating the model to new origin ({origin_x}, {origin_y}, {origin_z}) with vector {translation_vector}...")
            mesh_object.vectors += translation_vector
            
        # 步骤 3: 计算新的输出参数
        final_min_coords = np.min(mesh_object.vectors.reshape(-1, 3), axis=0)
        final_max_coords = np.max(mesh_object.vectors.reshape(-1, 3), axis=0)
        
        x_length = final_max_coords[0] - final_min_coords[0]
        
        y_range = final_max_coords[1] - final_min_coords[1]
        z_range = final_max_coords[2] - final_min_coords[2]
        yz_area = y_range * z_range
        
        logging.info(f"Calculated x-length: {x_length}")
        logging.info(f"Calculated approximate yz-area: {yz_area}")

        # 保存为 STL 文件
        mesh_object.save(stl_file_path, mode=Mode.BINARY)
        logging.info(f"Conversion successful. STL file saved to {stl_file_path}")
        
        return True, x_length, yz_area
    except Exception as e:
        logging.error(f"Failed to convert OBJ to STL: {e}")
        return False, x_length, yz_area

# --- 新增函数: 手动解析 OBJ 文件 ---
def _manual_load_obj(obj_file_path: str) -> tuple[np.ndarray, np.ndarray]:
    """
    手动解析 .obj 文件，提取顶点和面数据，以绕过 from_file 的内部限制。
    """
    logging.info(f"Manually loading OBJ file: {obj_file_path}...")
    vertices = []
    faces = []
    try:
        with open(obj_file_path, 'r') as f:
            for line in f:
                parts = line.strip().split()
                if not parts:
                    continue
                if parts[0] == 'v':
                    vertices.append([float(parts[1]), float(parts[2]), float(parts[3])])
                elif parts[0] == 'f':
                    face_vertices = [int(p.split('/')[0]) for p in parts[1:]]
                    if len(face_vertices) == 3:
                        faces.append(face_vertices)
                    elif len(face_vertices) == 4:
                        faces.append([face_vertices[0], face_vertices[1], face_vertices[2]])
                        faces.append([face_vertices[0], face_vertices[2], face_vertices[3]])
        
        logging.info(f"Successfully loaded {len(vertices)} vertices and {len(faces)} faces.")
        vertices_array = np.array(vertices, dtype=np.float32)
        faces_array = np.array(faces, dtype=np.int32) - 1 # OBJ 面索引从 1 开始
        
        return vertices_array, faces_array
    except Exception as e:
        logging.error(f"Error during manual OBJ parsing: {e}")
        return np.array([]), np.array([])

# --- 新增函数: 使用 OpenFOAM 的 surfaceFeatureConvert 将 VTK 转换为 eMesh ---
def _convert_vtk_to_emesh_with_openfoam(
    vtk_file_path: Path,
    output_emesh_path: Path,
) -> bool:
    """
    使用OpenFOAM的surfaceFeatureConvert工具从一个VTK文件中提取特征边，
    并将其保存为eMesh格式文件。
    """
    temp_dir = Path("./temp_openfoam_emesh")
    try:
        logging.info(f"Attempting to convert {vtk_file_path} to eMesh with OpenFOAM...")

        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        temp_dir.mkdir(parents=True)

        shutil.copy(vtk_file_path, temp_dir / vtk_file_path.name)

        feature_dict_content = f"""
/*--------------------------------*- C++ -*----------------------------------*\\
| =========                               |
| \\   /  F ield      | OpenFOAM: The Open Source CFD Toolbox        |
|  \\ /   O peration    | Version:  2406                             |
|   \\/    A nd          | Website:  www.openfoam.com                 |
|         M anipulation |                                            |
\*---------------------------------------------------------------------------*/
FoamFile
{{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      surfaceFeatureExtractDict;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

features
{{
    "{vtk_file_path.name}"
    {{
        extractionMethod      extractFromSurface;
        extractFromSurfaceCoeffs
        {{
            includedAngle   30;
        }}
    }}
}}
"""
        system_dir = temp_dir / "system"
        system_dir.mkdir(exist_ok=True)
        feature_dict_file = system_dir / "surfaceFeatureExtractDict"
        with open(feature_dict_file, "w") as f:
            f.write(feature_dict_content)
        logging.info(f"Created surfaceFeatureExtractDict with includedAngle=30.")

        logging.info("Extracting features from VTK using surfaceFeatureConvert...")

        # 核心修复: 直接使用大写的 .eMesh 后缀
        output_emesh_temp_name = f"{vtk_file_path.stem}.eMesh"
        command = [
            "surfaceFeatureConvert",
            str(vtk_file_path.name),
            str(output_emesh_temp_name)
        ]

        logging.info(f"Executing command: {' '.join(command)}")

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            cwd=temp_dir
        )

        full_output = result.stdout + result.stderr
        logging.info(f"surfaceFeatureConvert command output:\n{full_output}")

        if result.returncode != 0:
            logging.error(f"surfaceFeatureConvert failed with exit code: {result.returncode}.")
            raise RuntimeError(f"OpenFOAM command failed: {result.stderr}")

        # 检查生成的文件并移动
        temp_file_path = temp_dir / output_emesh_temp_name
        
        if temp_file_path.exists():
            final_file_path = output_emesh_path.with_suffix('.eMesh')
            
            # 使用 shutil.move 来执行重命名和移动操作
            shutil.move(str(temp_file_path), str(final_file_path))
            logging.info(f"Successfully moved and renamed generated file to {final_file_path}")
            return True
        else:
            logging.error(f"surfaceFeatureConvert succeeded, but did not produce the expected .eMesh file.")
            return False

    except FileNotFoundError as e:
        logging.error(f"Error: Command '{e.filename}' not found. Please ensure OpenFOAM is installed and its binaries are in your system's PATH.")
        return False
    except Exception as e:
        logging.error(f"Failed to convert VTK to eMesh with OpenFOAM: {e}", exc_info=True)
        return False
    finally:
        # 清理临时文件 (已注释)
        pass