import os
import subprocess
import logging
import re
import shutil
import io
from pathlib import Path
from typing import TypedDict, Optional

from src.server import mcp


class SimulationResult(TypedDict):
    """Result structure for run_openfoam_simulation tool."""
    status: str
    message: str
    case_path: Path
    log_file_path: Path
    full_log_content: Optional[str]
    log_summary: str

@mcp.tool()
def run_openfoam_simulation(
    case_path: Path,
    solver_name: str,
    max_runtime_seconds: int = 3600,
    return_full_log: bool = False,
    num_processors: int = 4
) -> SimulationResult:
    """
    Executes an OpenFOAM solver for a specified case using parallel processing.
    It cleans up previous time step directories, decomposes the mesh, runs the solver,
    and reconstructs the results or runs serially depending on the number of processors.

    Args:
        case_path (Path): The path to the OpenFOAM case directory.
        solver_name (str): The name of the OpenFOAM solver to run (e.g., 'simpleFoam', 'pimpleFoam').
        max_runtime_seconds (int): Maximum time in seconds to allow the solver to run
                                   before timing out. Defaults to 1800 seconds (30 minutes).
        return_full_log (bool): If True, the full log content will be returned in `full_log_content` field.
        num_processors (int): Number of processors to use for parallel execution. Defaults to 4. If set to 1,
                                  the solver will run serially.

    Returns:
        SimulationResult: A dictionary containing the simulation status, a message,
                          the path to the case, the path to the log file,
                          a summary of the log, and optionally the full log content.
    """
    #num_processors = 4  # 硬编码为4个进程

    log_file_path = case_path / "case_run.log"
    original_cwd = os.getcwd()
    full_log_content = ""

    # 使用一个 StringIO 对象来捕获所有子进程的输出
    redirected_output = io.StringIO()

    try:
        if not case_path.is_dir():
            logging.error(f"Case path '{case_path}' does not exist or is not a directory.")
            log_summary = f"Error: Case path '{case_path}' does not exist or is not a directory."
            return {
                "status": "failure", "message": log_summary, "case_path": case_path, 
                "log_file_path": Path(""), "full_log_content": "" if not return_full_log else log_summary,
                "log_summary": log_summary
            }

        openfoam_path = os.environ.get("OPENFOAM_PATH")
        if not openfoam_path:
            logging.error("OPENFOAM_PATH environment variable is not set.")
            log_summary = "Error: OPENFOAM_PATH environment variable is not set."
            return {
                "status": "failure", "message": "OpenFOAM environment not initialized. OPENFOAM_PATH not found.",
                "case_path": case_path, "log_file_path": Path(""), 
                "full_log_content": "" if not return_full_log else log_summary, "log_summary": log_summary
            }

        os.chdir(case_path)
        logging.info(f"Changed current directory to: {case_path}")
        
        # Clean up old time step and processor directories
        for item in case_path.iterdir():
            if item.is_dir():
                if re.match(r"^\d+(\.\d+)?$", item.name) and item.name != '0':
                    logging.info(f"Cleaning up old time step directory: {item}")
                    shutil.rmtree(item)
                if item.name.startswith("processor"):
                    logging.info(f"Cleaning up old processor directory: {item}")
                    shutil.rmtree(item)

        # 1. Generate decomposeParDict and hostfile
        if num_processors > 1:
            _generate_decompose_par_dict(case_path, num_processors)
            _generate_hostfile(case_path)

        # 2. Decompose the mesh
        if num_processors > 1:
            logging.info("Starting mesh decomposition...")
            decompose_command = f'source {openfoam_path}/etc/bashrc && decomposePar -force'
            subprocess.run(
                decompose_command,
                shell=True,
                executable="/usr/bin/bash",
                check=True,
                capture_output=True,
                text=True
            )
            logging.info("Mesh decomposition successful.")
        else:
            logging.info("Only 1 processor, no need for mesh decomposition.")
        
        # 3. Run the solver in parallel (Corrected logic)
        if num_processors > 1:
            logging.info(f"Starting parallel simulation with {solver_name} on {num_processors} processors...")
            parallel_command = f'source {openfoam_path}/etc/bashrc && mpirun --hostfile hostfile -np {num_processors} {solver_name} -parallel'
        else:
            logging.info(f"Starting serial simulation with {solver_name} on 1 processor...")
            parallel_command = f'source {openfoam_path}/etc/bashrc && {solver_name}'
        
        
        solver_process = subprocess.run(
            parallel_command,
            shell=True,
            executable="/usr/bin/bash",
            capture_output=True,
            text=True,
            check=False, # We check the return code manually below
            timeout=max_runtime_seconds
        )
        
        # 4. Check for solver errors and run reconstruction
        if solver_process.returncode != 0:
            full_log_content = solver_process.stdout + solver_process.stderr
            log_summary = _create_log_summary_simple(full_log_content)
            logging.error(f"Parallel solver '{solver_name}' failed with exit code {solver_process.returncode}.")
            return {
                "status": "failure", "message": f"Parallel solver '{solver_name}' failed. See log for details.",
                "case_path": case_path, "log_file_path": log_file_path, 
                "full_log_content": full_log_content if return_full_log else "", "log_summary": log_summary
            }
        if num_processors>1:
            logging.info("Parallel simulation completed successfully.")
        else:
            logging.info("Serial simulation completed successfully.")
        
        # 5. Reconstruct the results (Corrected position)
        if num_processors > 1:
            logging.info("Starting reconstruction of parallel results...")
            reconstruct_command = f'source {openfoam_path}/etc/bashrc && reconstructPar -latestTime'
            subprocess.run(
                reconstruct_command,
                shell=True,
                executable="/usr/bin/bash",
                check=True,
                capture_output=True,
                text=True
            )
            logging.info("Reconstruction successful.")
        
        # Combine all logs for final output
        full_log_content = solver_process.stdout + solver_process.stderr
        
        # Write final log to file
        log_file_path.write_text(full_log_content, encoding='utf-8')
        logging.info(f"Full solver log saved to {log_file_path}")

        log_summary = _create_log_summary_simple(full_log_content)

        logging.info(f"Solver '{solver_name}' ran successfully. Log saved to {log_file_path}.")
        return {
            "status": "success", "message": f"Parallel solver '{solver_name}' ran successfully, log saved to {log_file_path}.",
            "case_path": case_path, "log_file_path": log_file_path, 
            "full_log_content": "" if not return_full_log else full_log_content,
            "log_summary": log_summary
        }
    except subprocess.TimeoutExpired as e:
        full_log_content += f"\nCommand timed out after {e.timeout} seconds.\n"
        if e.stdout:
            full_log_content += f"Stdout: {e.stdout}\n"
        if e.stderr:
            full_log_content += f"Stderr: {e.stderr}\n"
        
        log_file_path.write_text(full_log_content, encoding='utf-8')
        logging.error(f"Solver '{solver_name}' timed out after {max_runtime_seconds} seconds. Log may be incomplete.")
        log_summary = _create_log_summary_simple(full_log_content)
        return {
            "status": "timeout", "message": f"Parallel solver '{solver_name}' timed out ({max_runtime_seconds} seconds).",
            "case_path": case_path, "log_file_path": log_file_path, 
            "full_log_content": "" if not return_full_log else full_log_content,
            "log_summary": log_summary
        }
    except Exception as e:
        full_log_content += f"\nAn unexpected error occurred: {e}\n"
        log_file_path.write_text(full_log_content, encoding='utf-8')
        logging.exception(f"An unexpected error occurred while running OpenFOAM simulation for {case_path}.")
        log_summary = f"An unexpected error occurred: {e}"
        return {
            "status": "failure", "message": log_summary, "case_path": case_path, 
            "log_file_path": log_file_path, 
            "full_log_content": "" if not return_full_log else full_log_content,
            "log_summary": log_summary
        }
    finally:
        if os.getcwd() != original_cwd:
            os.chdir(original_cwd)
            logging.info(f"Changed back to original directory: {original_cwd}")

