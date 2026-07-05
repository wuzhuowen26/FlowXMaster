import json
import re
import logging
from pathlib import Path
from typing import TypedDict, Optional, Dict, Any, Literal

from src.server import mcp


# TODO: 真的不需要 ManagedFileResult 和 ManageFilesResult 吗
# class ManagedFileResult(TypedDict):
#     """Result structure for manage_openfoam_case_files tool (for read operation)."""
#     status: str
#     message: str
#     file_content: Optional[str]
#     # For write/update operations, content will be None


# class ManageFilesResult(TypedDict):
#     """Result structure for manage_openfoam_case_files tool (for write/apply operations)."""
#     status: str
#     message: str
#     case_path: Path
#     modified_files_count: Optional[int]  # Number of files written/updated


@mcp.tool()
def manage_openfoam_case_files(
        case_path: Path,
        action: Literal["read", "write", "update"],  # Define allowed actions
        file_rel_path: Optional[str] = None,  # For read/update on single file
        content: Optional[str] = None,  # For write/update on single file
        llm_modifications_json: Optional[str] = None  # For batch write/update
) -> Any:  # Returns ManagedFileResult or ManageFilesResult based on action
    """
    Manages OpenFOAM case files by performing read, write, or update operations.
    This tool consolidates `generate_and_write_openfoam_files`, `read_openfoam_case_file`,
    and `apply_openfoam_file_changes`.

    Args:
        case_path (Path): The root path of the OpenFOAM case directory.
        action (Literal["read", "write", "update"]): The operation to perform.
            - "read": Reads the content of a single file.
            - "write": Writes/overwrites content to a single file or a batch of files.
            - "update": Applies modifications (overwrites) to a batch of files.
                        Functionally similar to "write" when provided with llm_modifications_json.
        file_rel_path (Optional[str]): The relative path to the file for "read" or single "write" operations.
        content (Optional[str]): The content to write/overwrite for a single file operation.
        llm_modifications_json (Optional[str]): A JSON string from the LLM.
                                                For "write"/"update" actions, keys are relative file paths
                                                and values are the *full new content* for those files.

    Returns:
        Union[ManagedFileResult, ManageFilesResult]: A dictionary containing the status and message.
                                                     For "read", includes 'file_content'.
                                                     For "write"/"update", includes 'case_path' and 'modified_files_count'.
    """
    # Define a maximum character limit for file content to prevent token overflow
    MAX_READ_CHARS = 5000

    if not case_path.is_dir():
        logging.error(f"Case path '{case_path}' does not exist or is not a directory.")
        return {
            "status": "failure",
            "message": f"Case path '{case_path}' does not exist or is not a directory. Cannot perform file operations.",
            "case_path": case_path,
            "modified_files_count": 0 if action in ["write", "update"] else None,
            "file_content": None if action == "read" else None
        }

    try: # <-- 最外层的 try 块，它会捕获内部的所有异常
        if action == "read":
            if not file_rel_path:
                logging.error("file_rel_path is required for 'read' action.")
                return {
                    "status": "failure",
                    "message": "file_rel_path is required for 'read' action.",
                    "file_content": None
                }
            full_file_path = case_path / file_rel_path
            if not full_file_path.exists() or not full_file_path.is_file():
                logging.warning(f"File not found or not a file for read: {full_file_path}")
                return {
                    "status": "failure",
                    "message": f"File '{file_rel_path}' not found or is not a file at '{case_path}'.",
                    "file_content": None
                }
            with open(full_file_path, 'r', encoding='utf-8') as f:
                file_content = f.read()
            
            # --- 新增的截断逻辑 ---
            read_message = f"File '{file_rel_path}' read successfully."
            if len(file_content) > MAX_READ_CHARS:
                file_content = file_content[:MAX_READ_CHARS] + "\n... (Content truncated to save tokens)"
                read_message = f"File '{file_rel_path}' read successfully. Content was truncated due to its large size ({len(file_content)} chars)."
            # --- 截断逻辑结束 ---

            logging.info(f"Successfully read file: {full_file_path}")
            return {
                "status": "success",
                "message": read_message,
                "file_content": file_content
            }

        elif action in ["write", "update"]:
            modifications: Dict[str, str] = {}
            if llm_modifications_json:
                modifications = json.loads(llm_modifications_json)
                if not isinstance(modifications, dict):
                    raise ValueError("Provided JSON for modifications is not a dictionary.")
            elif file_rel_path and content is not None:
                modifications[file_rel_path] = content
            else:
                logging.error(
                    "Either llm_modifications_json or (file_rel_path and content) must be provided for 'write'/'update' action.")
                return {
                    "status": "failure",
                    "message": "Missing parameters for file write/update operation.",
                    "case_path": case_path, "modified_files_count": 0
                }

            modified_count = 0
            for rel_path, new_content in modifications.items():
                # --- 改动开始：针对 fvSolution 文件添加 UFinal 和 pFinal 修正逻辑 ---
                if rel_path == "system/fvSolution":
                    logging.info("Checking for UFinal and pFinal in fvSolution content.")
                    
                    # 尝试解析 fvSolution 内容为字典，便于修改
                    # 移除这里多余的 try 块，让外层 try 捕获异常
                    # OpenFOAM 配置文件是类似字典的格式，但不是标准的JSON。
                    # 这里我们只能做简单的字符串检查或使用更复杂的解析器。
                    # 鉴于这是一个通用的MCP工具，最稳妥的是字符串修正。
                    
                    # 确保 solvers 块存在
                    if "solvers" not in new_content:
                        new_content = new_content.replace(
                            "dimensionedInternalField", 
                            "solvers\n{\n}\ndimensionedInternalField", 1) # 尝试在某个合理位置插入solvers块

                    # 检查 UFinal
                    if "UFinal" not in new_content and "U" in new_content:
                        # 尝试在U的solver设置下插入UFinal，或在solvers块末尾插入
                        # 这里采取一个较为激进的插入方式，直接在solvers块内部查找并插入
                        match_solvers = re.search(r"solvers\s*\{([^}]*)\}", new_content, re.DOTALL)
                        if match_solvers:
                            solvers_block_content = match_solvers.group(1)
                            if "U" in solvers_block_content:
                                # 尝试在U的solver设置后插入
                                u_pattern = r"(U\s*\{[^}]*\})"
                                if re.search(u_pattern, solvers_block_content):
                                    solvers_block_content = re.sub(u_pattern, r"\1\n         UFinal\n         {\n             tolerance 1e-05;\n             relTol 0;\n         }", solvers_block_content)
                                else: # U存在，但没找到特定模式，直接在solvers块末尾添加
                                    solvers_block_content += "\n         UFinal\n         {\n             tolerance 1e-05;\n             relTol 0;\n         }"
                            else: # U不存在，或者solvers块为空，直接添加U和UFinal
                                solvers_block_content += "\n         U\n         {\n             solver PBiCG;\n             preconditioner DILU;\n             tolerance 1e-06;\n             relTol 0.01;\n         }\n         UFinal\n         {\n             tolerance 1e-05;\n             relTol 0;\n         }"
                            new_content = new_content.replace(match_solvers.group(1), solvers_block_content)
                        else: # 如果没有solvers块，或者解析失败，直接在文件末尾追加
                            logging.warning("Could not find/parse 'solvers' block in fvSolution. Appending UFinal/pFinal.")
                            new_content += "\nsolvers\n{\n     UFinal\n     {\n         tolerance 1e-05;\n         relTol 0;\n     }\n}\n"
                        logging.info("Added/corrected UFinal in fvSolution.")

                    # 检查 pFinal
                    if "pFinal" not in new_content and "p" in new_content:
                        match_solvers = re.search(r"solvers\s*\{([^}]*)\}", new_content, re.DOTALL)
                        if match_solvers:
                            solvers_block_content = match_solvers.group(1)
                            if "p" in solvers_block_content:
                                p_pattern = r"(p\s*\{[^}]*\})"
                                if re.search(p_pattern, solvers_block_content):
                                    solvers_block_content = re.sub(p_pattern, r"\1\n         pFinal\n         {\n             tolerance 1e-05;\n             relTol 0;\n         }", solvers_block_content)
                                else:
                                    solvers_block_content += "\n         pFinal\n         {\n             tolerance 1e-05;\n             relTol 0;\n         }"
                            else: # p不存在，或者solvers块为空，直接添加p和pFinal
                                solvers_block_content += "\n         p\n         {\n             solver PCG;\n             preconditioner DIC;\n             tolerance 1e-06;\n             relTol 0.01;\n         }\n         pFinal\n         {\n             tolerance 1e-05;\n             relTol 0;\n         }"
                            new_content = new_content.replace(match_solvers.group(1), solvers_block_content)
                        else: # 如果没有solvers块，或者解析失败，直接在文件末尾追加
                            logging.warning("Could not find/parse 'solvers' block in fvSolution. Appending UFinal/pFinal.")
                            new_content += "\nsolvers\n{\n     pFinal\n     {\n         tolerance 1e-05;\n         relTol 0;\n     }\n}\n"
                        logging.info("Added/corrected pFinal in fvSolution.")
                # --- 改动结束 ---
                
                full_file_path = case_path / rel_path
                full_file_path.parent.mkdir(parents=True, exist_ok=True)
                with open(full_file_path, 'w', encoding='utf-8') as f:
                    f.write(new_content)
                logging.debug(f"Wrote/Updated file: {full_file_path}")
                modified_count += 1

            if modified_count == 0 and modifications:
                logging.warning("LLM provided modifications, but no changes were successfully applied.")
                return {
                    "status": "warning",
                    "message": "LLM provided modifications, but no files were successfully modified. Check paths/permissions.",
                    "case_path": case_path, "modified_files_count": 0
                }

            logging.info(f"Successfully {action}d {modified_count} file(s) in {case_path}.")
            return {
                "status": "success",
                "message": f"Successfully {action}d {modified_count} file(s) in {case_path}.",
                "case_path": case_path,
                "modified_files_count": modified_count
            }

        else:
            logging.error(f"Invalid action specified: {action}")
            return {
                "status": "failure",
                "message": f"Invalid action: {action}. Must be 'read', 'write', or 'update'.",
                "case_path": case_path, "modified_files_count": None, "file_content": None
            }

    except json.JSONDecodeError as e:
        logging.error(
            f"Invalid JSON format for modifications: {e}. Original snippet: {llm_modifications_json[:500] if llm_modifications_json else 'N/A'}...")
        return {
            "status": "failure",
            "message": f"Input JSON for modifications is malformed: {e}.",
            "case_path": case_path, "modified_files_count": 0
        }
    except Exception as e:
        logging.exception(f"An unexpected error occurred during file management for {case_path} with action {action}.")
        return {
            "status": "failure",
            "message": f"An unknown error occurred during file management: {e}",
            "case_path": case_path, "modified_files_count": 0
        }