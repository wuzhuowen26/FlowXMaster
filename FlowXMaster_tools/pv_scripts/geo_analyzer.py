import numpy as np
from pathlib import Path
from typing import List
import re


def _get_patch_names(case_directory: str) -> list:
    """Extract patch names from OpenFOAM boundary file"""
    boundary_file = Path(case_directory) / "constant" / "polyMesh" / "boundary"
    
    with open(boundary_file, 'r') as f:
        content = f.read()
    
    # Remove comments
    content = re.sub(r'//.*$', '', content, flags=re.MULTILINE)
    content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
    
    # Find patch definitions: patch_name followed by {
    pattern = r'([a-zA-Z][a-zA-Z0-9_]*)\s*\{'
    matches = re.findall(pattern, content)
    
    # Filter out OpenFOAM keywords
    keywords = {'type', 'nFaces', 'startFace', 'inGroups', 'version', 'format', 
                'arch', 'class', 'location', 'object', 'FoamFile'}
    
    patches = [match for match in matches if match not in keywords]
    return patches


def _read_binary_stl(stl_file_path: Path) -> dict:
    """Read binary STL file"""
    import struct
    
    with open(stl_file_path, 'rb') as f:
        # Skip 80-byte header
        f.read(80)
        # Read number of triangles
        num_triangles = struct.unpack('<I', f.read(4))[0]
        
        vertices = []
        for _ in range(num_triangles):
            # Skip normal (3 floats)
            f.read(12)
            # Read 3 vertices (9 floats)
            for _ in range(3):
                x, y, z = struct.unpack('<3f', f.read(12))
                vertices.append([x, y, z])
            # Skip attribute bytes
            f.read(2)
    
    vertices = np.array(vertices)
    min_coords = vertices.min(axis=0)
    max_coords = vertices.max(axis=0)
    
    return [
        float(min_coords[0]),
        float(max_coords[0]),
        float(min_coords[1]),
        float(max_coords[1]),
        float(min_coords[2]),
        float(max_coords[2])
    ]


def _read_ascii_stl(stl_file_path: Path) -> dict:
    """Read ASCII STL file"""
    vertices = []
    
    with open(stl_file_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip().lower()
            if line.startswith('vertex'):
                parts = line.split()
                if len(parts) >= 4:
                    x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
                    vertices.append([x, y, z])
    
    if not vertices:
        raise ValueError("No vertices found in STL file")
    
    vertices = np.array(vertices)
    min_coords = vertices.min(axis=0)
    max_coords = vertices.max(axis=0)
    
    return [
        float(min_coords[0]),
        float(max_coords[0]),
        float(min_coords[1]),
        float(max_coords[1]),
        float(min_coords[2]),
        float(max_coords[2])
    ]


def get_stl_bounds(stl_file_path: Path) -> list:
    """Get STL bounding box using numpy-stl"""
    try:
        # Try binary STL first
        return _read_binary_stl(stl_file_path)
    except:
        # Fall back to ASCII STL
        return _read_ascii_stl(stl_file_path)


def _match_stl_to_patch(stl_name: str, patch_names: list) -> str:
    """Match STL filename to patch name"""
    base_name = stl_name.replace('.stl', '').lower()
    matches = []
    
    for patch in patch_names:
        patch_lower = patch.lower()
        # Check for matches: exact name or name with prefix like patch/
        if patch_lower.endswith(f"/{base_name}") or base_name in patch_lower:
            matches.append(patch)
    
    if len(matches) == 0:
        return None
    elif len(matches) > 1:
        print(f"Warning: Multiple patches match {stl_name}: {matches}."
              f"Using first: {matches[0]}")
    
    return matches[0]


def find_matching_stl(case_directory: str) -> dict:
    """Find first STL that matches a patch and return its geometry info"""
    case_dir = Path(case_directory)
    tri_surface_dir = case_dir / "constant" / "triSurface"
    
    if not tri_surface_dir.exists():
        return {'error': 'triSurface directory not found'}
    
    # Get all STL files
    stl_files = [f for f in tri_surface_dir.iterdir() if f.suffix.lower() == '.stl']
    if not stl_files:
        return {'error': 'No STL files found in triSurface'}
    
    # Get patch names
    try:
        patch_names = _get_patch_names(case_directory)
    except Exception as e:
        return {'error': f'Failed to read boundary file: {e}'}
    
    # Find first matching STL
    successful_matches = []
    
    for stl_file in stl_files:
        stl_name = stl_file.name
        
        try:
            # Try to match to patch
            matched_patch = _match_stl_to_patch(stl_name, patch_names)
            
            if matched_patch:  # If match found
                bounds = get_stl_bounds(stl_file)
                successful_matches.append({
                    'stl_file': stl_name,
                    'patch': matched_patch,
                    'bounds': bounds
                })
                
        except Exception as e:
            # Skip files that can't be read
            print(f"Warning: Could not process {stl_name}: {e}")
            continue
    
    # Return result
    if not successful_matches:
        return {'error': 'No STL files could be matched to patches'}
    
    if len(successful_matches) > 1:
        stl_names = [m['stl_file'] for m in successful_matches]
        print(f"Warning: Multiple STL files matched successfully: {stl_names}. "
              f"Using first: {successful_matches[0]['stl_file']}")
    
    # Return only the first successful match
    return successful_matches[0]

#==============================================================================
# Helper function to extract inlet velocity from 0/U file
#==============================================================================

def _find_balanced_content(content: str, keyword: str) -> str:
    """
    Extract content enclosed in balanced braces following a keyword.
    """
    
    start = content.find(f'{keyword}') + len(keyword)
    pos = content.find('{', start)
    if pos == -1:
        return None
    
    brace_count = 1
    start_pos = pos + 1
    pos += 1
    
    while pos < len(content) and brace_count > 0:
        if content[pos] == '{':
            brace_count += 1
        elif content[pos] == '}':
            brace_count -= 1
        pos += 1
    
    return content[start_pos:pos-1] if brace_count == 0 else None


def get_inlet_velocity(case_directory: str) -> List[float]:
    """
    Extract inlet velocity vector from OpenFOAM 0/U file.
    """
    content = (Path(case_directory) / "0" / "U").read_text(encoding='utf-8')

    # Remove comments
    content = re.sub(r'//.*$', '', content, flags=re.MULTILINE)
    content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
    
    boundary_content = _find_balanced_content(content, 'boundaryField')
    inlet_content = _find_balanced_content(boundary_content, 'inlet')
    
    v_match = re.search(r'uniform\s*\(\s*([^)]+)\s*\)', inlet_content)
    numbers = v_match.group(1).split()
    
    return [float(x) for x in numbers]
