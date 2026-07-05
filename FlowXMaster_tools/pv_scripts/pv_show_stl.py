"""
ParaView rendering script: Using Trace generated from ParaView version 5.13.0-RC1
usage: pvpython --force-offscreen-rendering pv_show_stl.py params.json

Using temporary JSON file to pass parameters
Using stdout to return JSON result

"""

# Standard ParaView imports and initialization

import io, json, traceback
from pathlib import Path

from paraview.simple import *
from geo_analyzer import get_stl_bounds

STLReader = STLReader  # type: ignore

paraview.simple._DisableFirstRenderCameraReset()

#================================================================
# INITIALIZE: Reading from .json file
#================================================================
if len(sys.argv) != 2:
    print(json.dumps({
        "status": "error",
        "message": "Usage: pvpython --force-offscreen-rendering pv_show_stl.py xxx.json"
    }))
    sys.exit(1)

params_file = sys.argv[1]

try:
    with open(params_file, 'r') as f:
        params = json.load(f)
except Exception as e:
    print(json.dumps({
        "status": "error",
        "message": f"Error while reading parameters file: {e}",
    }))
    sys.exit(1)


# Find target STL file
STL_FILE_PATH = params["stl_file_path"]
stl_path = Path(params["stl_file_path"])
if not stl_path.exists() or not stl_path.is_file():
    print(json.dumps({
        "status": "error",
        "message": f"Error while reading STL file, does not exist: {STL_FILE_PATH}"
    }))

output_filename = Path(params["output_filename"]).name
PNG_FILE_PATH = str(stl_path.parent / output_filename)

# Get stl bounds
CAR_BOUNDS = get_stl_bounds(stl_path)
car_size = sum([(CAR_BOUNDS[2*i] - CAR_BOUNDS[2*i+1]) ** 2 for i in range(3)]) ** 0.5

# [Redirect] stdout and stderr to capture ParaView logs
redirected_output = io.StringIO()
old_stdout, old_stderr = sys.stdout, sys.stderr
sys.stdout = sys.stderr = redirected_output
result = {"output_image_path": PNG_FILE_PATH}  # To store the final result

#============================================================================
# Main routine for ParaView rendering
#============================================================================
try:
    #================================================================
    # PHASE1: Rendering STL Model
    #================================================================

    # Read model STL file
    car_stl = STLReader(registrationName='car.stl', FileNames=[STL_FILE_PATH])
    render_view = GetActiveViewOrCreate('RenderView')
    car_display = Show(car_stl, render_view, 'GeometryRepresentation')

    # Configure car surface display representation
    car_display.Representation = 'Surface'
    car_display.ColorArrayName = [None, '']
    # Consolidated basic display properties
    for attr, value in [('SelectNormalArray', 'None'),
                        ('SelectTangentArray', 'None'),
                        ('SelectTCoordArray', 'None'),
                        ('TextureTransform', 'Transform2'),
                        ('OSPRayScaleFunction', 'Piecewise Function'),
                        ('Assembly', ''),
                        ('SelectedBlockSelectors', ['']),
                        ('SelectOrientationVectors', 'None'),
                        ('GlyphType', 'Arrow'),
                        ('GlyphTableIndexArray', 'None'),
                        ('ScaleTransferFunction', 'Piecewise Function'),
                        ('OpacityTransferFunction', 'Piecewise Function'),
                        ('DataAxesGrid', 'Grid Axes Representation'),
                        ('PolarAxes', 'Polar Axes Representation'),
                        ('SelectInputVectors', [None, ''])]:
        setattr(car_display, attr, value)

    # Set scalar mapping and scaling
    car_display.SelectScaleArray = 'None'
    car_display.SetScaleArray = [None, '']
    car_display.OpacityArray = [None, '']
    car_display.ScaleFactor = car_size / 10
    car_display.GaussianRadius = car_size / 200

    # reset view to fit data
    render_view.ResetCamera(False, 0.9)

    # get the material library
    materialLibrary1 = GetMaterialLibrary()

    # update the view to ensure updated data information
    render_view.Update()


    #================================================================
    # FINALIZE: Layout and camera setup
    #================================================================

    layout = GetLayout()
    layout.SetSize(668, 501)

    car_center = [(CAR_BOUNDS[0] + CAR_BOUNDS[1]) / 2,
                (CAR_BOUNDS[2] + CAR_BOUNDS[3]) / 2,
                (CAR_BOUNDS[4] + CAR_BOUNDS[5]) / 2]
    car_dimensions = [abs(CAR_BOUNDS[1] - CAR_BOUNDS[0]),
                    abs(CAR_BOUNDS[3] - CAR_BOUNDS[2]),
                    abs(CAR_BOUNDS[5] - CAR_BOUNDS[4])]
    car_height = car_dimensions[1]

    # Set final camera position for optimal view
    camera_distance = max(car_dimensions) * 2.5

    left_front_camera = {
        'position': [car_center[0] - camera_distance * 0.707,
                    car_center[1] + car_height,
                    car_center[2] + camera_distance * 0.707],
        'focal_point': car_center,
        'view_up': [0, 1, 0]
    }

    render_view.CameraPosition = left_front_camera['position']
    render_view.CameraFocalPoint = car_center
    render_view.CameraViewUp = left_front_camera['view_up']
    render_view.CameraParallelScale = car_size * 2.0

    # Save visualization
    SaveScreenshot(PNG_FILE_PATH)

    # Pack final result
    result["status"] = "success"
    result["message"] = "ParaView rendering completed successfully"
    result["log"] = redirected_output.getvalue()

except Exception as e:
    exc_info = traceback.format_exc()
    result["status"] = "error"
    result["message"] = "Error during ParaView post-processing"
    result["log"] = redirected_output.getvalue() \
        + f"\nError during ParaView post-processing: {e}\n{exc_info}"

finally:
    sys.stdout = old_stdout
    sys.stderr = old_stderr
    print(json.dumps(result))