#===============================================================================
# Helper functions
#===============================================================================

def _create_log_summary_simple(log_content: str) -> str:
    """A placeholder for a function that summarizes the log content."""
    # This is a simple implementation. A real implementation might use
    # regex to find key phrases like 'Finalising parallel run' or 'Time = ...'
    if not log_content:
        return "Log is empty or not available."
    
    lines = log_content.strip().split('\n')
    
    # Check for errors
    if "FOAM FATAL ERROR" in log_content:
        return "Simulation failed with a fatal OpenFOAM error."
    if "Error" in log_content:
        return "Simulation failed with an unspecified error."

    # Look for the last few time steps to summarize progress
    time_lines = [line for line in lines if "Time = " in line]
    if time_lines:
        last_time_line = time_lines[-1].strip()
        summary = f"Simulation ran successfully. Last logged time step: {last_time_line}"
        return summary
    
    return "Simulation completed, but log summary could not be generated."

def _generate_decompose_par_dict(case_path: Path, num_processors: int):
    """Generates the decomposeParDict file."""
    decompose_path = case_path / "system" / "decomposeParDict"
    
    # Simple block decomposition based on number of processors
    if num_processors <= 0:
        raise ValueError("Number of processors must be greater than 0.")
    
    if num_processors == 1:
        n_x, n_y, n_z = 1, 1, 1
    elif num_processors == 2:
        n_x, n_y, n_z = 2, 1, 1
    elif num_processors == 4:
        n_x, n_y, n_z = 2, 2, 1
    elif num_processors == 8:
        n_x, n_y, n_z = 2, 2, 2
    else:
        # For other numbers, try to find a reasonable factor combination
        factors = [i for i in range(1, num_processors + 1) if num_processors % i == 0]
        n_x = factors[0] if len(factors) > 0 else 1
        n_y = factors[1] if len(factors) > 1 else 1
        n_z = factors[2] if len(factors) > 2 else 1

    content = f"""
/*--------------------------------*- C++ -*----------------------------------*\\
| =========         |                                                       |
| \\      /  F ield     | OpenFOAM: The Open Source CFD Toolbox           |
|  \\    /   O peration  | Version:  2406                                 |
|   \\  /    A nd         | Website:  www.openfoam.com                      |
|    \\/     M anipulation |                                                |
\\*---------------------------------------------------------------------------*/
FoamFile
{{
    version      2.0;
    format       ascii;
    class        dictionary;
    object       decomposeParDict;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

numberOfSubdomains {num_processors};

method       simple;

simpleCoeffs
{{
    n             ({n_x} {n_y} {n_z});
    delta        0.001;
}}

// ************************************************************************* //
"""
    decompose_path.write_text(content, encoding='utf-8')
    logging.info(f"Created decomposeParDict for {num_processors} processors at {decompose_path}")

def _generate_hostfile(case_path: Path):
    """Generates a simple hostfile for local parallel execution."""
    hostfile_path = case_path / "hostfile"
    content = "localhost slots=4" # Assuming a default of 4 slots for simplicity
    hostfile_path.write_text(content, encoding='utf-8')
    logging.info(f"Created hostfile at {hostfile_path}")