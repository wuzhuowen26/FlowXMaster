import json
import logging
from pathlib import Path
from typing import TypedDict, List, Dict, Any, Optional
from src.server import mcp

class OFCaseTemplateResult(TypedDict):
    """Result structure for RetrieveOFCaseTemplate tool."""
    status: str
    message: str
    selected_template_case: Optional[str]
    template_files_content: Dict[str, str]
    all_filtered_alternatives: Dict[str, List[str]]

@mcp.tool()
def retrieve_of_case_template(
        llm_chosen_template_case_name: str,
        solver_name: str,
        turbulence_model_name: Optional[str],
        other_physics_model: Optional[str],
        of_case_data: Dict[str, Any],
        solver_req_path: Path,
        turbulence_req_path: Path,
) -> OFCaseTemplateResult:
    """
    Retrieves the necessary OpenFOAM configuration files for a given solver, turbulence model,
    and other physics models, potentially using a LLM-chosen reference case as a template.

    Args:
        llm_chosen_template_case_name (str): The name of the reference OpenFOAM case
                                             chosen by an LLM as the best template.
        solver_name (str): The OpenFOAM solver name (e.g., 'pimpleFoam').
        turbulence_model_name (Optional[str]): The turbulence model name (e.g., 'kOmegaSST').
        other_physics_model (Optional[str]): Additional physical model (e.g., 'Maxwell').
        of_case_data (Dict[str, Any]): Loaded JSON data of OpenFOAM reference cases.
        solver_req_path (Path): Path to JSON file defining solver-specific file requirements.
        turbulence_req_path (Path): Path to JSON file defining turbulence model-specific file requirements.

    Returns:
        OFCaseTemplateResult: A dictionary with the status, message, selected template case name,
                              and the content of the template files.
    """
    initial_required_files_set = set()

    try:
        with open(solver_req_path, 'r', encoding='utf-8') as f:
            solver_requirements = json.load(f)
        if solver_name in solver_requirements:
            initial_required_files_set.update(solver_requirements[solver_name])
        else:
            logging.warning(f"Solver '{solver_name}' not found in {solver_req_path}.")
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logging.error(f"Error loading solver requirements from {solver_req_path}: {e}")
        return {
            "status": "failure",
            "message": f"Failed to load solver requirements: {e}",
            "selected_template_case": None,
            "template_files_content": {},
            "all_filtered_alternatives": {}
        }

    if turbulence_model_name and turbulence_model_name != "laminar":
        try:
            with open(turbulence_req_path, 'r', encoding='utf-8') as f:
                turbulence_requirements = json.load(f)
            if turbulence_model_name in turbulence_requirements:
                initial_required_files_set.update(turbulence_requirements[turbulence_model_name])
            else:
                logging.warning(f"Turbulence model '{turbulence_model_name}' not found in {turbulence_req_path}.")
        except (FileNotFoundError, json.JSONDecodeError) as e:
            logging.error(f"Error loading turbulence requirements from {turbulence_req_path}: {e}")
            return {
                "status": "failure",
                "message": f"Failed to load turbulence requirements: {e}",
                "selected_template_case": None,
                "template_files_content": {},
                "all_filtered_alternatives": {}
            }

    if solver_name == "reactingFoam" and other_physics_model and "GRI" in other_physics_model:
        initial_required_files_set.add("constant/thermo.compressibleGasGRI")
        initial_required_files_set.add("constant/reactionsGRI")

    compressible_solvers = ["acousticFoam", "overRhoPimpleDyMFoam", "overRhoSimpleFoam", "rhoCentralFoam",
                            "rhoPimpleAdiabaticFoam", "rhoPimpleFoam", "rhoPorousSimpleFoam", "rhoSimpleFoam",
                            "sonicDyMFoam", "sonicFoam", "sonicLiquidFoam"]
    if solver_name in compressible_solvers and turbulence_model_name and turbulence_model_name != "laminar":
        initial_required_files_set.add("0/alphat")

    file_alternative: Dict[str, List[str]] = {}
    file_necessary_system = ["system/fvSolution", "system/controlDict", "system/fvSchemes",
                             "system/FOBilgerMixtureFraction"]

    for key, value in of_case_data.items():
        case_solver = value.get("solver")
        case_turbulence_model = value.get("turbulence_model")
        case_other_physical_model = value.get("other_physical_model")

        if (case_solver == solver_name and
                (case_turbulence_model == turbulence_model_name or (
                        turbulence_model_name is None and case_turbulence_model is None)) and
                (case_other_physical_model == other_physics_model or (
                        other_physics_model is None and case_other_physical_model is None))):

            file_filtered = []
            for file_path in value.get("configuration_files", {}).keys():
                if file_path:
                    if file_path.startswith("system/"):
                        if file_path in file_necessary_system:
                            file_filtered.append(file_path)
                    else:
                        file_filtered.append(file_path)
            case_name_only = key.split("/")[-1]
            file_alternative[case_name_only] = file_filtered

    if not file_alternative:
        logging.warning("No strict matching reference case found. Falling back to matching by solver only.")
        for key, value in of_case_data.items():
            case_solver = value.get("solver")
            if case_solver == solver_name:
                file_filtered = []
                for file_path in value.get("configuration_files", {}).keys():
                    if file_path:
                        if file_path.startswith("system/"):
                            if file_path in file_necessary_system:
                                file_filtered.append(file_path)
                        else:
                            file_filtered.append(file_path)
                case_name_only = key.split("/")[-1]
                file_alternative[case_name_only] = file_filtered

    if not file_alternative:
        logging.error(
            f"No suitable reference cases found for solver '{solver_name}', turbulence '{turbulence_model_name}', other model '{other_physics_model}'.")
        return {
            "status": "failure",
            "message": "No suitable reference OpenFOAM cases found in the database.",
            "selected_template_case": None,
            "template_files_content": {},
            "all_filtered_alternatives": file_alternative
        }

    if llm_chosen_template_case_name not in file_alternative:
        logging.warning(
            f"LLM chosen template '{llm_chosen_template_case_name}' not found in filtered alternatives. Attempting to use a fallback from available alternatives.")
        if file_alternative:
            selected_case_name = list(file_alternative.keys())[0]
            logging.warning(f"Using '{selected_case_name}' as a fallback template case.")
        else:
            logging.error("No valid reference cases available after filtering.")
            return {
                "status": "failure",
                "message": "No valid reference cases available after filtering, and LLM's choice was invalid.",
                "selected_template_case": None,
                "template_files_content": {},
                "all_filtered_alternatives": file_alternative
            }
    else:
        selected_case_name = llm_chosen_template_case_name

    template_files_content: Dict[str, str] = {}
    found_case_data = None
    for key, value in of_case_data.items():
        if key.endswith(f"/{selected_case_name}"):
            found_case_data = value
            break

    if found_case_data:
        for file_rel_path in file_alternative.get(selected_case_name, []):
            if file_rel_path in found_case_data.get("configuration_files", {}):
                template_files_content[file_rel_path] = found_case_data["configuration_files"][file_rel_path]
            else:
                logging.warning(
                    f"File '{file_rel_path}' specified for '{selected_case_name}' not found in its configuration_files data.")

        for required_file in initial_required_files_set:
            if required_file not in template_files_content:
                logging.warning(
                    f"Required file '{required_file}' not found in the selected template '{selected_case_name}'. Agent needs to address this.")
                template_files_content[
                    required_file] = "// Placeholder or missing content. Agent needs to generate or find this."

    else:
        logging.error(f"Could not find full data for selected case '{selected_case_name}' in OF_case_data.")
        return {
            "status": "failure",
            "message": f"Could not find full data for selected template case '{selected_case_name}'.",
            "selected_template_case": None,
            "template_files_content": {},
            "all_filtered_alternatives": file_alternative
        }

    logging.info(f"Successfully retrieved template files for '{selected_case_name}'.")
    return {
        "status": "success",
        "message": f"Successfully retrieved template files for '{selected_case_name}'.",
        "selected_template_case": selected_case_name,
        "template_files_content": template_files_content,
        "all_filtered_alternatives": file_alternative
    }