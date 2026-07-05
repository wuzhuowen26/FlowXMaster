import os
import logging
import shutil
import subprocess
import numpy as np
from pathlib import Path
from typing import TypedDict, Tuple, Optional, Dict, Any, List

from stl import Mode, mesh

from src.server import mcp
from tools.process_mesh import _create_minimal_openfoam_case_structure


class SnappyMeshResult(TypedDict):
    """Result structure for generate_snappy_mesh_from_stl tool."""
    status: str
    message: str
    case_output_path: Path
    generated_files: List[str]
    log_content: Optional[str] # Now optional, will be empty if not requested
    log_summary: str # New field for condensed log information


@mcp.tool() # Uncomment if running within a tool environment that supports it
def generate_snappy_mesh_from_stl(
    stl_file_path: Path,
    output_base_path: Path,
    case_name: str,
    location_in_mesh: Tuple[float, float, float] = (0.01, 0.01, 0.01),
    mode: int = 1,  # New parameter for mode selection
    lRef: float = 4.5, # Added lRef parameter
    Aref: float = 2.2, # Added Aref parameter
    
    # Refinement Controls
    refinement_surface_level: int = 4, # Changed default to 4 based on previous snappyHexMeshDict
    refinement_features_level: int = 5, # Changed default to 5 based on previous snappyHexMeshDict
    volume_refinement_regions: Optional[Dict[str, Dict[str, Any]]] = None, # New
    custom_geometry_regions: Optional[Dict[str, Dict[str, Any]]] = None, # New

    # Snap Controls
    n_smooth_patch: int = 20, # Changed default to 20
    snap_tolerance: float = 0.5, # Changed default to 0.5
    n_solve_iter: int = 80, # New default
    n_relax_iter_snap: int = 20, # New default
    n_feature_snap_iter: int = 20, # New default
    explicit_feature_snap: bool = True, # New default
    implicit_feature_snap: bool = False, # New default
    multi_region_feature_snap: bool = False, # New default

    # Global Add Layers Controls
    n_layer: int = 10,  # Changed default to 10 based on previous snappyHexMeshDict example "F_D_WM_WW_0001_.*"
    global_first_layer_thickness: float = 1e-6,  # Changed default to 1e-6
    global_expansion_ratio: float = 1.15,  # Changed default to 1.15
    global_min_layer_thickness_relative: float = 0.05, # Changed default to 0.05
    feature_angle: float = 100.0, # New default
    slip_feature_angle: float = 90.0, # New default
    n_grow: int = 0, # New default
    max_face_thickness_ratio: float = 0.3, # New default
    n_buffer_cells_no_extrude: int = 10, # New default
    n_layer_iter: int = 80, # New default
    n_smooth_normals: int = 10, # New default
    n_smooth_surface_normals: int = 10, # New default
    min_medial_axis_angle: float = 80.0, # New default
    n_medial_axis_iter: int = 10, # New default
    max_thickness_to_medial_ratio: float = 0.3, # New default
    n_smooth_thickness: int = 10, # New default
    n_relax_iter_add_layers: int = 10, # New default
    n_relaxed_iter_layer: int = 30, # New default

    # Patch-specific layer overrides
    patch_n_surface_layers: Optional[int] = None, # New parameter
    patch_first_layer_thickness: Optional[float] = None,
    patch_expansion_ratio: Optional[float] = None,

    solver_name: str = "simpleFoam",
    emesh_file_path: Optional[Path] = None,
    use_feature_refinement: bool = True,
    
    # Mesh Quality Controls (defaults are as per previous snappyHexMeshDict)
    max_non_ortho: int = 60,
    max_boundary_skewness: int = 20,
    max_internal_skewness: int = 20,
    max_concave: int = 80,
    min_vol: float = 1e-13,
    min_tet_quality: float = 1e-10,
    min_area: float = 1e-6,
    min_twist: float = 0.05,
    min_determinant: float = 0.001,
    min_face_weight: float = 0.02,
    min_vol_ratio: float = 0.01,
    min_triangle_twist: float = 0.001,
    error_reduction: float = 0.75,
    n_smooth_scale: int = 4,

    max_global_cells: int = 20000000, # New parameter
    min_cell_size: float = 1e-5, # New default
    n_cells_between_levels: int = 2, # New default

    return_full_log: bool = False
) -> SnappyMeshResult:
    """
    使用 OpenFOAM 的 snappyHexMesh 工具为 STL 模型生成计算网格。

    此工具是整个 CFD 工作流中的关键步骤，它负责将几何模型和特征边文件转化为可用于流体模拟的网格。

    参数：
        stl_file_path (str): STL 模型的完整路径。**此路径必须来源于 `generate_3d_model_from_image` 工具的 `generated_model_path` 输出。**
        output_base_path (str): OpenFOAM 案例将要创建的根目录。
        case_name (str):  OpenFOAM 案例的名称。
        emesh_file_path (Optional[str]): 用于网格特征细化的 .eMesh 文件路径。**此路径必须来源于 `generate_3d_model_from_image` 工具的 `generated_feature_edges_path` 输出。** 如果未提供，将不进行特征细化。
        location_in_mesh (Tuple[float, float, float]): 位于流体域内部的一个点 (x, y, z)，用于 snappyHexMesh 的 `locationInMesh` 参数。默认为 (0.1, 0.1, 0.1)。
        mode (int): 定义模拟场景，`0` 用于“悬空”分析（例如飞行器），`1` 用于“地面效应”分析（例如汽车）。
        refinement_surface_level (int): 控制模型表面网格的细化级别，值越大网格越精细。默认为 4。
        refinement_features_level (int): 控制模型特征边缘（由 .eMesh 文件定义）的细化级别。默认为 5。
        volume_refinement_regions (Optional[Dict[str, Dict[str, Any]]]): 可选的字典，定义额外的体积细化区域。
        custom_geometry_regions (Optional[Dict[str, Dict[str, Any]]]): 可选的字典，定义用于细化的自定义几何实体。

        # --- 网格生成器（snappyHexMesh）高级控制参数 ---
        snap_tolerance (float): Snapping 容差。默认为 0.5。
        n_smooth_patch (int): 面片平滑迭代次数。默认为 20。
        n_solve_iter (int): 网格位移迭代次数。默认为 80。
        n_relax_iter_snap (int): Snapping 过程中面片松弛迭代次数。默认为 20。
        n_feature_snap_iter (int): 特征捕捉迭代次数。默认为 20。
        explicit_feature_snap (bool): 如果为 True，显式捕捉指定的特征。默认为 True。
        implicit_feature_snap (bool): 如果为 True，隐式捕捉所有特征。默认为 False。
        multi_region_feature_snap (bool): 如果为 True，允许跨多个区域捕捉特征。默认为 False。

        # --- 边界层（Prism Layer）高级控制参数 ---
        n_layer (int): 要添加的棱柱层数量。默认为 10。
        global_first_layer_thickness (float): 全局第一层棱柱层的目标厚度。默认为 1e-6 (1 微米)。
        global_expansion_ratio (float): 全局棱柱层的膨胀比。默认为 1.15。
        global_min_layer_thickness_relative (float): 任何棱柱层的最小相对厚度。默认为 0.05。
        feature_angle (float): 角度超过此值将不生成边界层。默认为 100.0。
        slip_feature_angle (float): 用于滑移特征的角度。默认为 90.0。
        n_grow (int): 边界层生长迭代次数。默认为 0。
        max_face_thickness_ratio (float): 最大面厚度比。默认为 0.3。
        n_buffer_cells_no_extrude (int): 不进行拉伸的缓冲区单元数量。默认为 10。
        n_layer_iter (int): 边界层迭代次数。默认为 80。
        n_smooth_normals (int): 法向平滑迭代次数。默认为 10。
        n_smooth_surface_normals (int): 表面法向平滑迭代次数。默认为 10。
        min_medial_axis_angle (float): 边界层混合的最小中轴角度。默认为 80.0。
        n_medial_axis_iter (int): 中轴迭代次数。默认为 10。
        max_thickness_to_medial_ratio (float): 最大厚度与中轴比。默认为 0.3。
        n_smooth_thickness (int): 厚度平滑迭代次数。默认为 10。
        n_relax_iter_add_layers (int): 边界层添加时的松弛迭代次数。默认为 10。
        n_relaxed_iter_layer (int): 边界层松弛迭代次数。默认为 30。
        patch_n_surface_layers (Optional[int]): 可选。如果提供，将覆盖 STL 表面的全局边界层数量。
        patch_first_layer_thickness (Optional[float]): 可选。如果提供，将覆盖 STL 表面的全局第一层厚度。
        patch_expansion_ratio (Optional[float]): 可选。如果提供，将覆盖 STL 表面的全局膨胀比。

        # --- 网格质量控制高级参数 ---
        max_global_cells (int): 允许的最大全局单元数量。默认为 20,000,000。
        min_cell_size (float): 允许的最小网格单元尺寸。默认为 1e-5。
        n_cells_between_levels (int): 不同细化级别之间最少包含的单元数量。默认为 2。
        max_non_ortho (int): 最大非正交性。默认为 60。
        max_boundary_skewness (int): 最大边界偏度。默认为 20。
        max_internal_skewness (int): 最大内部偏度。默认为 20。
        max_concave (int): 最大凹角。默认为 80。
        min_vol (float): 最小单元体积。默认为 1e-13。
        min_tet_quality (float): 最小四面体质量。默认为 1e-10。
        min_area (float): 最小面面积。默认为 1e-6。
        min_twist (float): 最小扭曲度。默认为 0.05。
        min_determinant (float): 最小行列式值。默认为 0.001。
        min_face_weight (float): 最小面权重。默认为 0.02。
        min_vol_ratio (float): 最小体积比。默认为 0.01。
        min_triangle_twist (float): 最小三角扭曲度。默认为 0.001。
        error_reduction (float): 错误减少因子。默认为 0.75。
        n_smooth_scale (int): 缩放平滑迭代次数。默认为 4。

        return_full_log (bool): 如果为 True，`log_content` 将包含完整的日志内容。
        
    返回：
        SnappyMeshResult: 包含状态、消息、**生成的 OpenFOAM 案例目录路径**以及日志的字典。
        `case_output_path` 是一个关键输出，**必须**将其传递给 `simulate_openfoam_flow` 工具以进行下一步的模拟。
    """
    case_output_path = output_base_path / case_name
    if case_output_path.exists():
        logging.info(f"Removing existing case directory: {case_output_path}")
        shutil.rmtree(case_output_path)
    original_cwd = os.getcwd()
    log_file_path = case_output_path / "snappyHexMesh_run.log"
    full_log_content = ""
    generated_files_list = []
    try:
        if not stl_file_path.exists() or not stl_file_path.is_file():
            logging.error(f"STL file not found or not a file: {stl_file_path}")
            return {
                "status": "failure",
                "message": f"STL file not found or not a file: {stl_file_path}",
                "case_output_path": Path(""),
                "generated_files": [],
                "log_content": "" if not return_full_log else full_log_content,
                "log_summary": f"STL file not found: {stl_file_path}"
            }

        bounding_box = _get_stl_bounding_box(stl_file_path)
        if bounding_box is None:
            return {
                "status": "failure",
                "message": f"Failed to calculate bounding box for STL file: {stl_file_path}",
                "case_output_path": Path(""),
                "generated_files": [],
                "log_content": "" if not return_full_log else full_log_content,
                "log_summary": f"Failed to calculate bounding box for STL: {stl_file_path}"
            }
        bounding_box_min, bounding_box_max = bounding_box

        case_output_path.mkdir(parents=True, exist_ok=True)
        logging.info(f"Created case directory: {case_output_path}")

        openfoam_path = os.environ.get("OPENFOAM_PATH")
        if not openfoam_path:
            logging.error("OPENFOAM_PATH environment variable is not set.")
            return {
                "status": "failure",
                "message": "OpenFOAM environment not initialized. OPENFOAM_PATH not found.",
                "case_output_path": Path(""),
                "generated_files": [],
                "log_content": "" if not return_full_log else full_log_content,
                "log_summary": "Error: OPENFOAM_PATH environment variable is not set."
            }

        _create_minimal_openfoam_case_structure(case_output_path, lRef=lRef, Aref=Aref, solver_name=solver_name)
        generated_files_list.append(str(case_output_path / "system" / "controlDict"))
        generated_files_list.append(str(case_output_path / "constant"))
        generated_files_list.append(str(case_output_path / "0"))

        block_mesh_dict_content_map = _generate_block_mesh_dict( # Corrected function name
            case_output_path,
            bounding_box_min,
            bounding_box_max,
            refinement_level=[5, 2, 2],
            mode=mode
        )
        # block_mesh_dict_content is a dictionary, extract path and content
        # FIX: Directly use the Path object returned as the key
        block_mesh_dict_path = case_output_path / list(block_mesh_dict_content_map.keys())[0]
        block_mesh_dict_path.write_text(list(block_mesh_dict_content_map.values())[0])
        logging.info(f"Generated {block_mesh_dict_path}")
        generated_files_list.append(str(block_mesh_dict_path))

        fv_schemes_content = _generate_fv_schemes_dict()
        fv_schemes_path = case_output_path / "system" / "fvSchemes"
        fv_schemes_path.write_text(fv_schemes_content)
        logging.info(f"Generated {fv_schemes_path}")
        generated_files_list.append(str(fv_schemes_path))

        fv_solution_content = _generate_fv_solution_dict()
        fv_solution_path = case_output_path / "system" / "fvSolution"
        fv_solution_path.write_text(fv_solution_content)
        logging.info(f"Generated {fv_solution_path}")
        generated_files_list.append(str(fv_solution_path))
        
        trisurface_dir = case_output_path / "constant" / "triSurface"
        trisurface_dir.mkdir(parents=True, exist_ok=True)
        logging.info(f"Created directory: {trisurface_dir}")
        
        target_stl_path = trisurface_dir / stl_file_path.name
        shutil.copy(stl_file_path, target_stl_path)
        logging.info(f"Copied STL file from {stl_file_path} to {target_stl_path}")
        generated_files_list.append(str(target_stl_path))

        os.chdir(case_output_path)
        logging.info(f"Changed current directory to: {case_output_path}")

        # 运行 blockMesh
        blockmesh_command = f'source {openfoam_path}/etc/bashrc && blockMesh'
        logging.info(f"Executing blockMesh command: {blockmesh_command}")
        blockmesh_process = subprocess.run(
            blockmesh_command,
            shell=True,
            executable="/usr/bin/bash",
            capture_output=True,
            text=True,
            check=False,
            timeout=600
        )
        full_log_content += f"\n--- blockMesh Output ---\n"
        full_log_content += blockmesh_process.stdout
        full_log_content += blockmesh_process.stderr
        if blockmesh_process.returncode != 0:
            logging.error(f"blockMesh failed. Stderr: {blockmesh_process.stderr}\nStdout: {blockmesh_process.stdout}")
            log_file_path.write_text(full_log_content)
            current_log_summary = _create_log_summary_detailed(full_log_content)
            return {
                "status": "failure",
                "message": f"blockMesh failed: {blockmesh_process.stderr.strip()}",
                "case_output_path": case_output_path,
                "generated_files": generated_files_list,
                "log_content": "" if not return_full_log else full_log_content,
                "log_summary": current_log_summary
            }
        logging.info("blockMesh completed successfully.")

        # --- 与特征细化相关的部分 ---
        features_for_snappy_dict: Optional[List[Dict]] = None
        
        if emesh_file_path:
            target_emesh_path = trisurface_dir / emesh_file_path.name
            shutil.copy(emesh_file_path, target_emesh_path)
            logging.info(f"Copied .eMesh file from {emesh_file_path} to {target_emesh_path}")
            generated_files_list.append(str(target_emesh_path))
            
            use_feature_refinement = True
            features_for_snappy_dict = [
                {"file": emesh_file_path.name, "level": refinement_features_level}
            ]
        elif use_feature_refinement:
            stl_file_name_path = Path(stl_file_path.name)
            stl_name_without_ext = stl_file_name_path.stem
            if stl_name_without_ext.endswith(".stl"):
                stl_name_without_ext = Path(stl_name_without_ext).stem
            emesh_file_name = f"{stl_name_without_ext}.eMesh"
            emesh_file_path_in_case = trisurface_dir / emesh_file_name
            
            logging.info(f"No explicit .eMesh path provided. Assuming .eMesh file at: {emesh_file_path_in_case}")
            generated_files_list.append(str(emesh_file_path_in_case))
            
            features_for_snappy_dict = [
                {"file": emesh_file_name, "level": refinement_features_level}
            ]
        else:
            logging.info("Feature refinement is explicitly disabled by 'use_feature_refinement=False'.")
            features_for_snappy_dict = None


        # Prepare refinement_surface_levels for _generate_snappy_mesh_dict
        surface_levels_dict = {
            stl_file_path.stem: (refinement_surface_level, refinement_surface_level),
            "bottom": (refinement_surface_level, refinement_surface_level) # Assuming 'bottom' is always a relevant surface
        }
        # If the user provides custom refinement_surface_levels, they would override defaults inside _generate_snappy_mesh_dict
        # Here we only pass the `refinement_surface_level` from `generate_snappy_mesh_from_stl` as the base level.
        # If more granular control is needed from the top-level function, `refinement_surface_levels`
        # in `generate_snappy_mesh_from_stl` should be a Dict[str, Tuple[int, int]] itself.
        # For now, I'm adapting the single `refinement_surface_level` to the new dict format of `_generate_snappy_mesh_dict`.

        # Generate snappyHexMeshDict, passing all the new parameters
        snappy_mesh_dict_content = _generate_snappy_mesh_dict(
            surface_file_name=stl_file_path.name,
            bounding_box_min=bounding_box_min,
            bounding_box_max=bounding_box_max,
            location_in_mesh=location_in_mesh,
            
            # Refinement Controls
            refinement_surface_levels=surface_levels_dict, # Pass the dictionary
            refinement_features_level=refinement_features_level,
            volume_refinement_regions=volume_refinement_regions, # Pass through
            custom_geometry_regions=custom_geometry_regions, # Pass through

            # Snap Controls
            n_smooth_patch=n_smooth_patch,
            snap_tolerance=snap_tolerance,
            n_solve_iter=n_solve_iter,
            n_relax_iter_snap=n_relax_iter_snap,
            n_feature_snap_iter=n_feature_snap_iter,
            explicit_feature_snap=explicit_feature_snap,
            implicit_feature_snap=implicit_feature_snap,
            multi_region_feature_snap=multi_region_feature_snap,

            # Global Add Layers Controls
            add_layers_globally=(n_layer > 0), # Control based on n_layer
            global_first_layer_thickness=global_first_layer_thickness,
            global_expansion_ratio=global_expansion_ratio,
            global_min_layer_thickness_relative=global_min_layer_thickness_relative,
            feature_angle=feature_angle,
            slip_feature_angle=slip_feature_angle,
            n_grow=n_grow,
            max_face_thickness_ratio=max_face_thickness_ratio,
            n_buffer_cells_no_extrude=n_buffer_cells_no_extrude,
            n_layer_iter=n_layer_iter,
            n_smooth_normals=n_smooth_normals,
            n_smooth_surface_normals=n_smooth_surface_normals,
            min_medial_axis_angle=min_medial_axis_angle,
            n_medial_axis_iter=n_medial_axis_iter,
            max_thickness_to_medial_ratio=max_thickness_to_medial_ratio,
            n_smooth_thickness=n_smooth_thickness,
            n_relax_iter_add_layers=n_relax_iter_add_layers,
            n_relaxed_iter_layer=n_relaxed_iter_layer,

            # Patch-specific layer overrides (only for the primary STL surface)
            patch_n_surface_layers=n_layer, # Pass n_layer to patch_n_surface_layers
            patch_first_layer_thickness=patch_first_layer_thickness,
            patch_expansion_ratio=patch_expansion_ratio,
            
            features=features_for_snappy_dict,
            enable_features=use_feature_refinement,

            min_cell_size=min_cell_size,
            max_global_cells=max_global_cells,
            n_cells_between_levels=n_cells_between_levels,

            # Mesh Quality Controls
            max_non_ortho=max_non_ortho,
            max_boundary_skewness=max_boundary_skewness,
            max_internal_skewness=max_internal_skewness,
            max_concave=max_concave,
            min_vol=min_vol,
            min_tet_quality=min_tet_quality,
            min_area=min_area,
            min_twist=min_twist,
            min_determinant=min_determinant,
            min_face_weight=min_face_weight,
            min_vol_ratio=min_vol_ratio,
            min_triangle_twist=min_triangle_twist,
            error_reduction=error_reduction,
            n_smooth_scale=n_smooth_scale,
        )
        snappy_mesh_dict_path = case_output_path / "system" / "snappyHexMeshDict"
        snappy_mesh_dict_path.write_text(snappy_mesh_dict_content)
        logging.info(f"Generated {snappy_mesh_dict_path}")
        generated_files_list.append(str(snappy_mesh_dict_path))

        # 运行 snappyHexMesh
        snappy_command = f'source {openfoam_path}/etc/bashrc && snappyHexMesh -overwrite'
        logging.info(f"Executing snappyHexMesh command: {snappy_command}")
        snappy_process = subprocess.run(
            snappy_command,
            shell=True,
            executable="/usr/bin/bash",
            capture_output=True,
            text=True,
            check=False,
            timeout=3600
        )
        full_log_content += f"\n--- snappyHexMesh Output ---\n"
        full_log_content += snappy_process.stdout
        full_log_content += snappy_process.stderr

        if snappy_process.returncode != 0:
            logging.error(f"snappyHexMesh failed. Stderr: {snappy_process.stderr}\nStdout: {snappy_process.stdout}")
            log_file_path.write_text(full_log_content)
            current_log_summary = _create_log_summary_detailed(full_log_content)
            return {
                "status": "failure",
                "message": f"snappyHexMesh failed: {snappy_process.stderr.strip()}",
                "case_output_path": case_output_path,
                "generated_files": generated_files_list,
                "log_content": "" if not return_full_log else full_log_content,
                "log_summary": current_log_summary
            }
        logging.info("snappyHexMesh completed successfully.")

        # --- Mesh Check Functionality Added Here ---
        logging.info("Running checkMesh...")
        check_mesh_command = f'source {openfoam_path}/etc/bashrc && checkMesh'
        try:
            check_mesh_process = subprocess.run(
                check_mesh_command,
                shell=True,
                executable="/usr/bin/bash",
                cwd=case_output_path, # Ensure checkMesh runs in the case directory
                capture_output=True,
                text=True,
                check=False, # Set to False to capture output even on non-zero exit for warnings
                timeout=300
            )
            full_log_content += f"\n--- checkMesh Output ---\n"
            full_log_content += check_mesh_process.stdout
            full_log_content += check_mesh_process.stderr
            
            if check_mesh_process.returncode != 0:
                logging.warning(f"checkMesh completed with warnings/errors. Stderr: {check_mesh_process.stderr}\nStdout: {check_mesh_process.stdout}")
            else:
                logging.info("checkMesh completed successfully.")
        except subprocess.TimeoutExpired as e:
            full_log_content += f"\ncheckMesh command timed out after {e.timeout} seconds.\n"
            logging.error(f"checkMesh timed out for {case_name}.")
        except FileNotFoundError:
            logging.error("checkMesh command not found. Please ensure OpenFOAM environment is sourced.")
            full_log_content += "\nError: checkMesh command not found. Ensure OpenFOAM environment is sourced.\n"
        except Exception as e:
            logging.error(f"An unexpected error occurred during checkMesh: {e}")
            full_log_content += f"\nAn unexpected error occurred during checkMesh: {e}\n"
        # --- End of Mesh Check Functionality ---

        log_file_path.write_text(full_log_content)
        generated_files_list.append(str(log_file_path))

        logging.info("snappyHexMesh generation process completed successfully.")
        
        current_log_summary = _create_log_summary_detailed(full_log_content)
        return {
            "status": "success",
            "message": "SnappyHexMesh generation successful.",
            "case_output_path": case_output_path,
            "generated_files": generated_files_list,
            "log_content": "" if not return_full_log else full_log_content, # Conditionally include full log
            "log_summary": current_log_summary # Always include summary
        }

    except subprocess.TimeoutExpired as e:
        full_log_content += f"\nCommand timed out after {e.timeout} seconds.\n"
        if e.stdout:
            full_log_content += f"Stdout: {e.stdout}\n"
        if e.stderr:
            full_log_content += f"Stderr: {e.stderr}\n"
        log_file_path.write_text(full_log_content)
        logging.error(f"Meshing process timed out for {case_name}.")
        current_log_summary = _create_log_summary_detailed(full_log_content)
        return {
            "status": "timeout",
            "message": f"Meshing process timed out after {e.timeout} seconds.",
            "case_output_path": case_output_path, 
            "generated_files": generated_files_list, 
            "log_content": "" if not return_full_log else full_log_content,
            "log_summary": current_log_summary
        }
    except Exception as e:
        full_log_content += f"\nAn unexpected error occurred: {e}\n"
        log_file_path.write_text(full_log_content)
        logging.exception(f"An unexpected error occurred during snappyHexMesh generation for {case_name}.")
        current_log_summary = _create_log_summary_detailed(full_log_content)
        return {
            "status": "failure",
            "message": f"An unknown error occurred during snappyHexMesh generation: {e}",
            "case_output_path": case_output_path, 
            "generated_files": generated_files_list, 
            "log_content": "" if not return_full_log else full_log_content,
            "log_summary": current_log_summary
        }
    finally:
        if os.getcwd() != original_cwd:
            os.chdir(original_cwd)
            logging.info(f"Changed back to original directory: {original_cwd}")

