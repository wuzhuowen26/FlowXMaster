import os
import re
import subprocess
import logging
from pathlib import Path
from typing import TypedDict, List

from src.server import mcp


class MeshProcessResult(TypedDict):
    """Result structure for ProcessMeshAndExtractBoundaries tool."""
    status: str
    message: str
    case_output_path: Path
    boundary_names: List[str]


@mcp.tool()
def process_mesh_and_extract_boundaries(
        msh_file_path: Path,
        output_base_path: Path,
        case_name: str,
        initial_solver_name: str = "fluentMeshToFoam",
        initial_end_time: int = 1
) -> MeshProcessResult:
    """
    Converts a Fluent mesh file (.msh) to OpenFOAM format and extracts the boundary names from the converted mesh.
    It also creates a minimal OpenFOAM case structure with a basic controlDict.
    It includes an internal step to correct 'frontAndBack' boundary type from 'patch' to 'empty' for 2D cases.
    Args:
        msh_file_path (Path): The path to the input Fluent mesh file.
        output_base_path (Path): The base directory where the OpenFOAM case will be created.
        case_name (str): The name of the OpenFOAM case directory to be created.
        initial_solver_name (str, optional): Initial 'application' field value in controlDict. Defaults to "fluentMeshToFoam".
        initial_end_time (int, optional): Initial 'endTime' field value in controlDict. Defaults to 1. Returns: MeshProcessResult: A dictionary containing the processing status, a message, the path to the OpenFOAM case, and a list of extracted boundary names.
    """
    case_output_path = output_base_path / case_name
    original_cwd = os.getcwd()
    try:
        if not msh_file_path.is_absolute():
            msh_file_path = msh_file_path.resolve()
        logging.info(f"Resolved MSH file path to: {msh_file_path}")

        if not msh_file_path.exists():
            logging.error(f"Mesh file not found: {msh_file_path}")
            return {
                "status": "failure",
                "message": f"Mesh file not found: {msh_file_path}",
                "case_output_path": Path(""),
                "boundary_names": []
            }
        if not msh_file_path.is_file():
            logging.error(f"Provided mesh path is not a file: {msh_file_path}")
            return {
                "status": "failure",
                "message": f"Provided mesh path is not a file: {msh_file_path}",
                "case_output_path": Path(""),
                "boundary_names": []
            }

        case_output_path.mkdir(parents=True, exist_ok=True)
        logging.info(f"Created case directory: {case_output_path}")

        openfoam_path = os.environ.get("OPENFOAM_PATH")
        if not openfoam_path:
            logging.error("OPENFOAM_PATH environment variable is not set.")
            return {
                "status": "failure",
                "message": "OpenFOAM environment not initialized. OPENFOAM_PATH not found.",
                "case_output_path": Path(""),
                "boundary_names": []
            }

        _create_minimal_openfoam_case_structure(case_output_path, initial_solver_name, initial_end_time)

        os.chdir(case_output_path)
        logging.info(f"Changed current directory to: {case_output_path}")

        command = f'source {openfoam_path}/etc/bashrc && fluentMeshToFoam "{msh_file_path.resolve()}"'
        logging.info(f"Executing mesh conversion command: {command}")
        process = subprocess.run(
            command,
            shell=True,
            executable="/usr/bin/bash",
            capture_output=True,
            text=True,
            check=False,
            timeout=600
        )

        if process.returncode != 0:
            logging.error(f"Mesh conversion failed. Stderr: {process.stderr}\nStdout: {process.stdout}")
            return {
                "status": "failure",
                "message": f"Mesh conversion failed: {process.stderr.strip()}",
                "case_output_path": case_output_path,
                "boundary_names": []
            }
        logging.info("Mesh conversion completed successfully.")
        logging.debug(f"fluentMeshToFoam Stdout: {process.stdout}")

        # --- NEW: Internal logic to correct 'frontAndBack' boundary type ---
        boundary_file = case_output_path / "constant" / "polyMesh" / "boundary"
        if boundary_file.exists():
            try:
                with open(boundary_file, 'r') as f:
                    content = f.read()

                # Regex to find 'frontAndBack' block and capture its content, specifically the 'type' line
                # It looks for 'frontAndBack' followed by '{' and then non-greedy match any characters
                # until 'type' keyword, then any word character for the type, then ';' and '}'
                # The re.DOTALL flag is crucial for '.' to match newlines
                pattern = re.compile(r'(frontAndBack\s*\{\s*[^}]*?type\s+)(\w+)(;[^}]*\})', re.DOTALL)
                match = pattern.search(content)

                if match:
                    current_type = match.group(2)
                    if current_type.lower() == "patch":  # Use .lower() for case-insensitive check
                        # Replace 'patch' with 'empty' within the captured group
                        new_content = pattern.sub(r'\g<1>empty\g<3>', content)
                        with open(boundary_file, 'w') as f:
                            f.write(new_content)
                        logging.info(f"Successfully corrected 'frontAndBack' boundary type from 'patch' to 'empty' in {boundary_file}.")
                    else:
                        logging.info(f"'frontAndBack' boundary type is already '{current_type}' (not 'patch'). No correction needed.")
                else:
                    logging.info("'frontAndBack' boundary not found in the boundary file. No correction applied.")
            except Exception as e:
                logging.error(f"Error correcting 'frontAndBack' boundary type in {boundary_file}: {e}")
        else:
            logging.warning(f"Boundary file not found at {boundary_file}, cannot correct 'frontAndBack' type.")
        # --- End of NEW ---

        boundary_names = _extract_boundary_names_from_polyMesh(case_output_path)
        if not boundary_names:
            logging.warning(
                "Mesh conversion successful, but no boundary names could be extracted. This might indicate an issue with the mesh or boundary file structure.")
            return {
                "status": "warning",
                "message": "Mesh conversion successful, but no boundary names could be extracted. Please check the mesh file structure.",
                "case_output_path": case_output_path,
                "boundary_names": []
            }

        logging.info("Mesh conversion and boundary name extraction successful.")
        return {
            "status": "success",
            "message": "Mesh conversion and boundary names extraction successful.",
            "case_output_path": case_output_path,
            "boundary_names": boundary_names
        }

    except subprocess.TimeoutExpired:
        logging.error(f"Mesh conversion timed out after {600} seconds for {msh_file_path}.")
        return {
            "status": "failure",
            "message": f"Mesh conversion timed out ({600} seconds).",
            "case_output_path": case_output_path,
            "boundary_names": []
        }
    except Exception as e:
        logging.exception(f"An unexpected error occurred during mesh processing for {msh_file_path}.")
        return {
            "status": "failure",
            "message": f"An unknown error occurred during mesh processing: {e}",
            "case_output_path": case_output_path,
            "boundary_names": []
        }
    finally:
        if os.getcwd() != original_cwd:
            os.chdir(original_cwd)
            logging.info(f"Changed back to original directory: {original_cwd}")

