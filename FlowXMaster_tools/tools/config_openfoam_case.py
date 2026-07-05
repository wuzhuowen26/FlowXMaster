import logging
from pathlib import Path
from typing import TypedDict, List, Literal
from src.server import mcp

class AutoConfigureResult(TypedDict):
    """Result structure for auto_configure_openfoam_case tool."""
    status: str
    message: str
    case_path: Path
    created_files: List[str]

@mcp.tool()
def auto_configure_openfoam_case(
    case_path: Path,
    turbulence_model: Literal["k-epsilon", "k-omegaSST"] = "k-omegaSST",
    reynolds_number: float = 1.03e6,
    reference_length: float = 5.0,
    freestream_velocity: float = 20.0,
    model_characteristic_length: float = 5.0,
    outlet_pressure: float = 0.0,
    inlet_patch_name: str = "inlet",
    outlet_patch_name: str = "outlet",
    front_patch_name: str = "front",
    back_patch_name: str = "back",
    top_patch_name: str = "top",
    bottom_patch_name: str = "bottom",
    mode: int = 0,
) -> AutoConfigureResult:
    """
    Automatically writes standard OpenFOAM initial field and property files.
    
    This tool is designed to be called after `generate_snappy_mesh_from_stl`.
    It automatically finds the name of the object's patch from the `triSurface` directory.
    
    Args:
        case_path (Path): The root path of the OpenFOAM case directory.
        turbulence_model (Literal["k-epsilon", "k-omegaSST"]): The turbulence model to configure. Defaults to "k-omegaSST".
        reynolds_number (float): The target Reynolds number for the simulation.
        reference_length (float): The characteristic length of the flow.
        freestream_velocity (float): The magnitude of the inlet velocity. This is used to calculate nu and initial turbulence properties.
        model_characteristic_length (float): The characteristic length of the model geometry. This is used for calculating turbulence properties.
        outlet_pressure (float): The pressure at the outlet boundary.
        inlet_patch_name (str): The name of the inlet boundary patch. Defaults to "inlet".
        outlet_patch_name (str): The name of the outlet boundary patch. Defaults to "outlet".
        front_patch_name (str): The name of the front boundary patch. Defaults to "front".
        back_patch_name (str): The name of the back boundary patch. Defaults to "back".
        top_patch_name (str): The name of the top boundary patch. Defaults to "top".
        bottom_patch_name (str): The name of the bottom boundary patch. Defaults to "bottom".
        mode (int): 0 for 'in-air' analysis, 1 for 'ground effect' analysis.
    
    Returns:
        AutoConfigureResult: A dictionary with the status, a message, the case path, and a list of created files.
    """
    logging.info(f"Starting automatic case configuration for: {case_path}")

    if not case_path.is_dir():
        return {
            "status": "failure",
            "message": f"Case path '{case_path}' does not exist or is not a directory.",
            "case_path": case_path,
            "created_files": []
        }
    
    # Automatically find the name of the object's patch
    tri_surface_dir = case_path / "constant" / "triSurface"
    object_patches = []
    if tri_surface_dir.is_dir():
        for file in tri_surface_dir.glob("*.stl"):
            object_patches.append(file.stem)
    
    if not object_patches:
        return {
            "status": "failure",
            "message": f"Could not find any STL files in '{tri_surface_dir}' to determine the object patch name(s).",
            "case_path": case_path,
            "created_files": []
        }
    
    main_object_patch = object_patches[0]
    
    modifications = {}

    # --- 1. Calculate dependent parameters based on freestream_velocity ---
    # 根据雷诺数和来流速度计算运动粘度 nu
    # Re = U * L / nu  =>  nu = (U * L) / Re
    nu_value = (freestream_velocity * model_characteristic_length) / reynolds_number
    logging.info(f"Calculated nu: {nu_value:.4e} based on Re={reynolds_number} and U={freestream_velocity}")
    
    # Calculate initial turbulence properties (using common empirical formulas)
    # Assume medium turbulence intensity I = 5%
    turbulence_intensity = 0.05
    k_value = 1.5 * (freestream_velocity * turbulence_intensity)**2

    if turbulence_model == "k-epsilon":
        # Epsilon calculation: epsilon = C_mu^(3/4) * k^(3/2) / l
        # Here, l is the turbulent length scale, typically l = 0.07 * L
        turbulent_length_scale = 0.07 * model_characteristic_length
        c_mu = 0.09
        epsilon_value = c_mu * k_value**(1.5) / turbulent_length_scale
        logging.info(f"k-epsilon: k={k_value:.4e}, epsilon={epsilon_value:.4e}")
    elif turbulence_model == "k-omegaSST":
        # Omega calculation: omega = k^0.5 / (C_mu^0.25 * l)
        c_mu_root = 0.09**0.25 # C_mu^(1/4)
        omega_value = k_value**0.5 / (c_mu_root * model_characteristic_length)
        logging.info(f"k-omegaSST: k={k_value:.4e}, omega={omega_value:.4e}")
    else:
        # Fallback to default values if model is not recognized
        logging.warning("Unknown turbulence model. Using default turbulence values.")
        k_value = 0.06
        omega_value = 1.42
        epsilon_value = 0.015

    if mode == 1:
        bottom_k = "kqRWallFunction"
        bottom_epsilon = "epsilonWallFunction"
        bottom_nut = "nutkWallFunction"
        bottom_omega = "omegaWallFunction"
        bottom_U = "noSlip"
    elif mode == 0:
        bottom_k = "zeroGradient"
        bottom_epsilon = "zeroGradient"
        bottom_nut = "zeroGradient"
        bottom_omega = "zeroGradient"
        bottom_U = "zeroGradient"
    # --- 2. Create transportProperties file ---
    transport_props_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         dictionary;
    object        transportProperties;
}}

