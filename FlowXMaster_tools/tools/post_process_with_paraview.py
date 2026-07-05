import os
import json
import subprocess
import tempfile
from pathlib import Path
from dotenv import dotenv_values
from pydantic import BaseModel
from typing import Optional

from config import PV_SHOW_STL_SCRIPT, PV_SHOW_MESH_SCRIPT, PV_SHOW_POST_SCRIPT
from src.server import mcp
from utils.helper import upload_image_to_oss_and_get_url_dct

#=========================================================================
# Paraview MCP tool collections
#=========================================================================

class PvShowSTLInput(BaseModel):
    stl_file_path: str
    output_filename: str = "stl_model.png"


class PvShowSTLOutput(BaseModel):
    status: str
    message: str
    output_image_path: Optional[str] = None
    log: Optional[str] = None

class ShowSTLResults(BaseModel):
    status: str
    message: str
    is_image_url: Optional[str]
@mcp.tool()
def show_stl_model(
    stl_file_path: str,
    output_filename: str = "stl_model.png"
) -> ShowSTLResults:
    """
    使用Paraview对STL文件进行可视化，输出PNG图像

    Args:
        stl_file_path (str): 模型的STL文件路径
        output_filename (str): 输出图像文件名

    Returns:
        ShowSTLResults: 基于BasedModel的STL模型展示对象，包含
            - status: "success"或"error"
            - message: STL模型展示子进程的错误/成功消息
            - is_image_url: 上传图像的URL, 如果上传失败则为None
    """
    params_in = PvShowSTLInput(
        stl_file_path=stl_file_path,
        output_filename=output_filename
    )
    
    result = run_paraview_rendering(params_in, PV_SHOW_STL_SCRIPT)
    
    # Parse result
    output, error_message = _parse_paraview_result(result, PvShowSTLOutput)
    
    if error_message:
        return ShowSTLResults(
            status="error",
            message=error_message,
            is_image_url=None
        )
    
    if output.status == "success":
        final_status, final_message, image_url = _process_image_upload(
            output.output_image_path, output.message
        )
        return ShowSTLResults(
            status=final_status,
            message=final_message,
            is_image_url=image_url
        )
    else:
        return ShowSTLResults(
            status=output.status,
            message=output.message,
            is_image_url=None
        )

#-------------------------------------------------------------------------------

class PvShowMeshInput(BaseModel):
    case_directory: str
    output_filename: str = "mesh.png"


class PvShowMeshOutput(BaseModel):
    status: str
    message: str
    output_image_path: Optional[str] = None
    log: Optional[str] = None

class ShowMeshResults(BaseModel):
    status: str
    message: str
    is_image_url: Optional[str]

@mcp.tool()
def show_model_mesh(
    case_directory: str,
    output_filename: str = "mesh.png"
) -> ShowMeshResults:
    """
    使用Paraview对生成的网格进行可视化，输出PNG图像

    Args:
        case_directory (str): OpenFOAM案例目录路径
        output_filename (str): 输出图像文件名

    Returns:
        ShowMeshResults: 基于BasedModel的网格展示对象，包含
            - status: "success"或"error"
            - message: 网格划分子进程的错误/成功消息
            - is_image_url: 上传图像的URL, 如果上传失败则为None
    """
    params_in = PvShowMeshInput(
        case_directory=case_directory,
        output_filename=output_filename
    )

    result = run_paraview_rendering(params_in, PV_SHOW_MESH_SCRIPT)
    
    # Parse result
    output, error_message = _parse_paraview_result(result, PvShowMeshOutput)
    
    if error_message:
        return ShowMeshResults(
            status="error",
            message=error_message,
            is_image_url=None
        )
    
    if output.status == "success":
        final_status, final_message, image_url = _process_image_upload(
            output.output_image_path, output.message
        )
        return ShowMeshResults(
            status=final_status,
            message=final_message,
            is_image_url=image_url
        )
    else:
        return ShowMeshResults(
            status=output.status,
            message=output.message,
            is_image_url=None
        )

#-------------------------------------------------------------------------------

class PvShowPostPngInput(BaseModel):
    case_directory: str
    time_step: str = "latest"
    output_filename: str = "visualization.png"


class PvShowPostPngOutput(BaseModel):
    status: str
    message: str
    output_image_path: Optional[str] = None
    time_step: Optional[float] = None
    log: Optional[str] = None

class PostProcessResult(BaseModel):
    status: str
    message: str
    is_image_url: Optional[str]
    time_step: str

@mcp.tool()
def post_process_openfoam_results(
    case_directory: str,
    time_step: str = "latest",
    output_filename: str = "visualization.png",
) -> PostProcessResult:
    """
    使用ParaView对OpenFOAM的计算结果进行可视化，输出的PNG图像中包含载具表面压强分布和流线图

    Args:
        case_directory (str): OpenFOAM案例目录路径
        time_step (str): 要可视化的时间步，默认为"latest"
        output_filename (str): 输出图像文件名

    Returns:
        PostProcessResult: 基于BasedModel的后处理结果对象，包含
            - status: "success"或"error"
            - message: 后处理子进程的错误/成功消息
            - is_image_url: 上传图像的URL, 如果上传失败则为None
            - time_step: 可视化的时间步
    """
    params_in = PvShowPostPngInput(
        case_directory=case_directory,
        time_step=time_step,
        output_filename=output_filename
    )

    result = run_paraview_rendering(params_in, PV_SHOW_POST_SCRIPT)
    
    # Parse result
    output, error_message = _parse_paraview_result(result, PvShowPostPngOutput)
    
    if error_message:
        return PostProcessResult(
            status="error",
            message=error_message,
            is_image_url=None,
            time_step=time_step
        )
    
    # Extract time_step from output or fallback to input
    actual_time_step = str(output.time_step) if output.time_step is not None else time_step
    
    if output.status == "success":
        final_status, final_message, image_url = _process_image_upload(
            output.output_image_path, output.message
        )
        return PostProcessResult(
            status=final_status,
            message=final_message,
            is_image_url=image_url,
            time_step=actual_time_step
        )
    else:
        return PostProcessResult(
            status=output.status,
            message=output.message,
            is_image_url=None,
            time_step=actual_time_step
        )


