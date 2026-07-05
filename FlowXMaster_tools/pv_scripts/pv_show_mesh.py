"""
ParaView mesh rendering script: Modified from ParaView trace version 5.13.0-RC1
usage: pvpython --force-offscreen-rendering pv_show_mesh.py params.json

Using temporary JSON file to pass parameters
Using stdout to return JSON result

Renders mesh visualization of a cross-sectional slice from OpenFOAM data
"""

# Standard ParaView imports and initialization
import io, os, sys, json, traceback

from paraview.simple import *

# Import statements kept from original trace
OpenFOAMReader = OpenFOAMReader  # type: ignore
Slice = Slice  # type: ignore

paraview.simple._DisableFirstRenderCameraReset()

#================================================================
# INITIALIZE: Reading from .json file (following mature script pattern)
#================================================================
if len(sys.argv) != 2:
    print(json.dumps({
        "status": "error",
        "message": "Usage: pvpython --force-offscreen-rendering pv_show_mesh.py xxx.json"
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

# Setup file paths (following mature script pattern)
PNG_FILE_NAME = params["output_filename"]
FOAM_FILE_DIR = params["case_directory"]
VIZ_OUTPUTS_DIR = os.path.join(FOAM_FILE_DIR, 'viz_outputs')
if not os.path.exists(VIZ_OUTPUTS_DIR):
    os.makedirs(VIZ_OUTPUTS_DIR)

PNG_FILE_PATH = os.path.join(VIZ_OUTPUTS_DIR, PNG_FILE_NAME)
FOAM_FILE_PATH = os.path.join(FOAM_FILE_DIR, "case.foam")
if not os.path.exists(FOAM_FILE_PATH):
    with open(FOAM_FILE_PATH, 'w') as f: pass

# [Redirect] stdout and stderr to capture ParaView logs (following mature script pattern)
redirected_output = io.StringIO()
old_stdout, old_stderr = sys.stdout, sys.stderr
sys.stdout = sys.stderr = redirected_output
result = {"output_image_path": PNG_FILE_PATH}  # To store the final result

#============================================================================
# Main routine for ParaView mesh rendering
#============================================================================
try:
    #================================================================
    # PHASE 1: Load OpenFOAM data (keeping original trace operations)
    #================================================================
    
    # create a new 'Open FOAM Reader' - kept from original trace
    mesh_reader = OpenFOAMReader(registrationName='case.foam', FileName=FOAM_FILE_PATH)
    mesh_reader.MeshRegions = ['internalMesh']
    mesh_reader.Createcelltopointfiltereddata = 0
    mesh_reader.CellArrays = []

    # get animation scene - kept from original trace
    animationScene1 = GetAnimationScene()
    animationScene1.UpdateAnimationUsingDataTimeSteps()

    # Get entire mesh boundary and size
    mesh_reader.UpdatePipeline()
    data_info = mesh_reader.GetDataInformation()
    bounds = data_info.GetBounds()
    domain_center = [(bounds[0] + bounds[1]) / 2,
                    (bounds[2] + bounds[3]) / 2,
                    (bounds[4] + bounds[5]) / 2]
    domain_size = [abs(bounds[1] - bounds[0]),
                abs(bounds[3] - bounds[2]),
                abs(bounds[5] - bounds[4])]
    diag_size = sum([(bounds[2 * i] - bounds[2 * i + 1]) ** 2 for i in range(3)]) ** 0.5

    # get active view - kept from original trace
    render_view = GetActiveViewOrCreate('RenderView')

    # Show car data in view
    car_display = Show(mesh_reader, render_view, 'GeometryRepresentation')

    # Batch set common display properties
    for attr, value in [
        ('Representation', 'Surface'),
        ('ColorArrayName', [None, '']),
        ('SelectNormalArray', 'None'),
        ('SelectTangentArray', 'None'),
        ('SelectTCoordArray', 'None'),
        ('TextureTransform', 'Transform2'),
        ('OSPRayScaleFunction', 'Piecewise Function'),
        ('Assembly', 'Hierarchy'),
        ('SelectedBlockSelectors', ['']),
        ('SelectOrientationVectors', 'None'),
        ('SelectScaleArray', 'None'),
        ('GlyphType', 'Arrow'),
        ('GlyphTableIndexArray', 'None'),
        ('ScaleTransferFunction', 'Piecewise Function'),
        ('OpacityTransferFunction', 'Piecewise Function'),
        ('DataAxesGrid', 'Grid Axes Representation'),
        ('PolarAxes', 'Polar Axes Representation'),
        ('SelectInputVectors', [None, '']),
        ('OpacityArray', [None, '']),
    ]:
        setattr(car_display, attr, value)

    # Set size-scaled properties
    car_display.ScaleFactor = diag_size / 10
    car_display.GaussianRadius = diag_size / 200
    car_display.SetScaleArray = [None, '']

    # Reset view and show entire mesh
    render_view.ResetCamera(False, 0.9)
    render_view.InteractionMode = '3D'
    materialLibrary1 = GetMaterialLibrary()
    render_view.Update()

    # Configure time handling and update display
    mesh_reader.SkipZeroTime = 0
    render_view.Update()

    #================================================================
    # PHASE 2: Create slice (keeping original trace operations)
    #================================================================

    # create a new 'Slice'
    slice1 = Slice(registrationName='Slice1', Input=mesh_reader)
    slice1.SliceType = 'Plane'
    slice1.HyperTreeGridSlicer = 'Plane'
    slice1.SliceOffsetValues = [0.0]
    slice1.PointMergeMethod = 'Uniform Binning'

    # init the 'Plane' selected for 'SliceType'
    slice1.SliceType.Origin = domain_center
    slice1.HyperTreeGridSlicer.Origin = domain_center
    slice1.SliceType.Normal = [0.0, 0.0, 1.0]


    # Show slice data in view
    slice_display = Show(slice1, render_view, 'GeometryRepresentation')

    # Batch set basic display properties
    for attr, value in [
        ('Representation', 'Surface'),
        ('ColorArrayName', [None, '']),
        ('SelectNormalArray', 'None'),
        ('SelectTangentArray', 'None'),
        ('SelectTCoordArray', 'None'),
        ('TextureTransform', 'Transform2'),
        ('OSPRayScaleFunction', 'Piecewise Function'),
        ('Assembly', 'Hierarchy'),
        ('SelectedBlockSelectors', ['']),
        ('SelectOrientationVectors', 'None'),
        ('SelectScaleArray', 'None'),
        ('GlyphType', 'Arrow'),
        ('GlyphTableIndexArray', 'None'),
        ('ScaleTransferFunction', 'Piecewise Function'),
        ('OpacityTransferFunction', 'Piecewise Function'),
        ('DataAxesGrid', 'Grid Axes Representation'),
        ('PolarAxes', 'Polar Axes Representation'),
        ('SelectInputVectors', [None, ''])]:
        setattr(slice_display, attr, value)

    # Set size-dependent scaling
    slice_display.ScaleFactor = diag_size / 10
    slice_display.GaussianRadius = diag_size / 200
    slice_display.SetScaleArray = [None, '']
    slice_display.OpacityArray = [None, '']

    # hide data in view
    Hide(mesh_reader, render_view)
    render_view.Update()

    #================================================================
    # PHASE 3: Configure mesh visualization
    #================================================================

    # MODIFIED: change representation type to show mesh edges
    slice_display.SetRepresentationType('Surface With Edges')
    slice_display.EdgeColor = [0.0, 0.0, 0.0]  # Black edges for better contrast

    render_view.ResetActiveCameraToNegativeZ()
    render_view.InteractionMode = '2D'
    render_view.ResetCamera(False, 0.95)
    
    # toggle interactive widget visibility - kept from original trace
    # HideInteractiveWidgets(proxy=slice1.SliceType)

    #================================================================
    # FINALIZE: Layout and save (following mature script pattern)
    #================================================================

    # get layout - kept from original trace but modified size for consistency
    layout1 = GetLayout()
    layout1.SetSize(668, 501)

    SaveScreenshot(PNG_FILE_PATH)

    # Pack final result
    result["status"] = "success"
    result["message"] = "ParaView mesh rendering completed successfully"
    result["log"] = redirected_output.getvalue()

except Exception as e:
    exc_info = traceback.format_exc()
    result["status"] = "error"
    result["message"] = "Error during ParaView mesh rendering"
    result["log"] = redirected_output.getvalue() \
        + f"\nError during ParaView mesh rendering: {e}\n{exc_info}"
    

finally:
    # Restore stdout and stderr and output result (following mature script pattern)
    sys.stdout = old_stdout
    sys.stderr = old_stderr
    print(json.dumps(result))