#===============================================================================
# Helper functions
#===============================================================================

# TODO: 考虑使用对比原始图片和STL在各个方向上的截图确定各个方向 
def _get_stl_bounding_box(stl_file_path: Path) -> Tuple[List[float], List[float]]:
    """
    Calculates the bounding box (min and max coordinates) of an STL file.

    Args:
        stl_file_path (Path): The path to the STL file.

    Returns:
        Tuple[List[float], List[float]]: A tuple containing two lists:
                                         - [x_min, y_min, z_min]
                                         - [x_max, y_max, z_max]
                                         Returns ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0]) on error.
    """
    if not stl_file_path.exists():
        logging.error(f"STL file not found: {stl_file_path}")
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    if not stl_file_path.is_file():
        logging.error(f"Provided path is not a file: {stl_file_path}")
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]

    try:
        # Load the STL mesh
        your_mesh = mesh.Mesh.from_file(str(stl_file_path))

        # Combine all points into a single array
        points = your_mesh.vectors.reshape(-1, 3)

#==================================== new code ====================================
        # need to rotate the points to align with the xoy plane, especially for car models, head should be in the -x direction, tires should be in -z direction
        def detect_vehicle_orientation(points):
            min_coords = np.min(points, axis=0)
            max_coords = np.max(points, axis=0)
            extents = max_coords - min_coords
            sorted_indices = np.argsort(extents)[::-1]  # 从大到小排序
            longest_axis = sorted_indices[0]  # 最长尺寸 - 应该是车辆长度
            second_axis = sorted_indices[1]   # 次长尺寸 - 应该是车辆宽度
            shortest_axis = sorted_indices[2] # 最短尺寸 - 应该是车辆高度
            # 目标：最长轴->X轴，次长轴->Y轴，最短轴->Z轴，且车头朝-X
            rotations = []
            # 第一步：将最长轴对齐到X轴
            if longest_axis == 1:  # 当前Y方向最长，需要绕Z轴旋转
                angle = -np.pi/2 if extents[0] > extents[2] else np.pi/2
                rotations.append(create_rotation_matrix(angle, [0, 0, 1]))
                logging.info("旋转: Y->X")
            elif longest_axis == 2:  # 当前Z方向最长，需要绕Y轴旋转
                angle = np.pi/2 if extents[0] > extents[1] else -np.pi/2
                rotations.append(create_rotation_matrix(angle, [0, 1, 0]))
                logging.info("旋转: Z->X")
            # 应用第一步旋转
            if rotations:
                points = apply_rotation(points, rotations[-1])
                # 重新计算尺寸
                min_coords = np.min(points, axis=0)
                max_coords = np.max(points, axis=0)
                extents = max_coords - min_coords
            # 第二步,检查当前哪个轴是高度方向（应该是最短轴），把它转到Z轴    
            current_extents = np.max(points, axis=0) - np.min(points, axis=0)
            current_short_axis = np.argmin(current_extents)
            if current_short_axis == 1:  # Y轴最短，需要绕X轴旋转
                rotations.append(create_rotation_matrix(np.pi/2, [1, 0, 0]))
                points = apply_rotation(points, rotations[-1])
            logging.info(f"调整高度方向: {['X','Y','Z'][current_short_axis]}->Z")

            # 第三步：确保车头朝-X方向
            # 通过比较前后部分的特征来判断车头方向
            x_center = (min_coords[0] + max_coords[0]) / 2
            front_points = points[points[:, 0] > x_center]  # X值较大的部分
            rear_points = points[points[:, 0] < x_center]   # X值较小的部分
            front_thick = np.max(front_points[2]) - np.min(front_points[2])
            rear_thick = np.max(rear_points[2]) - np.min(rear_points[2])
            front_center = np.mean(front_points[2])
            rear_center = np.mean(rear_points[2])
            if front_center<rear_center:
            #if front_thick>rear_thick:  # 前半部分厚度更小
                logging.info("检测到车头可能在+X方向，需要翻转")
                rotations.append(create_rotation_matrix(np.pi, [0, 1, 0]))  # 绕Y轴转180度
                points = apply_rotation(points, rotations[-1])
            else:
                logging.info("车头方向已正确(-X)")
           
            min_coords = np.min(points, axis=0)
            max_coords = np.max(points, axis=0)            
            # 第四步：确保轮胎朝-Z方向
            # 通过比较顶部和底部的薄盒子的投影区域来确定相对位置
            z_range = max_coords[2] - min_coords[2]
            compare_range = [0.01,0.03,0.05]
            topArea = []
            bottomArea = []
            for ratio in compare_range:
                top_points = points[points[:, 2] > (max_coords[2] - ratio*z_range)]  # Z值较大的部分
                bottom_points = points[points[:, 2] < (min_coords[2] + ratio*z_range)]   # Z值较小的部分
                top_points_max = np.max(top_points, axis=0)
                top_points_min = np.min(top_points, axis=0)
                bottom_points_max = np.max(bottom_points, axis=0)
                bottom_points_min = np.min(bottom_points, axis=0)
                topArea.append((top_points_max[0]-top_points_min[0])*(top_points_max[1]-top_points_min[1]))
                bottomArea.append((bottom_points_max[0]-bottom_points_min[0])*(bottom_points_max[1]-bottom_points_min[1]))

            #print(top_points_max[0]-top_points_min[0],top_points_max[1]-top_points_min[1],bottom_points_max[0]-bottom_points_min[0],bottom_points_max[1]-bottom_points_min[1])

            #if (top_points_max[0]-top_points_min[0])*(top_points_max[1]-top_points_min[1]) < (bottom_points_max[0]-bottom_points_min[0])*(bottom_points_max[1]-bottom_points_min[1]):  
            if max(topArea) < max(bottomArea):
                logging.info("轮胎方向已正确(-Z)")
            else:
                logging.info("检测到轮胎可能在+Z方向，需要翻转")
                rotations.append(create_rotation_matrix(np.pi, [1, 0, 0]))  # 绕Y轴转180度
                points = apply_rotation(points, rotations[-1])
            return rotations

        def create_rotation_matrix(angle, axis):
            """创建绕指定轴旋转的矩阵"""
            axis = np.array(axis)
            axis = axis / np.linalg.norm(axis)  # 单位化
            
            cos_a = np.cos(angle)
            sin_a = np.sin(angle)
            one_minus_cos = 1 - cos_a
            
            # 罗德里格斯旋转公式
            rotation_matrix = np.array([
                [cos_a + axis[0]*axis[0]*one_minus_cos, 
                axis[0]*axis[1]*one_minus_cos - axis[2]*sin_a,
                axis[0]*axis[2]*one_minus_cos + axis[1]*sin_a],
                
                [axis[1]*axis[0]*one_minus_cos + axis[2]*sin_a,
                cos_a + axis[1]*axis[1]*one_minus_cos,
                axis[1]*axis[2]*one_minus_cos - axis[0]*sin_a],
                
                [axis[2]*axis[0]*one_minus_cos - axis[1]*sin_a,
                axis[2]*axis[1]*one_minus_cos + axis[0]*sin_a,
                cos_a + axis[2]*axis[2]*one_minus_cos]
            ])
            
            return rotation_matrix

        def apply_rotation(points, rotation_matrix):
            """应用旋转矩阵到点集"""
            return (rotation_matrix @ points.T).T
        
        # 检测并获取需要的旋转序列
        rotations = detect_vehicle_orientation(points) 
        # 应用所有旋转
        current_points = points.copy()
        for i, rot in enumerate(rotations):
            current_points = apply_rotation(current_points, rot)
            print(f"应用旋转 {i+1}")
        # 平移到地面 (Z=0)
        min_z = np.min(current_points[:, 2])
        translation = np.array([0, 0, -min_z])
        final_points = current_points + translation
        # 水平居中（可选）
        center_x = (np.min(final_points[:, 0]) + np.max(final_points[:, 0])) / 2
        center_y = (np.min(final_points[:, 1]) + np.max(final_points[:, 1])) / 2
        final_points[:, 0] -= center_x
        final_points[:, 1] -= center_y
        # 更新
        points = final_points
        your_mesh.vectors = final_points.reshape(-1, 3, 3)
        your_mesh.save(str(stl_file_path))