#=================================================================
# Paraview rendering tools
#=================================================================

def build_paraview_environment(env_file: str = '.env.paraview') -> dict:
    """
    Build ParaView environment without modifying current process.
    
    Args:
        env_file: Environment file path
        
    Returns:
        Complete environment dict for ParaView execution
    """
    # Start with current environment
    env = os.environ.copy()
    
    # Load additional variables from dotenv file
    env.update(dotenv_values(env_file))
    
    paraview_root = env.get('PARAVIEW_ROOT')
    if not paraview_root:
        raise EnvironmentError("PARAVIEW_ROOT not set in environment")
    
    # Configure library paths (order matters - ParaView libs first)
    pv_libs = [
        f"{paraview_root}/lib",
        f"{paraview_root}/lib/mesa"
    ]
    
    existing_ld_path = env.get('LD_LIBRARY_PATH', '')
    if existing_ld_path:
        pv_libs.append(existing_ld_path)
    
    # Configure Python path
    pv_python_path = f"{paraview_root}/lib/python3.10/site-packages"
    existing_python_path = env.get('PYTHONPATH', '')
    python_path = f"{pv_python_path}:{existing_python_path}" if existing_python_path else pv_python_path
    
    # Configure executable path
    pv_bin_path = f"{paraview_root}/bin"
    existing_path = env.get('PATH', '')
    exec_path = f"{pv_bin_path}:{existing_path}" if existing_path else pv_bin_path
    
    # Apply ParaView-specific environment
    env.update({
        'LD_LIBRARY_PATH': ':'.join(pv_libs),
        'PYTHONPATH': python_path,
        'PATH': exec_path,
        'LIBGL_ALWAYS_SOFTWARE': '1',
        'MESA_GL_VERSION_OVERRIDE': '3.3',
        'MESA_GLSL_VERSION_OVERRIDE': '330',
        'PARAVIEW_USE_OSMESA': '1',
        'PARAVIEW_USE_OFFSCREEN_RENDERING': '1',
        'OSMESA_LIBRARY': f"{paraview_root}/lib/mesa/libOSMesa.so",
        'DISPLAY': ':99'
    })
    
    return env

def run_paraview_rendering(params_in, pv_script: Path, env_file: str = '.env.paraview'):
    """
    Execute ParaView rendering script in isolated environment.
    
    Args:
        params_in: Parameters object with .model_dump() method
        pv_script: Path to ParaView Python script
        env_file: Environment configuration file
        
    Returns:
        subprocess.CompletedProcess result
    """
    # Create temporary parameter file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(params_in.model_dump(), f)
        params_file = f.name

    try:
        # Build isolated environment
        env = build_paraview_environment(env_file)
        paraview_root = env['PARAVIEW_ROOT']
        
        # Execute ParaView script
        cmd = [
            f"{paraview_root}/bin/pvpython",
            "--force-offscreen-rendering",
            str(pv_script),
            params_file
        ]
        
        return subprocess.run(cmd, capture_output=True, text=True, env=env)
        
    finally:
        # Clean up temporary file
        os.unlink(params_file)

def _parse_paraview_result(result, output_schema):
    """
    Parse ParaView subprocess result and handle common errors.
    
    Args:
        result: subprocess.CompletedProcess result
        output_schema: Pydantic schema class for parsing output
        
    Returns:
        Tuple of (parsed_output, error_message)
        - If successful: (output_object, None)
        - If failed: (None, error_message)
    """
    # Handle empty output
    if not result.stdout.strip():
        if result.returncode != 0 and result.stderr:
            if "Segmentation fault" in result.stderr:
                return None, f"ParaView crashed with segmentation fault: {result.stderr}"
            else:
                return None, f"ParaView script failed (code {result.returncode}): {result.stderr}"
        else:
            return None, f"ParaView script produced no output (return code: {result.returncode})"
    
    # Parse JSON output
    try:
        output = output_schema.model_validate_json(result.stdout)
        return output, None
    except json.JSONDecodeError as e:
        return None, f"Invalid JSON output from ParaView script: {str(e)}"

def _process_image_upload(output_image_path, base_message):
    """
    Process image upload and return final status and message.
    
    Args:
        output_image_path: Local path to generated image
        base_message: Base success message from ParaView script
        
    Returns:
        Tuple of (final_status, final_message, image_url)
    """
    local_path = Path(output_image_path)
    
    if not local_path.exists():
        return "error", f"{base_message} However, image file not found at {local_path}", None
    
    upload_result = upload_image_to_oss_and_get_url_dct(local_path)
    
    if upload_result["url"]:
        final_message = f"{base_message} {upload_result['message']}"
        return "success", final_message, upload_result["url"]
    else:
        final_message = f"{base_message} Image upload failed: {upload_result['message']}"
        return "error", final_message, None