transportModel  Newtonian;

nu              {nu_value};

// ************************************************************************* //
"""
    modifications["constant/transportProperties"] = transport_props_content

    # --- 3. Create Turbulence Properties and initial fields ---
    if turbulence_model == "k-epsilon":
        turbulence_props_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         dictionary;
    object        turbulenceProperties;
}}

simulationType  RAS;

RAS
{{
    RASModel        kEpsilon;
    turbulence      on;
    printCoeffs     on;
}}
"""
        modifications["constant/turbulenceProperties"] = turbulence_props_content
        
        k_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volScalarField;
    object        k;
}}

dimensions      [0 2 -2 0 0 0 0];
internalField   uniform {k_value};

boundaryField
{{
    {inlet_patch_name}
    {{
        type            fixedValue;
        value           uniform {k_value};
    }}

    {outlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}

    {main_object_patch}
    {{
        type            kqRWallFunction;
        value           uniform {k_value};
    }}
    
    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}
    
    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}

    {bottom_patch_name}
    {{
        type            {bottom_k};
        value           uniform {k_value};
    }}
}}
// ************************************************************************* //
"""
        modifications["0/k"] = k_content
        
        epsilon_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volScalarField;
    object        epsilon;
}}

dimensions      [0 2 -3 0 0 0 0];
internalField   uniform {epsilon_value};

boundaryField
{{
    {inlet_patch_name}
    {{
        type            fixedValue;
        value           uniform {epsilon_value};
    }}

    {outlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform {epsilon_value};
    }}

    {main_object_patch}
    {{
        type            epsilonWallFunction;
        value           uniform {epsilon_value};
    }}

    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform {epsilon_value};
    }}

    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform {epsilon_value};
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform {epsilon_value};
    }}
    
    {bottom_patch_name}
    {{
        type            {bottom_epsilon};
        value           uniform {epsilon_value};
    }}
}}
// ************************************************************************* //
"""
        modifications["0/epsilon"] = epsilon_content
        
        nut_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volScalarField;
    object        nut;
}}

dimensions      [0 2 -1 0 0 0 0];
internalField   uniform 0;

boundaryField
{{
    {inlet_patch_name}
    {{
        type            calculated;
        value           uniform 0;
    }}

    {outlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}
    
    {main_object_patch}
    {{
        type            nutkWallFunction;
        value           uniform 0;
    }}

    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}

    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}

    {bottom_patch_name}
    {{
        type            {bottom_nut};
        value           uniform 0;
    }}
}}
// ************************************************************************* //
"""
        modifications["0/nut"] = nut_content

    elif turbulence_model == "k-omegaSST":
        turbulence_props_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         dictionary;
    object        turbulenceProperties;
}}

simulationType RAS;

RAS
{{
    RASModel        kOmegaSST;
    turbulence      on;
    printCoeffs     on;
}}
"""
        modifications["constant/turbulenceProperties"] = turbulence_props_content
        
        k_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volScalarField;
    object        k;
}}

dimensions      [0 2 -2 0 0 0 0];
internalField   uniform {k_value};