#==================================== new code ====================================

        # Calculate min and max coordinates for each dimension
        min_coords = np.min(points, axis=0).tolist()
        max_coords = np.max(points, axis=0).tolist()

        logging.info(f"Calculated bounding box for {stl_file_path}: Min={min_coords}, Max={max_coords}")
        return min_coords, max_coords
    except Exception as e:
        logging.error(f"Error calculating STL bounding box for {stl_file_path}: {e}")
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]

def _generate_block_mesh_dict(
    case_path: Path,
    bounding_box_min: List[float],
    bounding_box_max: List[float],
    refinement_level: List[int] = [50, 20, 20],
    mode: int = 1
) -> Dict[str, str]:
    """
    Generates the content for the blockMeshDict file based on a selected mode.

    Args:
        case_path (Path): The path to the OpenFOAM case directory.
        bounding_box_min (List[float]): [x_min, y_min, z_min] of the STL model's bounding box.
        bounding_box_max (List[float]): [x_max, y_max, z_max] of the STL model's bounding box.
        refinement_level (List[int]): Base mesh cell count in each direction [nx, ny, nz].
        mode (int): 0 for 'in-air' analysis, 1 for 'ground effect' analysis.
    
    Returns:
        Dict[str, str]: A dictionary with the relative path "system/blockMeshDict" and its content.
    """

    # 计算原始边界框的尺寸
    original_x_span = bounding_box_max[0] - bounding_box_min[0]
    original_y_span = bounding_box_max[1] - bounding_box_min[1]
    original_z_span = bounding_box_max[2] - bounding_box_min[2]

    # 初始化调整后的边界
    adjusted_min = list(bounding_box_min)
    adjusted_max = list(bounding_box_max)
    grading_str = ""

    # 根据模式选择计算域和分级
    if mode == 0:
        # 模式0：空中流场分析
        adjusted_min[0] = bounding_box_min[0] - original_x_span/2
        adjusted_max[0] = bounding_box_max[0] + 3*original_x_span/2 
        adjusted_min[1] = bounding_box_min[1] - (2 * original_y_span)/2
        adjusted_max[1] = bounding_box_min[1] + (2 * original_y_span)/2
        adjusted_min[2] = bounding_box_min[2] - original_z_span 
        adjusted_max[2] = bounding_box_max[2] + original_z_span 
        bottom_type = "slip"
        # 硬编码 Y 方向分级
        grading_str = """simpleGrading
    (
        // X 方向分级：在模型和尾流区域加密
        (
            (0.15 0.15 0.5)
            (0.5 0.5 1)
            (0.35 0.35 2)
        )
        // Y 方向分级：在模型区域加密 (模式0)
        (
            (0.3 0.3 0.5)
            (0.4 0.4 1)
            (0.3 0.3 2)
        )
        // Z 方向分级：在模型区域加密
        (
            (0.2 0.2 0.5)
            (0.6 0.6 1)
            (0.2 0.2 2)
        )
    )"""

    elif mode == 1:
        # 模式1：地面流场分析（保持原样）
        adjusted_min[0] = bounding_box_min[0] - original_x_span/2
        adjusted_max[0] = bounding_box_max[0] + 3*original_x_span/2 
        adjusted_min[2] = bounding_box_min[2]
        adjusted_max[2] = bounding_box_min[2] + (4* original_z_span)/2
        adjusted_min[1] = bounding_box_min[1] - original_y_span
        adjusted_max[1] = bounding_box_max[1] + original_y_span
        bottom_type = "wall"
        # 硬编码分级
        grading_str = """simpleGrading
    (
        // X 方向分级：在模型和尾流区域加密
        (
            (0.15 0.15 0.5)
            (0.5 0.5 1)
            (0.35 0.35 2)
        )
        // Y 方向分级：在模型区域加密 (模式1)
        (
            (0.05 0.05 0.5)
            (0.3 0.3 1)
            (0.65 0.65 2)
        )
        // Z 方向分级：在模型区域加密
        (
            (0.2 0.2 0.5)
            (0.6 0.6 1)
            (0.2 0.2 2)
        )
    )"""

    # 生成 blockMeshDict 的内容
    block_mesh_dict_content = f"""/*--------------------------------*- C++ -*----------------------------------*\\
| =========                 |
| \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
|  \\    /   O peration     | Website:  https://openfoam.org
|   \\  /    A nd           | Version:  2406
|    \\/     M anipulation  |
\*---------------------------------------------------------------------------*/
FoamFile
{{
    version      2.0;
    format       ascii;
    class        dictionary;
    location     "system";
    object       blockMeshDict;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //
scale 1;
vertices
(
    ({adjusted_min[0]} {adjusted_min[1]} {adjusted_min[2]}) // 0
    ({adjusted_max[0]} {adjusted_min[1]} {adjusted_min[2]}) // 1
    ({adjusted_max[0]} {adjusted_max[1]} {adjusted_min[2]}) // 2
    ({adjusted_min[0]} {adjusted_max[1]} {adjusted_min[2]}) // 3
    ({adjusted_min[0]} {adjusted_min[1]} {adjusted_max[2]}) // 4
    ({adjusted_max[0]} {adjusted_min[1]} {adjusted_max[2]}) // 5
    ({adjusted_max[0]} {adjusted_max[1]} {adjusted_max[2]}) // 6
    ({adjusted_min[0]} {adjusted_max[1]} {adjusted_max[2]}) // 7
);
blocks
(
    hex (0 1 2 3 4 5 6 7) ({refinement_level[0]} {refinement_level[1]} {refinement_level[2]}) {grading_str}
);
edges
(
);
boundary
(
    inlet
    {{
        type patch;
        faces
        (
            (0 4 7 3)
        );
    }}
    outlet
    {{
        type patch;
        faces
        (
            (1 2 6 5)
        );
    }}
    front
    {{
        type slip;
        faces
        (
            (3 7 6 2)
        );
    }}
    back
    {{
        type slip;
        faces
        (
            (0 1 5 4)
        );
    }}
    top
    {{
        type slip;
        faces
        (
            (4 5 6 7)
        );
    }}
    bottom
    {{
        type {bottom_type};
        faces
        (
            (0 3 2 1)
        );
    }}
);
mergePatchPairs
(
);

// ************************************************************************* //
"""
    return {"system/blockMeshDict": block_mesh_dict_content}