#===============================================================================
# Helper functions
#===============================================================================

def _extract_boundary_names_from_polyMesh(case_path: Path) -> List[str]:
    """
    Extracsts boundary names from the 'constant/polyMesh/boundary' file of an OpenFOAM case.
    Args:
        case_path (Path): The path to the OpenFOAM case directory.
    Returns:
        List[str]: A list of extracted boundary names.
                   Returns an empty list if the file
                   does not exist or parsing fails.
    """
    boundary_file = case_path / "constant" / "polyMesh" / "boundary"
    if not boundary_file.exists():
        logging.warning(f"Boundary file not found: {boundary_file}")
        return []

    names = []
    try:
        with open(boundary_file, 'r', encoding='utf-8') as f:
            content = f.read()
            # 查找以非数字开头，后面可以跟数字、字母、下划线、短横线的单词
            # 后面紧跟着一个 '{'，并且 'type' 关键字在同一个块内
            found_patches = re.findall(r'^\s*([a-zA-Z_][a-zA-Z0-9_-]*)\s*\{\s*type\s+\w+;', content, re.MULTILINE)

            # 过滤掉 OpenFOAM 默认的内部或辅助补丁
            boundary_names = [name for name in found_patches if name not in ["defaultFaces", "defaultPatches"]]
            names = boundary_names
            logging.info(f"Extracted boundary names: {names}")
    except Exception as e:
        logging.error(f"Error extracting boundary names from {boundary_file}: {e}")
        return []
    return names


def _create_minimal_openfoam_case_structure(
    case_path: Path,
    lRef: float,
    Aref: float,
    solver_name: str = "simpleFoam",
    end_time: int = 1000,
):
    """
    为 OpenFOAM 案例创建必要的目录和最简的 controlDict 文件。
    它会自动在案例目录的同级路径下获取第一个 STL 文件的名称，并用该名称配置 controlDict。

    Args:
        case_path (Path): OpenFOAM 案例的根目录。
        lRef (float): 参考长度，用于力系数计算。
        Aref (float): 参考面积，用于力系数计算。
        solver_name (str): 模拟将使用的 OpenFOAM 求解器名称。
        end_time (int): 模拟的结束时间。
    """

    system_dir = case_path / "system"
    constant_dir = case_path / "constant"
    time_0_dir = case_path / "0"
    trisurface_dir = constant_dir / "triSurface"

    system_dir.mkdir(parents=True, exist_ok=True)
    constant_dir.mkdir(parents=True, exist_ok=True)
    time_0_dir.mkdir(parents=True, exist_ok=True)
    trisurface_dir.mkdir(parents=True, exist_ok=True)

    # 核心修改：在案例目录的父目录中查找 STL 文件
    parent_dir = case_path.parent
    stl_files = list(parent_dir.glob("*.stl"))
    
    if not stl_files:
        logging.warning(f"Warning: No STL files found in parent directory '{parent_dir}'. Using default name 'object'.")
        model_name = "object"
    else:
        # 获取找到的第一个文件的名称（不含扩展名）
        model_name = stl_files[0].stem
    
    # 动态生成 controlDict 内容，用获取到的模型名称替换
    control_dict_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         dictionary;
    location      "system";
    object        controlDict;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

application   {solver_name};
startFrom     startTime;
startTime     0;
stopAt        endTime;
endTime       {end_time};
deltaT        1;
writeControl  timeStep;
writeInterval 100;
purgeWrite    0;
writeFormat   ascii;
writePrecision 6;
writeCompression off;
timeFormat    general;
timePrecision 6;
runTimeModifiable true;

functions
{{
    forces
    {{
        type            forces;
        libs            ("libforces.so");
        writeControl    writeTime;
        patches         ({model_name});
        rho             rhoInf;
        rhoInf          1.184;
        CofR            (0 0 0); 
    }}

    forceCoeffs
    {{
        type            forceCoeffs;
        libs            ("libforces.so");
        writeControl    writeTime;
        log             true;
        patches         ({model_name});
        rho             rhoInf;
        rhoInf          1.184;
        CofR            (0 0 0); 
        liftDir         (0 1 0);
        dragDir         (1 0 0);
        pitchAxis       (0 0 1);
        magUInf         20;
        lRef            {lRef}; 
        Aref            {Aref}; 
    }}
}}

// ************************************************************************* //
"""
    (system_dir / "controlDict").write_text(control_dict_content)
    logging.info(
        f"已在 {case_path} 创建最简 OpenFOAM 案例结构, controlDict 中 application 为 '{solver_name}', endTime 为 {end_time}。模型补丁 '{model_name}' 已自动配置。")