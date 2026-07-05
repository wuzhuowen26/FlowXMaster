"""
ParaView rendering script: Using Trace generated from ParaView version 5.13.0-RC1
usage: pvpython --force-offscreen-rendering pv_show_post_png.py params.json

Using temporary JSON file to pass parameters
Using stdout to return JSON result

"""

# Standard ParaView imports and initialization

import io, os, sys, json, traceback

from paraview.simple import *
from pv_helper import create_cool2warm_v_rgb, create_viridis_v_rgb
from geo_analyzer import find_matching_stl, get_inlet_velocity


OpenFOAMReader = OpenFOAMReader  # type: ignore
Slice = Slice  # type: ignore

paraview.simple._DisableFirstRenderCameraReset()

#================================================================
# INITIALIZE: Reading from .json file
#================================================================
if len(sys.argv) != 2:
    print(json.dumps({
        "status": "error",
        "message": "Usage: pvpython --force-offscreen-rendering pv_show_post_png.py xxx.json"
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

T_TARGET_STR = params["time_step"]

# Setup file paths
PNG_FILE_NAME = params["output_filename"]
FOAM_FILE_DIR = params["case_directory"]
VIZ_OUTPUTS_DIR = os.path.join(FOAM_FILE_DIR, 'viz_outputs')
if not os.path.exists(VIZ_OUTPUTS_DIR):
    os.makedirs(VIZ_OUTPUTS_DIR)

PNG_FILE_PATH = os.path.join(VIZ_OUTPUTS_DIR, PNG_FILE_NAME)
FOAM_FILE_PATH = os.path.join(FOAM_FILE_DIR, "case.foam")
if not os.path.exists(FOAM_FILE_PATH):
    with open(FOAM_FILE_PATH, 'w') as f: pass

# Find matching STL and get its bounds
match_stl_dct = find_matching_stl(FOAM_FILE_DIR)  
if 'error' in match_stl_dct:
    print(json.dumps({
        "status": "error",
        "message": match_stl_dct['error']
    }))
    sys.exit(1)

CAR_BOUNDS = match_stl_dct['bounds']

# Find matching STL and get its bounds
try:
    VELOCITY_IN = get_inlet_velocity(FOAM_FILE_DIR)[0]
except Exception as e:
    print(json.dumps({
        "status": "error",
        "message": f"Error while extracting inlet velocity: {e}"
    }))
    sys.exit(1)

VELOCITY_RANGE = [0.0, VELOCITY_IN*1.2]  # Velocity magnitude range for color mapping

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
    # PHASE 1: Load OpenFOAM data and setup pressure visualization on car surface
    #================================================================

    # Load OpenFOAM case - Configure for car surface with pressure data only
    car_surface_reader = OpenFOAMReader(registrationName='case.foam', FileName=FOAM_FILE_PATH)
    car_surface_reader.MeshRegions = ['patch/' + match_stl_dct['patch']]
    car_surface_reader.CellArrays = ['p']

    # Get animation scene and update based on data timesteps
    avail_time_steps = car_surface_reader.TimestepValues
    if T_TARGET_STR == "latest":
        t_target = avail_time_steps[-1]
    else:
        t_target = min(avail_time_steps, key=lambda x: abs(x - float(T_TARGET_STR)))
    result["time_step"] = t_target

    anim_scene = GetAnimationScene()
    anim_scene.AnimationTime = t_target

    # Setup render view
    render_view = GetActiveViewOrCreate('RenderView')

    # Display car surface with pressure coloring
    car_display = Show(car_surface_reader, render_view, 'GeometryRepresentation')
    car_size = sum([(CAR_BOUNDS[2 * i] - CAR_BOUNDS[2 * i + 1]) ** 2 for i in range(3)]) ** 0.5

    # Configure pressure color transfer function
    pressure_range = car_surface_reader.GetDataInformation().GetPointDataInformation().GetArrayInformation('p').GetComponentRange(0)

    pressure_tf2d = GetTransferFunction2D('p')
    pressure_lut = GetColorTransferFunction('p')
    pressure_lut.TransferFunction2D = pressure_tf2d
    pressure_lut.RGBPoints = create_cool2warm_v_rgb(*pressure_range)
    pressure_lut.ScalarRangeInitialized = 1.0

    # Configure car surface display properties
    car_display.Representation = 'Surface'
    car_display.ColorArrayName = ['POINTS', 'p']
    car_display.LookupTable = pressure_lut
    # Consolidated basic display properties
    for attr, value in [('SelectNormalArray', 'None'), ('SelectTangentArray', 'None'),
                    ('SelectTCoordArray', 'None'), ('TextureTransform', 'Transform2'),
                    ('OSPRayScaleArray', 'p'), ('OSPRayScaleFunction', 'Piecewise Function'),
                    ('Assembly', 'Hierarchy'), ('SelectOrientationVectors', 'None'),
                    ('GlyphType', 'Arrow'), ('GlyphTableIndexArray', 'p')]:
        setattr(car_display, attr, value)

    # Set scale and selection arrays
    car_display.ScaleFactor = car_size / 10
    car_display.SelectScaleArray = 'p'
    car_display.GaussianRadius = car_size / 200
    car_display.SetScaleArray = ['POINTS', 'p']
    car_display.ScaleTransferFunction = 'Piecewise Function'
    car_display.OpacityArray = ['POINTS', 'p']
    car_display.OpacityTransferFunction = 'Piecewise Function'
    car_display.DataAxesGrid = 'Grid Axes Representation'
    car_display.PolarAxes = 'Polar Axes Representation'
    car_display.SelectInputVectors = [None, '']

    # Initialize transfer functions with pressure range
    car_display.ScaleTransferFunction.Points = [pressure_range[0], 0.0, 0.5, 0.0, pressure_range[1], 1.0, 0.5, 0.0]
    car_display.OpacityTransferFunction.Points = [pressure_range[0], 0.0, 0.5, 0.0, pressure_range[1], 1.0, 0.5, 0.0]

    # Reset camera and show color bar
    render_view.ResetCamera(False, 0.9)
    material_lib = GetMaterialLibrary()
    car_display.SetScalarBarVisibility(render_view, True)

    # Move color bar to top of the picture
    pressure_scalar_bar = GetScalarBar(pressure_lut, render_view)
    pressure_scalar_bar.Orientation = 'Horizontal'
    pressure_scalar_bar.Position = [0.15, 0.85]
    pressure_scalar_bar.ScalarBarLength = 0.6
    pressure_scalar_bar.ScalarBarThickness = 24
    pressure_scalar_bar.Title = 'Pressure (Pa)'
    pressure_scalar_bar.ComponentTitle = ''

    render_view.Update()

    # Setup pressure opacity transfer function
    pressure_pwf = GetOpacityTransferFunction('p')
    pressure_pwf.Points = [pressure_range[0], 0.0, 0.5, 0.0, pressure_range[1], 1.0, 0.5, 0.0]
    pressure_pwf.ScalarRangeInitialized = 1

    # Configure time handling and update display
    car_surface_reader.SkipZeroTime = 0
    render_view.Update()
    render_view.ResetCamera(False, 0.9)

    # Rescale color maps to fit current data range (consolidated duplicate calls)
    car_display.RescaleTransferFunctionToDataRange(False, True)

    #================================================================
    # PHASE 2: Load volume data for slicing
    #================================================================

    # Deactivate current source before creating new reader
    SetActiveSource(None)

    # Create second OpenFOAM reader for volume velocity data only
    volume_reader = OpenFOAMReader(registrationName='case.foam', FileName=FOAM_FILE_PATH)
    volume_reader.MeshRegions = ['internalMesh']
    volume_reader.CellArrays = ['U']

    # Display volume data (will be hidden later for slice generation)
    volume_display = Show(volume_reader, render_view, 'UnstructuredGridRepresentation')

    # Configure volume display properties (basic setup even though it will be hidden)
    volume_display.Representation = 'Surface'
    volume_display.ColorArrayName = [None, '']

    render_view.Update()
    volume_reader.SkipZeroTime = 0
    render_view.Update()

    # Hide volume data (required for slice generation but kept for ParaView pipeline)
    Hide(volume_reader, render_view)

    #================================================================
    # PHASE 3: Create and configure slices
    #================================================================

    # Calculate car center and dimensions for slice positioning
    car_center = [(CAR_BOUNDS[0] + CAR_BOUNDS[1]) / 2,
                (CAR_BOUNDS[2] + CAR_BOUNDS[3]) / 2,
                (CAR_BOUNDS[4] + CAR_BOUNDS[5]) / 2]
    car_dimensions = [abs(CAR_BOUNDS[1] - CAR_BOUNDS[0]),
                    abs(CAR_BOUNDS[3] - CAR_BOUNDS[2]),
                    abs(CAR_BOUNDS[5] - CAR_BOUNDS[4])]

    # Create first slice (horizontal/Y-normal slice)
    slice1 = Slice(registrationName='Slice1', Input=volume_reader)
    slice1.SliceType = 'Plane'
    slice1.HyperTreeGridSlicer = 'Plane'
    slice1.SliceOffsetValues = [0.0]
    slice1.PointMergeMethod = 'Uniform Binning'

    # Configure slice1 position and orientation (Y-normal plane)
    slice1.SliceType.Origin = car_center
    slice1.SliceType.Normal = [0.0, 1.0, 0.0]

    # Display first slice
    slice1_display = Show(slice1, render_view, 'GeometryRepresentation')

    # Configure slice1 display properties
    slice1_display.Representation = 'Surface'
    slice1_display.ColorArrayName = [None, '']
    slice1_display.SelectNormalArray = 'None'
    slice1_display.SelectTangentArray = 'None'
    slice1_display.SelectTCoordArray = 'None'
    slice1_display.TextureTransform = 'Transform2'
    slice1_display.OSPRayScaleArray = 'U'
    slice1_display.OSPRayScaleFunction = 'Piecewise Function'
    slice1_display.Assembly = 'Hierarchy'
    slice1_display.SelectOrientationVectors = 'U'
    slice1_display.ScaleFactor = car_size / 10
    slice1_display.SelectScaleArray = 'None'
    slice1_display.GlyphType = 'Arrow'
    slice1_display.GlyphTableIndexArray = 'None'
    slice1_display.GaussianRadius = car_size / 200
    slice1_display.SetScaleArray = ['POINTS', 'U']
    slice1_display.ScaleTransferFunction = 'Piecewise Function'
    slice1_display.OpacityArray = ['POINTS', 'U']
    slice1_display.OpacityTransferFunction = 'Piecewise Function'
    slice1_display.DataAxesGrid = 'Grid Axes Representation'
    slice1_display.PolarAxes = 'Polar Axes Representation'
    slice1_display.SelectInputVectors = ['POINTS', 'U']

    # Hide volume data again (ParaView requirement - don't remove)
    Hide(volume_reader, render_view)
    render_view.Update()

    # Set velocity coloring for slice1
    ColorBy(slice1_display, ('POINTS', 'U', 'Magnitude'))
    slice1_display.RescaleTransferFunctionToDataRange(True, False)
    slice1_display.SetScalarBarVisibility(render_view, True)

    #================================================================
    # PHASE 4: Create second slice (vertical/Z-normal slice)
    #================================================================

    # Set active source back to volume reader for second slice
    SetActiveSource(volume_reader)

    # Create second slice (Z-normal slice)
    slice2 = Slice(registrationName='Slice2', Input=volume_reader)
    slice2.SliceType = 'Plane'
    slice2.HyperTreeGridSlicer = 'Plane'
    slice2.SliceOffsetValues = [0.0]
    slice2.PointMergeMethod = 'Uniform Binning'

    # Configure slice2 position and orientation (Z-normal plane through car center)
    slice2.SliceType.Origin = car_center
    slice2.SliceType.Normal = [0.0, 0.0, 1.0]

    # Display second slice
    slice2_display = Show(slice2, render_view, 'GeometryRepresentation')

    # Configure slice2 display properties
    slice2_display.Representation = 'Surface'
    slice2_display.ColorArrayName = [None, '']
    slice2_display.SelectNormalArray = 'None'
    slice2_display.SelectTangentArray = 'None'
    slice2_display.SelectTCoordArray = 'None'
    slice2_display.TextureTransform = 'Transform2'
    slice2_display.OSPRayScaleArray = 'U'
    slice2_display.OSPRayScaleFunction = 'Piecewise Function'
    slice2_display.Assembly = 'Hierarchy'
    slice2_display.SelectOrientationVectors = 'U'
    slice2_display.ScaleFactor = car_size / 10
    slice2_display.SelectScaleArray = 'None'
    slice2_display.GlyphType = 'Arrow'
    slice2_display.GlyphTableIndexArray = 'None'
    slice2_display.GaussianRadius = car_size / 200
    slice2_display.SetScaleArray = ['POINTS', 'U']
    slice2_display.ScaleTransferFunction = 'Piecewise Function'
    slice2_display.OpacityArray = ['POINTS', 'U']
    slice2_display.OpacityTransferFunction = 'Piecewise Function'
    slice2_display.DataAxesGrid = 'Grid Axes Representation'
    slice2_display.PolarAxes = 'Polar Axes Representation'
    slice2_display.SelectInputVectors = ['POINTS', 'U']

    # Hide volume data again (ParaView requirement - don't remove)
    Hide(volume_reader, render_view)
    render_view.Update()

    # Set velocity coloring for slice2
    ColorBy(slice2_display, ('POINTS', 'U', 'Magnitude'))
    slice2_display.RescaleTransferFunctionToDataRange(True, False)
    slice2_display.SetScalarBarVisibility(render_view, True)

    #================================================================
    # PHASE 5: Configure velocity color mapping and transparency
    #================================================================

    # Setup velocity color transfer function with Viridis colormap
    velocity_tf2d = GetTransferFunction2D('U')
    velocity_lut = GetColorTransferFunction('U')
    velocity_lut.TransferFunction2D = velocity_tf2d
    
    # Override with custom Viridis RGB points for consistency
    velocity_lut.RGBPoints = create_viridis_v_rgb(*VELOCITY_RANGE, 64)
    velocity_lut.NanColor = [1.0, 0.0, 0.0]
    velocity_lut.ScalarRangeInitialized = 1.0

    # Setup velocity opacity transfer function
    velocity_pwf = GetOpacityTransferFunction('U')
    velocity_pwf.Points = [VELOCITY_RANGE[0], 0.0, 0.5, 0.0, VELOCITY_RANGE[1], 1.0, 0.5, 0.0]
    velocity_pwf.ScalarRangeInitialized = 1

    # Set transparency for slices to see through them
    slice1_display.Opacity = 0.7
    slice2_display.Opacity = 0.7

    # Configure velocity color bar positioning
    velocity_scalar_bar = GetScalarBar(velocity_lut, render_view)
    velocity_scalar_bar.Orientation = 'Horizontal'
    velocity_scalar_bar.Position = [0.15, 0.15]  # Bottom position to avoid pressure bar
    velocity_scalar_bar.ScalarBarLength = 0.6
    velocity_scalar_bar.ScalarBarThickness = 24
    velocity_scalar_bar.Title = 'Velocity Magnitude (m/s)'
    velocity_scalar_bar.ComponentTitle = ''

    # Fine-tune velocity color mapping range
    velocity_lut.RescaleTransferFunction(*VELOCITY_RANGE)
    velocity_pwf.RescaleTransferFunction(*VELOCITY_RANGE)
    velocity_tf2d.RescaleTransferFunction(VELOCITY_RANGE[0], VELOCITY_RANGE[1], 0.0, 1.0)

    # Rescale color maps to current data range for both slices
    slice1_display.RescaleTransferFunctionToDataRange(False, True)
    slice2_display.RescaleTransferFunctionToDataRange(False, True)

    #================================================================
    # FINALIZE: Layout and camera setup
    #================================================================

    # Configure layout
    layout = GetLayout()
    layout.SetSize(668, 501)

    # Set final camera position for optimal view
    camera_distance = max(car_dimensions) * 2.5

    left_front_camera = {
        'position': [car_center[0] - camera_distance * 0.707,
                    car_center[1] + car_dimensions[1] * 1.5,
                    car_center[2] + camera_distance * 0.707],
        'focal_point': car_center,
        'view_up': [0, 1, 0]
    }

    render_view.CameraPosition = left_front_camera['position']
    render_view.CameraFocalPoint = car_center
    render_view.CameraViewUp = left_front_camera['view_up']
    render_view.CameraParallelScale = car_size * 2.0

    # Final update
    render_view.Update()

    # Save visualization
    SaveScreenshot(PNG_FILE_PATH)

    # Pack final result
    result["status"] = "success"
    result["message"] = "ParaView slice rendering completed successfully"
    result["log"] = redirected_output.getvalue()

except Exception as e:
    exc_info = traceback.format_exc()
    result["status"] = "error"
    result["message"] = "Error during ParaView slice post-processing"
    result["log"] = redirected_output.getvalue() \
        + f"\nError during ParaView slice post-processing: {e}\n{exc_info}"
    
finally:
    sys.stdout = old_stdout
    sys.stderr = old_stderr
    print(json.dumps(result))