boundaryField
{{
    {inlet_patch_name}
    {{
        type            fixedValue;
        value           uniform {k_value};
    }}

    {outlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}

    {main_object_patch}
    {{
        type            kqRWallFunction;
        value           uniform {k_value};
    }}

    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}

    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform {k_value};
    }}

    {bottom_patch_name}
    {{
        type            {bottom_k};
        value           uniform {k_value};
    }}
}}
// ************************************************************************* //
"""
        modifications["0/k"] = k_content
        
        omega_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volScalarField;
    object        omega;
}}

dimensions      [0 0 -1 0 0 0 0];
internalField   uniform {omega_value};

boundaryField
{{
    {inlet_patch_name}
    {{
        type            fixedValue;
        value           uniform {omega_value};
    }}

    {outlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform {omega_value};
    }}

    {main_object_patch}
    {{
        type            omegaWallFunction;
        value           uniform {omega_value};
    }}

    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform {omega_value};
    }}

    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform {omega_value};
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform {omega_value};
    }}

    {bottom_patch_name}
    {{
        type            {bottom_omega};
        value           uniform {omega_value};
    }}
}}
// ************************************************************************* //
"""
        modifications["0/omega"] = omega_content
        
        nut_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volScalarField;
    object        nut;
}}

dimensions      [0 2 -1 0 0 0 0];
internalField   uniform 0;

boundaryField
{{
    {inlet_patch_name}
    {{
        type            calculated;
        value           uniform 0;
    }}

    {outlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}
    
    {main_object_patch}
    {{
        type            nutkWallFunction;
        value           uniform 0;
    }}

    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}

    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform 0;
    }}

    {bottom_patch_name}
    {{
        type            {bottom_nut};
        value           uniform 0;
    }}
}}
// ************************************************************************* //
"""
        modifications["0/nut"] = nut_content

    # --- 4. Create U (Velocity) file ---
    u_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volVectorField;
    object        U;
}}

dimensions      [0 1 -1 0 0 0 0];
internalField   uniform ({freestream_velocity} 0 0);

boundaryField
{{
    {inlet_patch_name}
    {{
        type            fixedValue;
        value           uniform ({freestream_velocity} 0 0);
    }}

    {outlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform (0 0 0);
    }}

    {main_object_patch}
    {{
        type            noSlip;
        value           uniform (0 0 0);
    }}

    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform (0 0 0);
    }}

    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform (0 0 0);
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform (0 0 0);
    }}

    {bottom_patch_name}
    {{
        type            {bottom_U};
        value           uniform (0 0 0);
    }}
}}
// ************************************************************************* //
"""
    modifications["0/U"] = u_content

    # --- 5. Create p (Pressure) file ---
    p_content = f"""
FoamFile
{{
    version       2.0;
    format        ascii;
    class         volScalarField;
    object        p;
}}

dimensions      [0 2 -2 0 0 0 0];
internalField   uniform {outlet_pressure};

boundaryField
{{
    {inlet_patch_name}
    {{
        type            zeroGradient;
        value           uniform {outlet_pressure};
    }}

    {outlet_patch_name}
    {{
        type            fixedValue;
        value           uniform {outlet_pressure};
    }}

    {main_object_patch}
    {{
        type            zeroGradient;
        value           uniform {outlet_pressure};
    }}

    {front_patch_name}
    {{
        type            zeroGradient;
        value           uniform {outlet_pressure};
    }}

    {back_patch_name}
    {{
        type            zeroGradient;
        value           uniform {outlet_pressure};
    }}

    {top_patch_name}
    {{
        type            zeroGradient;
        value           uniform {outlet_pressure};
    }}

    {bottom_patch_name}
    {{
        type            zeroGradient;
        value           uniform {outlet_pressure};
    }}
}}
// ************************************************************************* //
"""
    modifications["0/p"] = p_content
    
    # Writing the files to the case directory
    created_files = []
    try:
        for file_path_str, content in modifications.items():
            full_path = case_path / file_path_str
            full_path.parent.mkdir(parents=True, exist_ok=True)
            with open(full_path, "w") as f:
                f.write(content)
            created_files.append(file_path_str)
        
        logging.info("Auto-configuration completed successfully.")
        return {
            "status": "success",
            "message": f"Successfully configured case for {turbulence_model} model. Object patch '{main_object_patch}' was automatically detected.",
            "case_path": case_path,
            "created_files": created_files
        }
    except Exception as e:
        logging.error(f"Failed to write files during auto-configuration: {e}")
        return {
            "status": "failure",
            "message": f"Failed to write files during auto-configuration: {e}",
            "case_path": case_path,
            "created_files": []
        }