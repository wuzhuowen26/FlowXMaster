from pydantic import BaseModel
from typing import Optional


class PvShowSTLInput(BaseModel):
    stl_file_path: str
    output_filename: str = "stl_model.png"


class PvShowSTLOutput(BaseModel):
    status: str
    message: str
    output_image_path: Optional[str] = None
    log: Optional[str] = None


class PvShowMeshInput(BaseModel):
    case_directory: str
    output_filename: str = "mesh.png"


class PvShowMeshOutput(BaseModel):
    status: str
    message: str
    output_image_path: Optional[str] = None
    log: Optional[str] = None


class PvShowPostPngInput(BaseModel):
    case_directory: str
    time_step: str = "latest"
    output_filename: str = "visualization.png"


class PvShowPostPngOutput(BaseModel):
    status: str
    message: str
    output_image_path: Optional[str] = None
    time_step: Optional[float] = None
    log: Optional[str] = None


class ShowSTLResults(BaseModel):
    status: str
    message: str
    is_image_url: Optional[str]


class ShowMeshResults(BaseModel):
    status: str
    message: str
    is_image_url: Optional[str]


class PostProcessResult(BaseModel):
    status: str
    message: str
    is_image_url: Optional[str]
    time_step: str