def _generate_fv_schemes_dict() -> str:
    """
    Generates the content for a minimal fvSchemes file.
    """
    return """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      fvSchemes;
}

ddtSchemes
{
    default         steadyState;
}

gradSchemes
{
    default         Gauss linear;
}

divSchemes
{
    default         none;
    div(phi,U)      bounded Gauss linearUpwindV grad(U);
    div(phi,k)      bounded Gauss upwind;
    div(phi,omega)  bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}

laplacianSchemes
{
    default         Gauss linear corrected;
}

interpolationSchemes
{
    default         linear;
}

snGradSchemes
{
    default         corrected;
}

wallDist
{
    method meshWave;
}

// ************************************************************************* //
"""

def _generate_fv_solution_dict() -> str:
    """
    Generates the content for a minimal fvSolution file.
    """
    return """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      fvSolution;
}

solvers
{
    p
    {
        solver         GAMG;
        tolerance      1e-06;
        relTol         0.01;
        smoother       GaussSeidel;
        nPreSweeps     0;
        nPostSweeps    2;
        cacheAgglomeration true;
        agglomerator   faceAreaPair;
        mergeLevels    1;
    }

    U
    {
        solver         PBiCG;
        preconditioner DILU;
        tolerance      1e-06;
        relTol         0.01;
    }
    
    k
    {
        solver         smoothSolver;
        smoother       symGaussSeidel;
        tolerance      1e-05;
        relTol         0.1;
    }

    omega
    {
        solver         smoothSolver;
        smoother       symGaussSeidel;
        tolerance      1e-05;
        relTol         0.1;
    }
    }

SIMPLE
{
    nNonOrthogonalCorrectors 0;
    pRefCell        0;
    pRefValue       0;
}

relaxationFactors
{
    p              0.2;
    U              0.5;
    k              0.3;
    omega          0.3;
}

// ************************************************************************* //
"""

def _generate_snappy_mesh_dict(
    surface_file_name: str,
    # 新增参数: 模型的最小和最大边界框
    bounding_box_min: List[float],
    bounding_box_max: List[float],
    location_in_mesh: Tuple[float, float, float] = (0.01, 0.01, 0.01),
    
    # Refinement Controls
    # Changed to dictionary for per-surface control
    refinement_surface_levels: Optional[Dict[str, Tuple[int, int]]] = None,
    refinement_features_level: int = 5, # Changed default to 5 as per user's snappyHexMeshDict
    
    # Generic volume refinement regions (contains mode and levels, but NO geometry definition here)
    volume_refinement_regions: Optional[Dict[str, Dict[str, Any]]] = None,
    
    # Custom geometry definitions (e.g., searchableBox, searchableSphere) for refinement regions
    # These definitions will go into the main 'geometry' block
    custom_geometry_regions: Optional[Dict[str, Dict[str, Any]]] = None,

    # Snap Controls
    n_smooth_patch: int = 20, # Changed default to 20
    snap_tolerance: float = 0.5, # Changed default to 0.5
    n_solve_iter: int = 80, # Changed default to 80
    n_relax_iter_snap: int = 20, # Changed default to 20
    n_feature_snap_iter: int = 20, # Changed default to 20
    explicit_feature_snap: bool = True,
    implicit_feature_snap: bool = False,
    multi_region_feature_snap: bool = False,

    # Global Add Layers Controls
    add_layers_globally: bool = True, # Explicitly control addLayers
    global_first_layer_thickness: float = 1e-6, # Changed default to 1e-6
    global_expansion_ratio: float = 1.15, # Changed default to 1.15
    global_min_layer_thickness_relative: float = 0.05,
    feature_angle: float = 100.0,
    slip_feature_angle: float = 90.0,
    n_grow: int = 0,
    max_face_thickness_ratio: float = 0.3,
    n_buffer_cells_no_extrude: int = 10,
    n_layer_iter: int = 80, # Changed default to 80
    n_smooth_normals: int = 10,
    n_smooth_surface_normals: int = 10,
    min_medial_axis_angle: float = 80.0,
    n_medial_axis_iter: int = 10,
    max_thickness_to_medial_ratio: float = 0.3,
    n_smooth_thickness: int = 10,
    n_relax_iter_add_layers: int = 10, # Changed default to 10
    n_relaxed_iter_layer: int = 30, # Changed default to 30

    # Patch-specific layer overrides (simplified from surface_layer_overrides)
    patch_n_surface_layers: Optional[int] = None,
    patch_first_layer_thickness: Optional[float] = None,
    patch_expansion_ratio: Optional[float] = None,

    features: Optional[List[Dict]] = None, # Used for manual .eMesh file specification
    enable_features: bool = True, # Controls whether to enable feature refinement in snappyHexMeshDict

    min_cell_size: float = 1e-5, # Changed default to 1e-5
    max_global_cells: int = 20000000, # Added default
    n_cells_between_levels: int = 2, # Changed default to 2

    # Mesh Quality Controls (defaults are as per user's first snappyHexMeshDict)
    max_non_ortho: int = 60,
    max_boundary_skewness: int = 20,
    max_internal_skewness: int = 20,
    max_concave: int = 80,
    min_vol: float = 1e-13,
    min_tet_quality: float = 1e-10,
    min_area: float = 1e-6,
    min_twist: float = 0.05,
    min_determinant: float = 0.001,
    min_face_weight: float = 0.02,
    min_vol_ratio: float = 0.01,
    min_triangle_twist: float = 0.001,
    error_reduction: float = 0.75,
    n_smooth_scale: int = 4,
) -> str:
    """
    Generates the content for system/snappyHexMeshDict.
    """

    stl_file_name_path = Path(surface_file_name)
    stl_file_name_without_ext = stl_file_name_path.stem
    if stl_file_name_without_ext.endswith(".stl"):
        stl_file_name_without_ext = Path(stl_file_name_without_ext).stem

    # 计算模型的尺寸 (x, y, z)
    x_dim = bounding_box_max[0] - bounding_box_min[0]
    y_dim = bounding_box_max[1] - bounding_box_min[1]
    z_dim = bounding_box_max[2] - bounding_box_min[2]

    # --- Geometry Definition ---
    geometry_str = f"""
    {surface_file_name}
    {{
        type triSurfaceMesh;
        name {stl_file_name_without_ext};
    }}
"""
    # 动态计算新的局部加密区域尺寸
    default_snappy_geometries = {
        "underCarChannel": {
            "type": "searchableBox",
            "min": (-0.6 * x_dim, -0.1 * y_dim, -0.6 * z_dim),
            "max": (0.6 * x_dim, 0.3 * y_dim, 0.6 * z_dim)
        },
        "carSurroundingSphere": {
            "type": "searchableSphere",
            "centre": (0.0, 0.3 * y_dim, 0.0),
            "radius": 0.6 * x_dim
        },
        "wakeRegionBox": {
            "type": "searchableBox",
            "min": (0.4 * x_dim, -0.1 * y_dim, -0.6 * z_dim),
            "max": (1.4 * x_dim, 1.1 * y_dim, 0.6 * z_dim)
        }
    }

    # Determine which geometry regions to include based on user input or defaults
    geometries_to_include = {}
    if custom_geometry_regions:
        geometries_to_include.update(custom_geometry_regions)
    else:
        # If no custom geometries, include the default snappyHexMesh ones
        geometries_to_include.update(default_snappy_geometries)

    for region_name, region_params in geometries_to_include.items():
        # Only add geometry to the main block if it's a searchable type or custom
        geom_type = region_params.get('type')
        if geom_type in ["searchableBox", "searchableSphere", "triSurfaceMesh"]:
            geometry_str += f"""
    {region_name}
    {{
        type {geom_type};
"""
            if geom_type == "searchableBox":
                min_coords = region_params.get('min')
                max_coords = region_params.get('max')
                if min_coords and max_coords:
                    geometry_str += f"""        min ({min_coords[0]} {min_coords[1]} {min_coords[2]});
        max ({max_coords[0]} {max_coords[1]} {max_coords[2]});
"""
            elif geom_type == "searchableSphere":
                center = region_params.get('centre')
                radius = region_params.get('radius')
                if center is not None and radius is not None:
                    geometry_str += f"""        centre ({center[0]} {center[1]} {center[2]});
        radius {radius};
"""
            elif geom_type == "triSurfaceMesh":
                file_path = region_params.get('file')
                if file_path:
                    geometry_str += f"""        file "{file_path}";
"""
            geometry_str += "    }\n"


    # --- Location In Mesh Handling ---
    # location_in_mesh_str = f"({location_in_mesh[0]} {location_in_mesh[1]} {location_in_mesh[2]})"
    location_in_mesh_str = "(0.01 0.01 0.01)"

    # --- Features (Edge Refinement) Handling ---
    features_block_str = ""
    features_str_parts = []

    # Prioritize 'features' parameter for manual .eMesh files
    if features:
        for feature_dict in features:
            file_name = feature_dict.get("file", f"{stl_file_name_without_ext}.eMesh")
            level = feature_dict.get("level", refinement_features_level)
            features_str_parts.append(f"""
            {{
                file "{file_name}";
                level {level};
            }}""")
    elif enable_features: # If no 'features' provided but enabled, use default .eMesh
        features_str_parts.append(f"""
            {{
                file "{stl_file_name_without_ext}.eMesh";
                level {refinement_features_level};
            }}""")

    if features_str_parts:
        features_block_str = f"""
    features
    (
        {''.join(features_str_parts)}
    );
"""
    else:
        features_block_str = f"""
    features
    (
    );
"""

    # --- Refinement Surfaces Handling ---
    refinement_surfaces_str = "\n    refinementSurfaces\n    {\n"
    
    # Default surface refinements from user's first snappyHexMeshDict
    default_refinement_surface_levels = {
        stl_file_name_without_ext: (4, 4), # "F_D_WM_WW_0001"
        "bottom": (4, 4)
    }

    # Merge default and user-provided refinements
    active_refinement_surface_levels = default_refinement_surface_levels.copy()
    if refinement_surface_levels:
        active_refinement_surface_levels.update(refinement_surface_levels)

    for surface_name, levels in active_refinement_surface_levels.items():
        refinement_surfaces_str += f"""
        "{surface_name}"
        {{
            level ({levels[0]} {levels[1]});
        }}
"""
    refinement_surfaces_str += "    }\n"


    # --- Refinement Regions Handling ---
    # Default refinement regions (levels and mode) from user's first snappyHexMeshDict
    default_volume_refinement_regions = {
        "carSurroundingSphere": {
            "mode": "inside",
            "levels": [(0, 3)]
        },
        "wakeRegionBox": {
            "mode": "inside",
            "levels": [(0, 4)]
        },
        "underCarChannel": {
            "mode": "inside",
            "levels": [(0, 2)]
        }
    }
    
    # Merge default and user-provided refinement regions parameters (mode and levels)
    current_volume_refinement_regions = default_volume_refinement_regions.copy()
    if volume_refinement_regions:
        current_volume_refinement_regions.update(volume_refinement_regions)

    refinement_regions_str = "\n    refinementRegions\n    {\n"
    for region_name, params in current_volume_refinement_regions.items():
        mode = params.get('mode', 'inside')
        refinement_regions_str += f"""
        {region_name}
        {{
            mode {mode};
"""
        if 'levels' in params:
            levels_list = " ".join([f"({dist} {lvl})" for dist, lvl in params['levels']])
            refinement_regions_str += f"            levels ({levels_list});\n"
        
        # IMPORTANT: Geometry definition is NOT included here, only in the top-level 'geometry' block.
        refinement_regions_str += "        }\n"
    refinement_regions_str += "    }\n"


    # --- Layer Addition Controls Handling ---
    global_layer_settings_str = ""
    layers_sub_dict_str = ""

    if add_layers_globally:
        global_layer_settings_str = f"""
    addLayers true;
    relativeSizes true;
    firstLayerThickness {global_first_layer_thickness};
    expansionRatio {global_expansion_ratio};
    minThickness {global_min_layer_thickness_relative};
    featureAngle {feature_angle};
    slipFeatureAngle {slip_feature_angle};
    nGrow {n_grow};
    maxFaceThicknessRatio {max_face_thickness_ratio};
    nBufferCellsNoExtrude {n_buffer_cells_no_extrude};
    nLayerIter {n_layer_iter};
    nSmoothNormals {n_smooth_normals};
    nSmoothSurfaceNormals {n_smooth_surface_normals};
    minMedialAxisAngle {min_medial_axis_angle};
    nMedialAxisIter {n_medial_axis_iter};
    maxThicknessToMedialRatio {max_thickness_to_medial_ratio};
    nSmoothThickness {n_smooth_thickness};
    nRelaxIter {n_relax_iter_add_layers};
    nRelaxedIter {n_relaxed_iter_layer};
"""
        # Per-patch layer settings
        # Using default values from user's first snappyHexMeshDict if not overridden
        patch_layers_config = {
            f"{stl_file_name_without_ext}_.*": {
                "nSurfaceLayers": patch_n_surface_layers if patch_n_surface_layers is not None else 10,
                "firstLayerThickness": patch_first_layer_thickness if patch_first_layer_thickness is not None else 1e-6,
                "expansionRatio": patch_expansion_ratio if patch_expansion_ratio is not None else 1.15,
                "relaxLayers": True
            },
            "bottom": {
                "nSurfaceLayers": patch_n_surface_layers if patch_n_surface_layers is not None else 8,
                "firstLayerThickness": patch_first_layer_thickness if patch_first_layer_thickness is not None else 1e-6,
                "expansionRatio": patch_expansion_ratio if patch_expansion_ratio is not None else 1.15,
                "relaxLayers": True
            }
        }

        layers_str_parts = []
        for patch_name, layer_params in patch_layers_config.items():
            layers_str_parts.append(f"""
        "{patch_name}"
        {{
            nSurfaceLayers {layer_params["nSurfaceLayers"]};
            firstLayerThickness {layer_params["firstLayerThickness"]};
            expansionRatio {layer_params["expansionRatio"]};
            relaxLayers {"true" if layer_params["relaxLayers"] else "false"};
        }}""")

        if layers_str_parts:
            layers_sub_dict_str = f"""
    layers
    {{
        {''.join(layers_str_parts)}
    }};
"""
    else:
        global_layer_settings_str = "    addLayers false;"
        layers_sub_dict_str = "" # No layers sub-dictionary if addLayers is false


    # --- Construct the full dictionary content ---
    snappy_hex_mesh_dict_content = f"""/*--------------------------------*- C++ -*----------------------------------*\\
| =========                               |
| OpenFOAM: The Open Source CFD Toolbox    |
| \\\\      /  F ield       | Website:  www.openfoam.com        |
|  \\\\    /  O peration     | Version:  2406                  |
|   \\\\  /   A nd           |                                  |
|     \\\\/   M anipulation  |                                  |
\*---------------------------------------------------------------------------*/
FoamFile
{{
    format              ascii;
    class               dictionary;
    location            "system";
    object              snappyHexMeshDict;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

// Steps to execute
castellatedMesh              true;
snap                         true;
addLayers                    {("true" if add_layers_globally else "false")};
mergeTolerance 1e-6; // 合并公差

// Geometry definition
geometry
{{{geometry_str}
}};

// Mesh generation controls
castellatedMeshControls
{{
    // Surface refinement: 对特定表面进行网格细化
{refinement_surfaces_str}

    // Feature edge refinement (Conditional inclusion)
{features_block_str}

    // Region refinement: 对特定区域进行体积网格细化
{refinement_regions_str}

    // Place locationInMesh here: 用于确定流体区域的种子点
    locationInMesh {location_in_mesh_str};
// Cell size and geometry relation
    maxLocalCells 1000000;
    maxGlobalCells {max_global_cells};
    minCellSize {min_cell_size};
    minRefinementCells 10;
    resolveFeatureAngle 30;
    allowFreeStandingZoneFaces false;

    // Minimum number of cells between different refinement levels
    nCellsBetweenLevels {n_cells_between_levels};
}}

snapControls
{{
    nSmoothPatch {n_smooth_patch};
    tolerance {snap_tolerance};
    nSolveIter {n_solve_iter};
    nRelaxIter {n_relax_iter_snap};
    nFeatureSnapIter {n_feature_snap_iter};
    explicitFeatureSnap {"true" if explicit_feature_snap else "false"};
    implicitFeatureSnap {"true" if implicit_feature_snap else "false"};
    multiRegionFeatureSnap {"true" if multi_region_feature_snap else "false"};
}}

addLayersControls
{{
{global_layer_settings_str}
{layers_sub_dict_str}
}}

meshQualityControls
{{
    maxNonOrtho {max_non_ortho};
    maxBoundarySkewness {max_boundary_skewness};
    maxInternalSkewness {max_internal_skewness};
    maxConcave {max_concave};
    minVol {min_vol};
    minTetQuality {min_tet_quality};
    minArea {min_area};
    minTwist {min_twist};
    minDeterminant {min_determinant};
    minFaceWeight {min_face_weight};
    minVolRatio {min_vol_ratio};
    minTriangleTwist {min_triangle_twist};
    errorReduction {error_reduction};
    nSmoothScale {n_smooth_scale};
}}


// How to write the mesh
writeFlags
(
    mesh // 写入最终网格
);
// Debug controls
debugFlags
(
    // writeIntermediate true; // 如果需要调试，可以开启此项，写入中间步骤的网格
);


// ************************************************************************* //
"""
    return snappy_hex_mesh_dict_content

def _create_log_summary_detailed(log_text: str, max_summary_lines: int = 50, max_summary_chars: int = 2000) -> str:
    """
    Creates a condensed summary of a log, including errors, warnings, and the last few lines.

    This optimized version includes more specific keywords to catch common OpenFOAM
    configuration and boundary condition errors.
    """
    lines = log_text.splitlines()
    critical_summary_lines = []
    
    # 增强的错误/警告关键字列表，包括常见的配置和边界条件错误
    error_warning_keywords = [
        "error", "fatal", "failed", "warning", "exception", "returncode",
        "unknown patch field type", # 边界条件类型错误
        "unknown patch",              # 边界名称错误或缺失
        "cannot find dictionary",   # 字典文件缺失
        "is undefined in dictionary",# 参数缺失
        "bad entry",                  # 配置文件格式错误
        "incorrect number of cell", # 网格错误
        "divergence",                 # 求解器发散
        "terminated with signal"      # 进程异常终止
    ]
    
    # 细化的排除列表，用于去除OpenFOAM启动和常规运行时的噪音
    log_exclusion_phrases = [
        # --- OpenFOAM 通用启动和横幅信息 ---
        "OpenFOAM",
        "| ========= ",
        "|     \\  /    O peration",
        "|    \\ /   A nd",
        "Build ", "Arch ", "Exec ", "Date ", "Host ", "PID ",
        "in file POSIX.C at line",
        "trapFpe: Floating point exception trapping enabled", # 浮点异常捕获信息，非错误
        
        # --- snappyHexMesh 诊断信息 ---
        "Checking faces in error :",
        "Displacement scaling for error reduction set to 0.",
        "errorReduction",
        "Restoring neighbours of faces in error.",
        "These will be restored to their original faces.",
        
        # --- 求解器常规输出 ---
        "Time =",
        "smoothSolver: Solving for",
        "GAMG: Solving for",
        "Finalising parallel run",
        "PISO loop", "SIMPLE loop",
        "MCorr loop",
        "Solving for",
        "DILUPBiCG",
        "DICPrecond",
        
        # --- 后处理和I/O信息 ---
        "Create mesh for time =",
        "VTK mesh topology:",
        "Wrote in",
        "End:",
        "Initial memory",
        "Final memory"
    ]

    # 首先，筛选出所有包含错误/警告关键字的行
    for line in lines:
        contains_error_keyword = any(keyword in line.lower() for keyword in error_warning_keywords)
        contains_exclusion_phrase = any(phrase in line for phrase in log_exclusion_phrases)

        if contains_error_keyword and not contains_exclusion_phrase:
            critical_summary_lines.append(line)
    
    # 其次，添加日志末尾的几行，以提供上下文
    last_lines = []
    # 确保只添加不包含在排除列表中的最后几行
    for line in reversed(lines):
        if not any(phrase in line for phrase in log_exclusion_phrases):
            last_lines.insert(0, line)
            if len(last_lines) >= 15: # 最多添加15行作为上下文
                break

    # 合并关键行和上下文，并去重
    combined_lines = list(set(critical_summary_lines + last_lines))
    # 保持原始日志的顺序，重新排序
    combined_lines.sort(key=lambda x: lines.index(x) if x in lines else 0)

    # 格式化输出
    if critical_summary_lines and last_lines:
        summary_text = "\n".join(critical_summary_lines) + "\n\n--- 最后日志行 (Last Log Lines) ---\n" + "\n".join(last_lines)
    else:
        summary_text = "\n".join(combined_lines)

    # 截断以控制总字符数
    if len(summary_text) > max_summary_chars:
        summary_text = summary_text[:max_summary_chars] + "\n... (Log summary truncated for brevity)"
    
    return summary_text.strip()